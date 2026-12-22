import asyncio
import json
import re
from datetime import datetime, time, timezone
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import parse_qs, urljoin, urlsplit

import httpx
from sqlalchemy import select

from .models import Company, Job, now
from .public_http import HEADERS, PublicReader
from .roles import role_family


def identify(url):
    parts = urlsplit(url)
    host = (parts.hostname or '').lower()
    path = parts.path.strip('/').split('/')
    hosted = {
        'jobs.lever.co': 'lever', 'jobs.ashbyhq.com': 'ashby',
        'boards.greenhouse.io': 'greenhouse', 'job-boards.greenhouse.io': 'greenhouse',
        'careers.smartrecruiters.com': 'smartrecruiters', 'jobs.smartrecruiters.com': 'smartrecruiters',
        'apply.workable.com': 'workable',
    }
    if host in hosted:
        board = path[0]
        if hosted[host] == 'greenhouse' and board == 'embed':
            board = parse_qs(parts.query).get('for', [''])[0]
        if board not in ('j', 'embed', 'jobs') and re.fullmatch(r'[\w.-]+', board):
            return hosted[host], board
    for suffix, platform in [('recruitee.com','recruitee'), ('jobs.personio.de','personio'),
                             ('jobs.personio.com','personio'), ('teamtailor.com','teamtailor'),
                             ('bamboohr.com','bamboohr'), ('myworkdayjobs.com','workday')]:
        if host.endswith('.' + suffix):
            return platform, host
    return '', ''


class Page(HTMLParser):
    def __init__(self, url):
        super().__init__(convert_charrefs=True)
        self.url = url
        self.links = []
        self.scripts = []
        self.expired_posting = False
        self.in_json = False
        self.anchor = None

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag in ('a', 'iframe') and (href := attrs.get('href') or attrs.get('src')):
            self.anchor = [urljoin(self.url, href), '']
            self.links.append(self.anchor)
        if tag == 'script':
            self.in_json = attrs.get('type','').lower() == 'application/ld+json'

    def handle_endtag(self, tag):
        if tag in ('a', 'iframe'):
            self.anchor = None
        if tag == 'script':
            self.in_json = False

    def handle_data(self, data):
        if self.anchor is not None:
            self.anchor[1] += data
        if self.in_json:
            try:
                self.scripts.append(json.loads(data))
            except ValueError:
                pass

    def postings(self, company):
        from .services import clean
        pending = self.scripts.copy()
        while pending:
            node = pending.pop()
            if isinstance(node, list):
                pending.extend(node)
            if not isinstance(node, dict):
                continue
            if node.get('@type') != 'JobPosting':
                pending.extend(v for v in node.values() if isinstance(v,(list,dict)))
                continue
            if not node.get('title'): continue
            expiry=None
            value=node.get('validThrough')
            if isinstance(value,str) and value.strip():
                try:
                    deadline=datetime.fromisoformat(value.replace('Z','+00:00'))
                    if len(value)==10: deadline=datetime.combine(deadline.date(),time.max)
                    if deadline.tzinfo is None: deadline=deadline.replace(tzinfo=timezone.utc)
                    expiry=deadline.timestamp()
                    if deadline<=datetime.now(timezone.utc):
                        self.expired_posting=True
                        continue
                except (ValueError,OverflowError):
                    pass
            loc = node.get('jobLocation') or {}
            loc = loc[0] if isinstance(loc,list) and loc else loc
            address = loc.get('address',{}) if isinstance(loc,dict) else {}
            parts=[address.get(k) for k in ('addressLocality','addressRegion','addressCountry')] if isinstance(address,dict) else [address]
            labels=[v.get('name') if isinstance(v,dict) else v for v in parts]
            place=', '.join(str(v) for v in labels if v and str(v).casefold() not in ('unavailable','n/a','unknown'))
            yield dict(published=node.get('datePosted'),title=node['title'], company=company, location=place or node.get('jobLocationType') or 'Unspecified',
                       description=clean(node.get('description')), expires=expiry, url=urljoin(self.url,node.get('url') or self.url))


def company_seeds():
    records={}
    for line in Path(__file__).with_name('company_seeds.tsv').read_text(encoding='utf-8').splitlines():
        name, url, *board = line.split('\t')
        records[name]=(url,board[0] if board else '')
    return records


def seed_registry(db):
    # Keep observations attached to their existing company ID when a built-in seed moves.
    old=db.scalar(select(Company).where(Company.name=='Postman',Company.seed_url=='https://job-boards.greenhouse.io/postman'))
    updated='https://www.postman.com/company/careers/open-positions/'
    if old and not db.scalar(select(Company.id).where(Company.seed_url==updated)):
        old.seed_url=updated
        old.career_url=updated
        old.platform=old.board=''
        old.status='Career URL updated · awaiting check'
        db.flush()
    existing={row.seed_url:row for row in db.scalars(select(Company))}
    for name,(url,published) in company_seeds().items():
        platform,board=identify(published or url)
        row=existing.get(url)
        if not row:
            db.add(Company(name=name,seed_url=url,platform=platform,board=board))
        elif published and not row.platform:
            row.platform,row.board=platform,board
    db.commit()


async def inspect_company(company, reader):
    pages = [company.seed_url]
    seen = set()
    rows = []
    career = ''
    platform = board = ''
    for _ in range(8):
        if not pages:
            break
        url = pages.pop(0)
        if url in seen:
            continue
        seen.add(url)
        try:
            response = await reader.request(url)
        except (httpx.HTTPError,ValueError):
            if not career and not rows: raise
            continue
        page = Page(str(response.url))
        page.feed(response.text)
        rows.extend(page.postings(company.name))
        platform, board = identify(page.url)
        if platform:
            career = page.url
            if platform not in ('workday','bamboohr') or rows: break
        if re.search('career|jobs|vacanc', page.url, re.I):
            career = page.url if not career else career
        links = [(u,t) for u,t in page.links if u.startswith('https://') and u not in seen]
        hosted = next(((u,identify(u)) for u,t in links if identify(u)[0] and not re.search(r'login|sign in|access application|candidate home',t+' '+u,re.I)), None)
        if hosted:
            linked, (platform, board) = hosted
            # A board identifier must occur in an actual employer link.
            career = career or linked
            if platform in ('workday','bamboohr') and linked not in seen:
                linked_page = await reader.request(linked)
                detail = Page(str(linked_page.url))
                detail.feed(linked_page.text)
                rows.extend(detail.postings(company.name))
            break
        host = urlsplit(page.url).hostname or ''
        root = host.removeprefix('www.')
        owned = [(u,t) for u,t in links if (urlsplit(u).hostname or '') == root or (urlsplit(u).hostname or '').endswith('.'+root)]
        job_links=[]
        for href,label in owned:
            title=' '.join(label.split())
            path=urlsplit(href).path
            if re.search(r'/(?:job|jobs|jobview|vacancy|positions|requisitions)/[^/?]+',path,re.I) and role_family(title) and 5<len(title)<180:
                job_links.append(href)
                rows.append(dict(url=href,title=title,company=company.name,location='Unspecified',description=''))
        # Inspect actual detail links first to capture location, expiry and description.
        pages[0:0]=[u for u in dict.fromkeys(job_links) if u not in pages]
        relevant = [u for u,t in owned if re.search(r'careers?|open positions|join (?:our|us)|jobs?|vacanc', u+' '+t, re.I)]
        following=[u for u,t in owned if re.fullmatch(r'\s*(?:next(?: page)?|›|»)\s*',t,re.I)]
        pages[0:0]=[u for u in dict.fromkeys(following) if u not in pages]
        pages.extend(u for u in dict.fromkeys(relevant) if u not in pages)
    if not platform:
        _,published=company_seeds().get(company.name,('',''))
        if published:
            platform,board=identify(published)
            career=career or published
    status = 'Public board linked' if platform and platform not in ('workday','bamboohr') else ('Public structured listings' if rows else 'Manual review · no public listings extracted')
    by_url={}
    for item in rows:
        if item['url'] not in by_url or item.get('description'): by_url[item['url']]=item
    return career,platform,board,status,list(by_url.values())


async def discover(session):
    with session() as db:
        # New ATS-hosted job URLs from other feeds supply additional employer boards.
        registered = {identify(c.seed_url) for c in db.scalars(select(Company))}
        registered.update((c.platform,c.board) for c in db.scalars(select(Company)))
        seeds = set(db.scalars(select(Company.seed_url)))
        for name,url,source in db.execute(select(Job.company, Job.url, Job.source).where(Job.closed == False)):
            platform, board = identify(url)
            if source=='hnjobs' and not platform:
                host=urlsplit(url).hostname or ''
                brand=re.sub(r'[^a-z0-9]','',(name or '').casefold())
                if brand and brand in host.replace('-','') and url.startswith('https://'):
                    base='https://'+host+'/'
                    if base not in seeds:
                        db.add(Company(name=name,seed_url=base))
                        seeds.add(base)
            if platform and (platform,board) not in registered and url not in seeds:
                db.add(Company(name=name or board,seed_url=url))
                registered.add((platform,board))
                seeds.add(url)
        db.commit()
        companies = db.scalars(select(Company)).all()
    limit = asyncio.Semaphore(6)
    async with httpx.AsyncClient(headers=HEADERS, timeout=12) as client:
        reader = PublicReader(client)
        async def check(c):
            async with limit:
                try:
                    result = await asyncio.wait_for(inspect_company(c,reader),45)
                    return c.id, result, ''
                except Exception as exc:
                    return c.id, None, str(exc)[:400] or type(exc).__name__
        checks = await asyncio.gather(*(check(c) for c in companies))
    results = []
    with session() as db:
        for company_id, result, error in checks:
            row = db.get(Company,company_id)
            row.checked = now()
            listings = []
            if result:
                row.career_url,row.platform,row.board,row.status,listings = result
            else:
                row.status = error
            results.append(('careers', str(company_id), listings, bool(result), False, error))
        db.commit()
    return results

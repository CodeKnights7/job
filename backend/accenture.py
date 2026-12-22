"""Discover Accenture India jobs through its published sitemap and public JobPosting data."""
import json
from bisect import bisect_right
from urllib.parse import parse_qs, urlsplit
from xml.etree import ElementTree

import httpx
from sqlalchemy import select

from .discovery import Page
from .models import IndexState, Posting
from .public_http import HEADERS, PublicReader

SITEMAP = 'https://www.accenture.com/in-en/jobpostings-sitemap.xml'
CURSOR = 'accenture:india:sitemap'
# Public AI posting links found on the employer site. Recheck membership and detail on every use.
FIRST_CHECK = ('ATCI-5730842-S2067254_en','ATCI-5041134-S1866846_en','ATCI-5790604-S2070921_en',
               'ATCI-5749192-S2067171_en','ATCI-5523874-S2023527_en','ATCI-5924534-S2077677_en',
               'ATCI-5904996-S2076179_en','ATCI-5668559-S2076235_en','ATCI-5531160-S2015922_en',
               'ATCI-5731733-S2066120_en')


class SitemapPage(list):
    """Commit the cursor together with the jobs after a successful batch."""
    def __init__(self, active_ids, cursor, retry_ids):
        super().__init__()
        self.active_ids=active_ids
        self.cursor=cursor
        self.retry_ids=retry_ids


async def read_india_jobs(reader, cursor, known, batch=60, retry_ids=()):
    response=await reader.request(SITEMAP)
    root=ElementTree.fromstring(response.content)
    if not root.tag.endswith('urlset'):
        raise ValueError('Unexpected Accenture sitemap')
    urls={}
    for loc in root.findall('./{*}url/{*}loc'):
        url=loc.text or ''
        parts=urlsplit(url)
        identifier=parse_qs(parts.query).get('id',[''])[0]
        if parts.hostname=='www.accenture.com' and parts.path=='/in-en/careers/jobdetails' and identifier:
            urls[identifier]=url
    if not urls: raise ValueError('Sitemap contains no recognized posting URLs')
    keys=sorted(urls)
    start=bisect_right(keys,cursor)
    selected=(keys[start:]+keys[:start])[:batch]
    # Review known matches in turn, while always making progress through unseen IDs.
    review=sorted(set(known).intersection(urls))
    revisit=bisect_right(review,cursor)
    retries=set(retry_ids).intersection(urls)
    check=list(dict.fromkeys([*sorted(retries)[:8],*(k for k in FIRST_CHECK if k in urls),*selected,*(review[revisit:]+review[:revisit])[:12]]))
    result=SitemapPage(set(keys),selected[-1],retries)
    consecutive_errors=0
    for key in check:
        try:
            detail=await reader.request(urls[key])
        except httpx.HTTPStatusError as exc:
            if exc.response.status_code in (404,410):
                result.active_ids.discard(key)
                retries.discard(key)
                consecutive_errors=0
                continue
            if exc.response.status_code not in (500,502,503,504): raise
            retries.add(key)
            consecutive_errors+=1
            if consecutive_errors>=3: raise
            continue
        except httpx.TransportError:
            retries.add(key)
            consecutive_errors+=1
            if consecutive_errors>=3: raise
            continue
        retries.discard(key)
        consecutive_errors=0
        page=Page(str(detail.url))
        page.feed(detail.text)
        items=list(page.postings('Accenture'))
        if page.expired_posting and not items: result.active_ids.discard(key)
        for item in items:
            item.update(source_id=key,company='Accenture',url=urls[key])
            result.append(item)
    return result


async def fetch_india_jobs(session):
    with session() as db:
        state=db.get(IndexState,CURSOR)
        cursor=state.value if state else ''
        retry_state=db.get(IndexState,CURSOR+':retry')
        retry_ids=json.loads(retry_state.value) if retry_state else []
        known=db.scalars(select(Posting.key).where(Posting.source=='accenture',Posting.board=='india',Posting.active==True)).all()
    async with httpx.AsyncClient(timeout=20,headers=HEADERS) as client:
        return await read_india_jobs(PublicReader(client),cursor,known,retry_ids=retry_ids)

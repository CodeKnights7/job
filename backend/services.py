import asyncio, json, os, re
from datetime import date
from html import unescape
from datetime import datetime, timezone
from urllib.parse import quote, urlsplit, urlunsplit, parse_qsl, urlencode
import httpx
from sqlalchemy import select
from .models import ApplyLink, Company, Job, SourceRun, Posting, PostingExpiry, Resume, IndexState, now
from .boards import SUPPORTED, fetch_board
from .public_http import PublicReader
from functools import lru_cache
from .db import Session
from .roles import role_family

HEADERS={'User-Agent':'CareerCompass/1.0 (personal public-job-board reader)','Accept':'application/json'}
_refresh_lock=asyncio.Lock()
DEFAULT_COMPANY_BOARDS=[
    {'source':'greenhouse','board':'anthropic'}, {'source':'greenhouse','board':'figma'},
    {'source':'greenhouse','board':'databricks'}, {'source':'greenhouse','board':'stripe'},
    {'source':'greenhouse','board':'scaleai'}, {'source':'greenhouse','board':'coinbase'},
    {'source':'greenhouse','board':'instacart'}, {'source':'greenhouse','board':'discord'},
    {'source':'greenhouse','board':'asana'}, {'source':'greenhouse','board':'airtable'},
    {'source':'greenhouse','board':'cloudflare'},
    {'source':'lever','board':'palantir','company':'Palantir'},
    {'source':'recruitee','board':'miaplaza.recruitee.com','company':'Miaplaza'},
    {'source':'personio','board':'ottonova.jobs.personio.de','company':'ottonova'},
    {'source':'teamtailor','board':'career.teamtailor.com','company':'Teamtailor'},
]
PUBLIC_FEEDS=['hnjobs','remoteok','remotive','jobicy','himalayas','arbeitnow']
PORTAL_ONLY=['Dice','Wonderin','LinkedIn','Indeed','Naukri','Foundit','Instahyre','Hirist','Cutshort','Wellfound','Glassdoor']

def configured_boards():
    try: boards=json.loads(os.getenv('COMPANY_BOARDS','[]'))
    except ValueError: boards=[]
    return boards if boards else DEFAULT_COMPANY_BOARDS

def clean(html):
    return re.sub(r'\s+',' ',unescape(re.sub(r'<[^>]+>',' ',html or ''))).strip()
def canonical_url(url):
    try:
        p=urlsplit(url.strip()); host=(p.hostname or '').lower().removeprefix('www.')
        if not host: return url.strip().rstrip('/')
        query=urlencode([(k,v) for k,v in parse_qsl(p.query,keep_blank_values=True) if not k.lower().startswith('utm_') and k.lower() not in ('ref','source','trackingid')])
        return urlunsplit((p.scheme.lower() or 'https',host,p.path.rstrip('/'),query,''))
    except Exception: return url.strip().rstrip('/')
def _job(source, data):
    if source=='greenhouse':
        return dict(published=data.get('first_published'),source_id=str(data.get('id','')),title=data.get('title','Untitled'),company='',location=(data.get('location') or {}).get('name','Unspecified'),url=data.get('absolute_url',''),description=clean(data.get('content','')))
    if source=='lever':
        cats=data.get('categories') or {}; loc=cats.get('location') or cats.get('allLocations') or 'Unspecified'
        return dict(source_id=str(data.get('id','')),title=data.get('text','Untitled'),company='',location=', '.join(loc) if isinstance(loc,list) else loc,url=data.get('hostedUrl',''),apply_url=data.get('applyUrl'),description=clean(' '.join([data.get('descriptionPlain') or data.get('description',''),*(part.get('content','') for part in data.get('lists',[])),data.get('additionalPlain','')])))
    if source=='ashby':
        return dict(published=data.get('publishedAt'),source_id=str(data.get('id','')),title=data.get('title','Untitled'),company='',location=data.get('location','Unspecified'),url=data.get('jobUrl',''),apply_url=data.get('applyUrl'),description=clean(data.get('descriptionPlain') or data.get('descriptionHtml','')))
    loc=data.get('location') or {}; loc=' / '.join(filter(None,[loc.get('city'),loc.get('region'),loc.get('country')])) if isinstance(loc,dict) else str(loc)
    sections=(data.get('jobAd') or {}).get('sections',{}) if isinstance(data.get('jobAd'),dict) else {}
    description=' '.join(section.get('text','') for section in sections.values()) or data.get('description','')
    return dict(published=data.get('releasedDate'),source_id=str(data.get('id','')),title=data.get('name','Untitled'),company='',location=loc or 'Unspecified',url=data.get('jobAdUrl') or data.get('applyUrl') or '',apply_url=data.get('applyUrl'),description=clean(description))

async def fetch_public_feed(source):
    """Fetch public, no-key job feeds and retain their original listing URLs."""
    async with httpx.AsyncClient(timeout=35,headers=HEADERS,follow_redirects=True) as c:
        reader=PublicReader(c)
        async def get_json(url,params=None):
            response=await reader.request(url,params=params) if params else await reader.request(url)
            return response.json()
        normalized=[]; retire_missing=False
        if source=='hnjobs':
            api='https://hacker-news.firebaseio.com/v0/'
            identifiers=await get_json(api+'jobstories.json')
            if not isinstance(identifiers,list): raise ValueError('Unexpected job-story index')
            for item_id in identifiers[:60]:
                item=await get_json(api+f'item/{int(item_id)}.json')
                if not item or item.get('type')!='job' or not item.get('url') or item.get('dead') or item.get('deleted'): continue
                title=clean(item['title'])
                employer=re.split(r'\s+(?:\((?:YC|W\d|S\d)|is hiring|hiring|hires|seeks)',title,1,flags=re.I)[0]
                normalized.append(dict(published=item.get('time'),source_id=str(item_id),title=title,company=employer if employer!=title else 'Unknown',
                                       url=item['url'],location='Unspecified',description=clean(item.get('text'))))
        elif source=='remoteok':
            payload=await get_json('https://remoteok.com/api')
            rows=[x for x in payload if isinstance(x,dict) and x.get('position') and x.get('id')]
            for x in rows:
                normalized.append(dict(published=x.get('date'),source_id=str(x.get('id')),title=x.get('position','Untitled'),company=x.get('company','Unknown'),location=x.get('location') or 'Remote',url=x.get('url') or x.get('apply_url',''),apply_url=x.get('apply_url'),description=clean(x.get('description',''))))
        elif source=='remotive':
            payload=await get_json('https://remotive.com/api/remote-jobs')
            retire_missing=True
            for x in payload['jobs']:
                normalized.append(dict(published=x.get('publication_date'),source_id=str(x.get('id','')),title=x.get('title','Untitled'),company=(x.get('company_name') or 'Unknown').strip(),location=x.get('candidate_required_location') or 'Remote',url=x.get('url',''),description=clean(x.get('description',''))))
        elif source=='jobicy':
            cursor=None; seen=set()
            for _ in range(30):
                params={'count':100}
                if cursor: params['cursor']=cursor
                payload=await get_json('https://jobicy.com/api/jobs',params)
                for x in payload['jobs']:
                    currency=x.get('salaryCurrency') or 'USD'
                    lo=x.get('annualSalaryMin'); hi=x.get('annualSalaryMax')
                    normalized.append(dict(published=x.get('pubDate'),source_id=str(x.get('id','')),title=x.get('jobTitle','Untitled'),company=x.get('companyName') or 'Unknown',location=x.get('jobGeo') or 'Remote',url=x.get('url',''),description=clean(x.get('jobDescription') or x.get('jobExcerpt','')),salary_min=float(lo) if lo else None,salary_max=float(hi) if hi else None,currency=currency))
                cursor=payload.get('nextCursor')
                if not cursor or cursor in seen: break
                seen.add(cursor)
                await asyncio.sleep(1.05)  # Jobicy asks for at most one request per second.
            # This API only includes recent jobs, so absence does not mean closed.
        elif source=='himalayas':
            cursor=None; seen=set(); retire_missing=True
            for _ in range(100):
                params={'limit':20}
                if cursor: params['cursor']=cursor
                payload=await get_json('https://himalayas.app/jobs/api',params)
                rows=payload['jobs']
                for x in rows:
                    lo=x.get('minSalary'); hi=x.get('maxSalary'); currency=x.get('currency') or 'USD'
                    annual=x.get('salaryPeriod') in ('annual','year','yearly')
                    normalized.append(dict(published=x.get('pubDate'),source_id=str(x.get('guid','')),title=x.get('title','Untitled'),company=x.get('companyName') or 'Unknown',location=', '.join(x.get('locationRestrictions') or (['Remote · location unverified'] if not x.get('timezoneRestrictions') or 5.5 in x['timezoneRestrictions'] else ['Remote · restricted time zones'])),url=x.get('guid') if str(x.get('guid','')).startswith('https://') else x.get('applicationLink') or '',apply_url=x.get('applicationLink'),expires=x.get('expiryDate'),description=clean(x.get('description') or x.get('excerpt','')),salary_min=float(lo) if annual and lo else None,salary_max=float(hi) if annual and hi else None,currency=currency))
                cursor=payload.get('nextCursor')
                if not cursor or cursor in seen: break
                seen.add(cursor)
            if cursor: retire_missing=False  # Guard against a page-cap truncation.
        elif source=='arbeitnow':
            page=1; retire_missing=False
            for _ in range(30):
                payload=await get_json('https://www.arbeitnow.com/api/job-board-api',{'page':page})
                rows=payload['data']
                for x in rows:
                    normalized.append(dict(published=x.get('created_at'),source_id=str(x.get('slug','')),title=x.get('title','Untitled'),company=x.get('company_name') or 'Unknown',location=x.get('location') or 'Unspecified',url=x.get('url',''),description=clean(x.get('description',''))))
                if not (payload.get('links') or {}).get('next'): break
                page+=1; await asyncio.sleep(1.05)
            else: retire_missing=False  # Guard against a page-cap truncation.
        if source not in PUBLIC_FEEDS: raise ValueError('Unknown feed')
        for item in normalized:
            if item.get('currency','').upper()=='INR':
                for key in ('salary_min','salary_max'):
                    if item.get(key) is not None: item[key] /= 100000
        return normalized,retire_missing

CAREER_SOURCES=SUPPORTED | {'careers','accenture'}


def board_plans(db):
    configured={(b['source'].lower(),str(b['board'])):str(b.get('company') or b['board']) for b in configured_boards()}
    for c in db.scalars(select(Company).where(Company.platform.in_(SUPPORTED))):
        configured[c.platform,c.board]=c.name
    if db.scalar(select(Company.id).where(Company.name=='Accenture').limit(1)):
        configured['accenture','india']='Accenture'
    return configured


def persist_results(db,results,names):
    resume=index_resume(db)
    evidence=resume.extracted_text if resume else ''
    jobs=db.scalars(select(Job)).all()
    urls={canonical_url(j.url):j for j in jobs}
    by_id={j.id:j for j in jobs}
    observations={(o.source,o.board,o.key):o for o in db.scalars(select(Posting))}
    def identity(j):
        return tuple(' '.join((v or '').casefold().split()) for v in (j.title,j.company,j.location))
    identities={identity(j):j for j in jobs if j.company and j.company!='Unknown'}
    # Legacy jobs with a known board can participate in authoritative closure immediately.
    from .discovery import identify
    observed_ids={o.job_id for o in observations.values() if o.board!='alert'}
    for j in jobs:
        if j.id in observed_ids: continue
        inferred_src,inferred_board=identify(j.url)
        board='public' if j.source in PUBLIC_FEEDS else inferred_board if inferred_src==j.source else j.company
        if (j.source,board) not in names: continue
        if not j.company: j.company=names[j.source,board] or board
        key=(j.source,board,j.source_id or canonical_url(j.url))
        if key not in observations:
            o=Posting(source=key[0],board=key[1],key=key[2],job_id=j.id,url=j.url,active=not j.closed)
            observations[key]=o
            db.add(o)
    summaries=[]
    for src,board,items,ok,complete,error in results:
        count=len(items)
        if ok and any(not isinstance(j.get('title'),str) or not str(j.get('url','')).startswith(('https://','http://')) for j in items):
            ok,complete,error=False,False,'Invalid posting title or URL'
        seen=set()
        if ok:
            for raw in items:
                data=raw.copy()
                stamp=data.get('published')
                if isinstance(stamp,(float,int)):
                    data['published']=datetime.fromtimestamp(stamp,timezone.utc).isoformat() if 0<stamp<32503680000 else None
                apply_url=data.pop('apply_url',None)
                expiry=data.pop('expires',None)
                data['company']=data.get('company') or names.get((src,board)) or board
                data['location']=data.get('location') or 'Unspecified'
                data.setdefault('description','')
                url=canonical_url(data['url'])
                key=(src,board,data.get('source_id') or url)
                seen.add(key)
                observation=observations.get(key)
                row=by_id.get(observation.job_id) if observation else None
                row=row or urls.get(url)
                provisional=Job(**data,source=src)
                alias=identities.get(identity(provisional))
                if not row and alias and alias.source!=src:
                    row=alias
                if not row and not role_family(provisional.title,provisional.description): continue
                if isinstance(expiry,(int,float)) and 0<expiry<32503680000:
                    db.merge(PostingExpiry(source=src,board=board,key=key[2],expires=datetime.fromtimestamp(expiry,tz=timezone.utc)))
                if not row:
                    row=provisional
                    db.add(row)
                    db.flush()
                    by_id[row.id]=row
                elif row.source==src or canonical_url(row.url)==url:
                    for field in ('title','company','location','description','salary_min','salary_max','currency'):
                        if field in data: setattr(row,field,data[field])
                    if url not in urls or urls[url] is row: row.url=data['url']
                if isinstance(apply_url,str) and apply_url.startswith('https://'):
                    db.merge(ApplyLink(job_id=row.id,url=apply_url))
                if data.get('published'): row.published=str(data['published'])[:80]
                if src in CAREER_SOURCES and data.get('description'): row.verified_at=now()
                row.last_seen=now()
                row.closed=False
                index_job(row,evidence)
                urls[url]=row
                if row.company!='Unknown': identities[identity(row)]=row
                if not observation:
                    observation=Posting(source=src,board=board,key=key[2],job_id=row.id,url=data['url'])
                    observations[key]=observation
                    db.add(observation)
                observation.active=True
                observation.url=data['url']
            if src in ('accenture','workday') and hasattr(items,'active_ids'):
                from .accenture import CURSOR
                state_key=CURSOR if src=='accenture' else 'workday:'+board
                db.merge(IndexState(key=state_key,value=items.cursor))
                if src=='accenture':
                    db.merge(IndexState(key=CURSOR+':retry',value=json.dumps(sorted(items.retry_ids))))
                for key,o in observations.items():
                    if key[:2]==(src,board) and key[2] not in items.active_ids: o.active=False
            if complete:
                for key,o in observations.items():
                    if key[:2]==(src,board) and key not in seen: o.active=False
        db.add(SourceRun(source=src,board=board,succeeded=ok,complete=ok and complete,count=count,error=error))
        summaries.append(dict(source=src,board=board,success=ok,skipped=False,count=count,error=error,complete=ok and complete))
    for expired in db.scalars(select(PostingExpiry).where(PostingExpiry.expires<=now())):
        observed=observations.get((expired.source,expired.board,expired.key))
        if observed: observed.active=False
    active={o.job_id for o in observations.values() if o.active}
    for o in observations.values():
        if o.board=='alert': continue
        row=by_id[o.job_id]
        if row.source in CAREER_SOURCES or row.source in PUBLIC_FEEDS:
            row.closed=o.job_id not in active
    live_urls={o.url for o in observations.values() if o.active}
    for o in observations.values():
        row=by_id[o.job_id]
        if o.active and row.url not in live_urls and (canonical_url(o.url) not in urls or urls[canonical_url(o.url)] is row): row.url=o.url
    db.commit()
    return summaries


async def refresh_sources():
    from .discovery import discover
    async with _refresh_lock:
        results=await discover(Session)
        with Session() as db:
            names=board_plans(db)
            names.update({(s,'public'):s for s in PUBLIC_FEEDS})
            plans=list(names)
            summaries=[]
            last=db.scalar(select(SourceRun).where(SourceRun.source=='remotive',SourceRun.succeeded==True).order_by(SourceRun.attempted.desc()).limit(1))
            if ('remotive','public') in plans and last and (now()-last.attempted.replace(tzinfo=timezone.utc)).total_seconds()<6*3600:
                plans.remove(('remotive','public'))
                summaries.append(dict(source='remotive',board='public',success=False,skipped=True,count=0,error='Using cached listings during the six-hour refresh interval'))
        semaphore=asyncio.Semaphore(4)
        async def retrieve(src,board):
            async with semaphore:
                try:
                    if src=='accenture':
                        from .accenture import fetch_india_jobs
                        return src,board,await fetch_india_jobs(Session),True,False,''
                    if src=='workday':
                        with Session() as db:
                            state=db.get(IndexState,'workday:'+board)
                            cursor=state.value if state else ''
                        return src,board,await fetch_board(src,board,cursor),True,False,''
                    if src in PUBLIC_FEEDS:
                        jobs,complete=await fetch_public_feed(src)
                    else:
                        jobs=await fetch_board(src,board)
                        complete=src!='teamtailor'
                    return src,board,jobs,True,complete,''
                except Exception as exc:
                    return src,board,[],False,False,str(exc)[:500] or type(exc).__name__
        results.extend(await asyncio.gather(*(retrieve(*plan) for plan in plans)))
        def save():
            with Session() as db:
                return persist_results(db,results,names)
        summaries.extend(await asyncio.to_thread(save))
        return summaries


PROFILE_SKILLS={
    'Python':['python'], 'FastAPI':['fastapi'], 'REST APIs':['rest api','rest apis'],
    'LLMs':['llm','llms','large language model'], 'RAG':['rag'], 'AI agents':['ai agents','multi-agent','multi agent','agentic'],
    'NLP':['nlp','natural language processing'], 'Machine learning':['machine learning','ml / dl','ml engineer'],
    'Deep learning':['deep learning','dl'], 'Transformers':['transformer','transformers'], 'BERT':['bert'],
    'DeBERTa':['deberta'], 'Embeddings':['embedding','embeddings'], 'Information retrieval':['information retrieval'],
    'Prompt engineering':['prompt engineering'],
    'Fine-tuning / LoRA':['fine-tuning','fine tuning','lora','peft'], 'PyTorch':['pytorch'],
    'Hugging Face':['huggingface','hugging face'], 'Scikit-learn':['scikit-learn','scikit learn'],
    'Sentence Transformers':['sentence transformers'], 'FAISS':['faiss'], 'BM25':['bm25'],
    'Hybrid retrieval':['hybrid retrieval'], 'Reranking':['reranking','re-ranking'],
    'Semantic search':['semantic search'], 'Docker':['docker'], 'SQL':['sql'],
    'React':['react'], 'Azure':['azure'], 'AWS':['aws'], 'Ollama':['ollama'],
    'MCP':['mcp'], 'XGBoost':['xgboost'], 'NetworkX':['networkx'],
    'OpenCV':['opencv'], 'EasyOCR':['easyocr'], 'SQLite':['sqlite'],
    'PostgreSQL':['postgresql','postgres'], 'MongoDB':['mongodb'],
    'DeepEval':['deepeval','deep eval','llm evaluation'],
}
SENIOR_MARKERS=['senior','staff','principal','director','head of','lead','architect']
LANGUAGES=['spanish','german','french','mandarin','chinese','japanese','korean','arabic','bulgarian','finnish','croatian','slovak','dutch','portuguese','italian','hindi']
ALIASES = {alias.casefold():name for name,aliases in PROFILE_SKILLS.items() for alias in aliases}
SKILLS = re.compile(r'(?<!\w)('+'|'.join(re.escape(a) for a in sorted(ALIASES,key=len,reverse=True))+r')(?!\w)', re.I)
INDIA_NAMES = 'india|bengaluru|bangalore|chennai|hyderabad|pune|mumbai|noida|gurugram|gurgaon|delhi|kolkata|ahmedabad|kochi|coimbatore|jaipur|indore|bhubaneswar|thiruvananthapuram|chandigarh|nagpur|surat|lucknow|trivandrum|vadodara|visakhapatnam|mysuru|mysore|madurai|raipur|patna|ranchi|nashik|vijayawada|bhopal|gandhinagar|faridabad'.split('|')
INDIA = re.compile(r'\b(?:'+'|'.join(INDIA_NAMES)+r')\b',re.I)


@lru_cache(maxsize=8)
def candidate_skills(text):
    found={ALIASES[m.group().casefold()] for m in SKILLS.finditer(text)}
    # User confirmed this practical LLM-evaluation experience in the master-resume
    # instructions; keep it eligible even if the uploaded DOCX omits the keyword.
    if text.strip(): found.add('DeepEval')
    return found


@lru_cache(maxsize=16)
def employment_months(text, today):
    months = ['jan','feb','mar','apr','may','jun','jul','aug','sep','oct','nov','dec']
    period = r'((?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*)\.?\s+(\d{4})'
    work = re.search(r'(?im)^(?:work |professional |employment )?(?:experience|employment history)\s*$([\s\S]*?)(?=^(?:education|(?:key )?projects|certifications|achievements.*)$|\Z)',text)
    if not work: return None
    covered = set()
    current = today.year*12+today.month-1
    for m in re.finditer(period+r'\s*[-–—]\s*(?:(present|current)|'+period+r')',work[1],re.I):
        first = int(m[2])*12+months.index(m[1][:3].lower())
        stop = current if m[3] else int(m[5])*12+months.index(m[4][:3].lower())
        covered.update(range(first,min(current,stop)))
    return len(covered) if covered else None


def eligibility(job):
    jd = (job.description or '').casefold()
    location = (job.location or '').casefold()
    india = bool(INDIA.search(location)) and 'india time zone supported' not in location
    currency = (job.currency or 'INR').upper()
    maximum = job.salary_max
    if maximum is None and (india or not location or location == 'unspecified'):
        cap = re.search(r'(?:up to|maximum|capped at|(?:₹|inr|rs\.?)?\s*\d+(?:\.\d+)?\s*[-–]\s*)\s*(?:₹|inr|rs\.?)?\s*(\d+(?:\.\d+)?)\s*(?:lpa|lakhs? per annum)',jd)
        if cap: maximum,currency=float(cap[1]),'INR'
    below = currency=='INR' and maximum is not None and maximum<=15 and (india or location in ('','unspecified'))
    restricted = not india and bool(re.search(r'(?:must (?:already )?(?:be (?:legally )?authorized|reside|be based|live) in (?!india)|(?:us|u\.s\.) (?:citizenship required|citizens only)|(?:cannot|do not|will not|unable to) (?:provide |offer )?(?:visa )?sponsor|no (?:visa )?sponsorship)',jd))
    worldwide = bool(re.search(r'worldwide|anywhere in the world|work from anywhere|globally remote',location+' '+jd))
    mobility = bool(re.search(r'(?:visa sponsorship|relocation (?:assistance|support|provided))',jd))
    return {'blocked':below or restricted,'salary':'Below India floor' if below else ('Undisclosed / unverified' if maximum is None else 'Range disclosed'),
            'location':'India' if india else ('Authorization restriction' if restricted else ('Worldwide remote' if worldwide else ('Relocation or visa support mentioned' if mobility else 'Location and authorization need review'))),
            'geography_verified':india or worldwide or mobility}


def index_job(job,evidence):
    family=role_family(job.title,job.description)
    job.search_family=family if job.source!='social-lead' and family and not eligibility(job)['blocked'] and (not evidence or match(job,evidence)[0]>0) else ''
    job.score=match(job,evidence)[0] if job.search_family and evidence else 0


def match(job,candidate_text=''):
    title=(job.title or '').casefold()
    jd=title+' '+(job.description or '').casefold()
    proven=candidate_skills(candidate_text)
    relevant=list(dict.fromkeys(ALIASES[m.group().casefold()] for m in SKILLS.finditer(jd)))
    found=[name for name in relevant if name in proven]
    missing=[name for name in relevant if name not in proven]
    overlap=len(found)/len(relevant) if relevant else 0
    score=round(65*bool(role_family(title,job.description))+35*overlap)
    senior=any(re.search(r'\b'+term+r'\b',title) for term in SENIOR_MARKERS)
    if re.search(r'\b(?:ux|user experience|clinical) research engineer\b',title) and not any(k in relevant for k in ('LLMs','Machine learning','NLP','RAG')): score=min(score,40)
    if senior:
        score=max(0,score-30)
        missing.append('Seniority needs review')
    if re.search(r'\b(manager|director|head of)\b',title): score=min(5,score)
    years = [int(x) for x in re.findall(r'\b(\d{1,2})(?:\s*[-–]\s*\d{1,2})?\s*\+?\s*years?(?:\s+of)?(?:\s+(?:relevant |professional |industry |work )?experience)?',jd)]
    years += [int(x) for x in re.findall(r'\b(?:minimum(?: of)?|at least)\s+(\d{1,2})\s*\+?\s*years?',jd)]
    if years:
        if max(years)>2:
            missing.append(f'Check {max(years)}-year experience requirement')
            score=0
        duration=employment_months(candidate_text,date.today())
        if max(years)<=2 and (duration is None or max(years)*12>duration):
            missing.append(f'Check {max(years)}-year experience requirement against dated employment')
            score=max(0,score-12) if max(years)<=2 else min(48,score)
    for language in LANGUAGES:
        if language in title and re.search('speaker|fluent|native|bilingual',title) and language not in candidate_text.casefold():
            missing.append('Verify '+language.title()+' proficiency')
            score=max(0,score-40)
    check=eligibility(job)
    if check['blocked']: score=0
    if not check['geography_verified']: score=min(60,max(0,score-12))
    return score if candidate_text else 0,found,missing


def index_resume(db, force=False):
    resume=db.scalar(select(Resume).where(Resume.is_master==True).order_by(Resume.id.desc()))
    version=f"roles-v6:{resume.id if resume else 0}:{date.today():%Y-%m}"
    state=db.get(IndexState,'match')
    if force or not state or state.value!=version:
        if resume and resume.path.lower().endswith('.docx'):
            from io import BytesIO
            from docx import Document
            from .application_pack import docx_text
            from .storage import store
            if store.exists(resume.path):
                resume.extracted_text=docx_text(Document(BytesIO(store.read_bytes(resume.path)))) or resume.extracted_text
        for job in db.scalars(select(Job).execution_options(yield_per=128)):
            index_job(job,resume.extracted_text if resume else '')
        db.merge(IndexState(key='match',value=version))
        db.commit()
    return resume


def source_overview(db):
    out=[]
    configured=[{'source':src,'board':board} for src,board in board_plans(db)]
    specs=[(x['source'].lower(),str(x['board']),f"{x['source'].title()} · {x['board']}",'AUTOMATED') for x in configured]
    specs.extend((s,'public',{'hnjobs':'Hacker News hiring posts','remoteok':'Remote OK','remotive':'Remotive','jobicy':'Jobicy','himalayas':'Himalayas','arbeitnow':'Arbeitnow'}[s],'AUTOMATED') for s in PUBLIC_FEEDS)
    specs.extend((x.lower().replace(' ','') ,'',x,'EMAIL-ALERT / MANUAL') for x in PORTAL_ONLY)
    for portal in ('linkedin','naukri'):
        if os.getenv(portal.upper()+'_FEED_URL'):
            specs.append((portal+'-feed','publisher',portal.title()+' publisher feed','AUTHORIZED FEED'))
    social_boards=db.scalars(select(SourceRun.board).where(SourceRun.source=='social').distinct()).all()
    specs.extend(('social',board,board,'AUTOMATED') for board in social_boards)
    if not os.getenv('BRAVE_SEARCH_API_KEY') and 'Indexed search' not in social_boards:
        specs.append(('social','Indexed search','Indexed hiring search','SEARCH KEY REQUIRED'))
    specs.append(('manual','','Email alerts / URL import','MANUAL'))
    for key,board,name,mode in specs:
        q=select(SourceRun).where(SourceRun.source==key,SourceRun.board==board).order_by(SourceRun.attempted.desc())
        run=db.scalar(q.limit(1)); success=db.scalar(select(SourceRun).where(SourceRun.source==key,SourceRun.board==board,SourceRun.succeeded==True).order_by(SourceRun.attempted.desc()).limit(1))
        out.append({'source':name,'mode':mode,'last_attempt':run.attempted.replace(tzinfo=timezone.utc).isoformat() if run else None,'last_success':success.attempted.replace(tzinfo=timezone.utc).isoformat() if success else None,'count':success.count if success else 0,'error':run.error if run else ('Awaiting first refresh' if mode in ('AUTOMATED','MANUAL') else 'Configure an official alert or import a URL')})
    return out

def schedule(app, cycle=None):
    if os.getenv('ENABLE_SCHEDULER','true').lower()!='true': return
    from apscheduler.schedulers.asyncio import AsyncIOScheduler
    from zoneinfo import ZoneInfo
    s=AsyncIOScheduler(timezone=ZoneInfo('Asia/Kolkata'))
    s.add_job(cycle or refresh_sources,'cron',hour='8,20',minute=0,id='job-refresh',max_instances=1,coalesce=True,misfire_grace_time=3600)
    s.start(); app.state.scheduler=s

import asyncio
import re
from urllib.parse import quote
from xml.etree import ElementTree

import httpx

from .public_http import HEADERS, PublicReader

SUPPORTED = {'greenhouse','lever','ashby','smartrecruiters','workable','personio','recruitee','teamtailor','workday'}


def listing_rows(payload, key):
    rows = payload if key is None else payload[key]
    if not isinstance(rows,list):
        raise ValueError("Invalid listing collection")
    return rows


def annual_salary(record):
    pay=record.get('salaryRange') or {}
    components=(record.get('compensation') or {}).get('summaryComponents') or []
    for part in components:
        if part.get('compensationType')=='Salary' and part.get('interval')=='1 YEAR':
            pay={'currency':part.get('currencyCode'),'interval':'annual','min':part.get('minValue'),'max':part.get('maxValue')}
            break
    if str(pay.get('interval','')).lower() not in ('annual','year','yearly','per-year','per year') or not pay.get('currency'):
        return {}
    currency=pay['currency'].upper()
    result={'currency':currency}
    for name in ('min','max'):
        amount=pay.get(name)
        result['salary_'+name]=amount/(100000 if currency=='INR' else 1) if isinstance(amount,(int,float)) else None
    return result


async def read_board(reader, source, board, cursor=''):
    from .services import _job, clean
    if not re.fullmatch(r'[\w.-]+', board):
        raise ValueError("Invalid published board identifier")
    if source=='workday':
        from .workday import read_workday
        return await read_workday(reader,board,cursor)
    slug = quote(board, safe='-_.')
    urls = {
        'greenhouse': f'https://boards-api.greenhouse.io/v1/boards/{slug}/jobs?content=true',
        'lever': f'https://api.lever.co/v0/postings/{slug}',
        'ashby': f'https://api.ashbyhq.com/posting-api/job-board/{slug}?includeCompensation=true',
        'smartrecruiters': f'https://api.smartrecruiters.com/v1/companies/{slug}/postings',
        'workable': f'https://www.workable.com/api/accounts/{slug}?details=true',
    }
    if source in ('personio','teamtailor','recruitee'):
        suffixes = {'personio':('.jobs.personio.de','.jobs.personio.com'),'teamtailor':('.teamtailor.com',),'recruitee':('.recruitee.com',)}
        if not board.endswith(suffixes[source]):
            raise ValueError("Expected the published board hostname")
        path = {'personio':'xml','teamtailor':'jobs.rss','recruitee':'api/offers/'}[source]
        response = await reader.request(f'https://{board}/{path}')
        if source == 'recruitee':
            return [dict(source_id=str(x['id']), title=x['title'],url=x['careers_url'],location=x.get('location') or 'Unspecified',
                         description=clean(x.get('description','')+' '+(x.get('requirements') or ''))) for x in listing_rows(response.json(),'offers')]
        xml = ElementTree.fromstring(response.content)
        if source == 'personio':
            if xml.tag != 'workzag-jobs':
                raise ValueError('Unexpected Personio feed')
            return [dict(source_id=x.findtext('id'),title=x.findtext('name'),url=f"https://{board}/job/{x.findtext('id')}",
                         location=x.findtext('office') or 'Unspecified',description=clean(' '.join(el.text or '' for el in x.findall('.//jobDescription/value')))) for x in xml.findall('position')]
        if xml.find('channel') is None:
            raise ValueError('Unexpected RSS feed')
        return [dict(source_id=x.findtext('guid') or x.findtext('link'),title=x.findtext('title'),url=x.findtext('link'),
                     description=clean(x.findtext('description')),location=x.findtext('{*}location') or 'Unspecified') for x in xml.findall('.//item')]
    url = urls[source]
    items = []
    seen = set()
    for page in range(1000):
        params = {}
        if source == 'lever':
            params = {'mode':'json','skip':len(items),'limit':100}
        if source == 'smartrecruiters':
            params = {'offset':len(items),'limit':100}
        payload = (await reader.request(url, params=params or None) if params else await reader.request(url)).json()
        key = {'lever':None,'smartrecruiters':'content'}.get(source,'jobs')
        batch = listing_rows(payload,key)
        if source == 'smartrecruiters':
            # Summary records omit the job URL and description. Resolve the public posting.
            for x in batch:
                detail = (await reader.request(url+'/'+quote(str(x['id']),safe=''))).json()
                items.append(_job(source,detail))
        elif source == 'workable':
            for x in batch:
                loc = x.get('location') or {}
                items.append(dict(source_id=str(x.get('shortcode') or x['id']),title=x['title'],url=x.get('shortlink') or x['url'],
                                  location=loc.get('location_str') or ', '.join(filter(None,(x.get('city'),x.get('country')))) or 'Unspecified',
                                  description=clean(x.get('description') or x.get('full_description'))))
        else:
            items.extend({**_job(source,x),**annual_salary(x)} for x in batch if x.get('isListed',True))
        if source not in ('lever','smartrecruiters') or len(batch)<100:
            break
        marker = str(batch[-1]['id'])
        if marker in seen:
            raise ValueError('Repeated pagination cursor')
        seen.add(marker)
        if source == 'smartrecruiters' and len(items)>=payload.get('totalFound',float('inf')):
            break
    else:
        raise ValueError('Board pagination limit reached')
    if any(not x.get('url') or not x.get('title') for x in items):
        raise ValueError('Board returned incomplete posting records')
    return items


async def fetch_board(source, board, cursor=''):
    async with httpx.AsyncClient(headers=HEADERS, timeout=25) as client:
        return await read_board(PublicReader(client),source,board,cursor)

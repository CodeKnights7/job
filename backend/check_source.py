"""Read-only live checks. No changes to the user's jobs or application tracker."""
import argparse
import asyncio

import httpx

from .boards import SUPPORTED, fetch_board
from .discovery import inspect_company, company_seeds
from .models import Company
from .public_http import HEADERS, PublicReader
from .services import PUBLIC_FEEDS, fetch_public_feed


async def check(source, board):
    if source == 'accenture' or (source == 'company' and board.casefold()=='accenture'):
        from .accenture import read_india_jobs
        from .roles import role_family
        async with httpx.AsyncClient(headers=HEADERS,timeout=20) as client:
            page=await read_india_jobs(PublicReader(client),'',[],batch=5)
            rows=[job for job in page if role_family(job['title'],job['description'])]
            print('Accenture India',len(page.active_ids),'sitemap URLs,',len(page),'details,',len(rows),'target roles in sample')
    elif source == 'company':
        seeds=company_seeds()
        async with httpx.AsyncClient(headers=HEADERS,timeout=12) as client:
            career,platform,tenant,status,rows=await inspect_company(Company(name=board,seed_url=seeds[board][0]),PublicReader(client))
            if platform=='workday' and tenant:
                rows=await fetch_board(platform,tenant)
                status='Public Workday sitemap · partial check'
            print(board,career,platform,tenant,status,len(rows))
    elif source in PUBLIC_FEEDS:
        rows,complete=await fetch_public_feed(source)
        print(source,len(rows),'listings','complete' if complete else 'partial')
    else:
        rows=await fetch_board(source,board)
        print(source,board,len(rows),'listings')
    if rows:
        print(rows[0]['title'],rows[0]['url'])


async def verify_all():
    boards={'greenhouse':'anthropic','lever':'palantir','ashby':'openai','smartrecruiters':'Freshworks',
            'workday':'postman.wd108.myworkdayjobs.com','workable':'huggingface','recruitee':'miaplaza.recruitee.com','personio':'ottonova.jobs.personio.de',
            'teamtailor':'career.teamtailor.com'}
    semaphore=asyncio.Semaphore(4)
    async def probe(source,board):
        async with semaphore:
            try:
                await check(source,board)
            except Exception as exc:
                print('FAILED',source,board,str(exc) or type(exc).__name__,flush=True)
    await asyncio.gather(*(probe(s,b) for s,b in [*boards.items(),('accenture','india'),*((s,'') for s in PUBLIC_FEEDS)]))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source',choices=['all','company','accenture',*sorted(SUPPORTED),*PUBLIC_FEEDS])
    parser.add_argument('board',nargs='?',default='')
    args=parser.parse_args()
    try:
        asyncio.run(verify_all() if args.source=='all' else check(args.source,args.board))
    except Exception as exc:
        raise SystemExit(str(exc) or type(exc).__name__) from None

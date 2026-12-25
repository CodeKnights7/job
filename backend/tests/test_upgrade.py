import asyncio
import os
import tempfile
import unittest
from datetime import date
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch

import httpx
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

from backend import application_pack, services
from backend.alerts import extract_alert, import_alert, read_alert_folder, read_mailbox
from backend.boards import annual_salary, read_board
from backend.discovery import identify, inspect_company
from backend.models import Base, Company, Job, Posting, Resume
from backend.public_http import PublicReader
from backend.services import eligibility, employment_months, match, persist_results


class ParsingTests(unittest.TestCase):
    def test_portal_alerts_are_direct_and_labelled(self):
        tests={'dice':'https://www.dice.com/job-detail/example-record','linkedin':'https://www.linkedin.com/comm/jobs/view/123?utm_source=email',
               'indeed':'https://in.indeed.com/viewjob?jk=abc','naukri':'https://www.naukri.com/job-listings-ai-engineer-123',
               'foundit':'https://www.foundit.in/job/ai-123','instahyre':'https://www.instahyre.com/job-123',
               'hirist':'https://www.hirist.tech/j/ai-123','cutshort':'https://cutshort.io/job/ai-123',
               'wellfound':'https://wellfound.com/jobs/123','glassdoor':'https://www.glassdoor.com/job-listing/ai-123'}
        for portal,url in tests.items():
            with self.subTest(portal=portal):
                raw=f'Subject: Jobs\nContent-Type: text/html\n\n<a href="{url}">AI Engineer at Example</a><a href="https://example.com/preferences">Unsubscribe</a>'.encode()
                items=extract_alert(raw)
                self.assertEqual(len(items),1)
                self.assertEqual((items[0]['source'],items[0]['company']),(portal+'-email','Example'))

    def test_board_identification(self):
        urls={'greenhouse':'https://boards.greenhouse.io/embed/job_board?for=demo','ashby':'https://jobs.ashbyhq.com/demo/123',
              'lever':'https://jobs.lever.co/demo','workable':'https://apply.workable.com/demo/','smartrecruiters':'https://jobs.smartrecruiters.com/Demo/123',
              'workday':'https://demo.wd3.myworkdayjobs.com/Careers','personio':'https://demo.jobs.personio.de','teamtailor':'https://demo.teamtailor.com/jobs',
              'bamboohr':'https://demo.bamboohr.com/careers','recruitee':'https://demo.recruitee.com/o/post'}
        for platform,url in urls.items():
            self.assertEqual(identify(url)[0],platform)
        self.assertEqual(identify('https://jobs.lever.co.example.org/demo'),('',''))

    def test_resume_scope_and_skill_boundaries(self):
        base='Alex\nWork experience\nEngineer | Jan 2024 – Jan 2025\nEducation\nJan 2010 – Present'
        self.assertEqual(employment_months(base,date(2026,12,1)),12)
        job=Job(title='AI Engineer',description='storage and PostgreSQL. Minimum 5 years of experience',location='India')
        score,found,missing=match(job,base+' PostgreSQL')
        self.assertNotIn('RAG',found)
        self.assertNotIn('SQL',found)
        self.assertLess(score,50)
        self.assertTrue(any('5-year' in m for m in missing))

    def test_tailored_summary_is_natural_and_uses_existing_summary_heading(self):
        from types import SimpleNamespace
        material=application_pack.materials(
            'Alex Morgan\nProfessional Summary\nOld summary text.\nSkills\nPython: Python\nExperience\nBuilt a Python service for production search.',
            SimpleNamespace(title='Gen AI Engineer',company='Example'), ['LLMs','Python'])
        self.assertIn('Professional Summary',material['resume_text'])
        self.assertNotIn('Target role:',material['resume_text'])
        self.assertNotIn('Relevant skills:',material['resume_text'])
        self.assertTrue(material['summary'].startswith('I build AI systems that go all the way to production'))
        self.assertIn('generative AI applications',material['summary'])

    def test_salary_and_work_authorization(self):
        self.assertEqual(annual_salary({'salaryRange':{'min':1200000,'max':1500000,'currency':'INR','interval':'per-year'}})['salary_max'],15)
        self.assertEqual(annual_salary({'salaryRange':{'min':20,'max':40,'currency':'USD','interval':'hourly'}}),{})
        job=Job(title='NLP Engineer',location='Chennai',description='INR 12–15 LPA')
        self.assertTrue(eligibility(job)['blocked'])
        job.description='Salary undisclosed'
        self.assertFalse(eligibility(job)['blocked'])
        job.location='Remote, US'
        job.description='Must already be authorized in the United States'
        self.assertTrue(eligibility(job)['blocked'])

    def test_groq_accepts_only_evidenced_labels_and_falls_back(self):
        job=Job(title='AI Engineer',description='RAG, Python')
        for response,expected in [({'skills':['RAG','Python']},'Groq skill ranking'),({'skills':['invented']},'Local matching · Groq unavailable')]:
            fake=Mock()
            import json
            fake.json.return_value={'choices':[{'message':{'content':json.dumps(response)}}]}
            with patch.dict(os.environ,{'GROQ_API_KEY':'test'}),patch.object(application_pack,'_retry_after',0),patch('httpx.post',return_value=fake):
                ordered,method=application_pack.order_skills(job,['Python','RAG'])
                self.assertEqual(method,expected)
                self.assertEqual(set(ordered),{'Python','RAG'})
        with patch.dict(os.environ,{'GROQ_API_KEY':''}),patch('httpx.post') as request:
            application_pack.order_skills(job,['Python'])
            request.assert_not_called()

    def test_independent_candidate_facts(self):
        base='Alex\nProfessional Summary\nI build data tools.\nSkills\nBackend: Python\nSearch: RAG\nExperience\nBuilt a Python service to index product documentation.'
        job=Job(title='Search Engineer',company='Example')
        output=application_pack.materials(base,job,['RAG'])
        self.assertLess(output['resume_text'].index('Search: RAG'),output['resume_text'].index('Backend: Python'))
        self.assertIn('Built a Python service',output['application_answer'])
        self.assertNotIn('TCS',str(output))
        self.assertIn('I build data tools.',output['resume_text'])


class AdapterTests(unittest.IsolatedAsyncioTestCase):
    async def test_smartrecruiters_uses_individual_posting_details(self):
        reader=AsyncMock()
        overview=Mock()
        overview.json.return_value={'content':[{'id':'1'}],'totalFound':1}
        detail=Mock()
        detail.json.return_value={'id':'1','name':'Engineer','jobAdUrl':'https://jobs.smartrecruiters.com/Demo/1',
                                 'jobAd':{'sections':{'jobDescription':{'text':'<p>Python</p>'}}}}
        reader.request.side_effect=[overview,detail]
        jobs=await read_board(reader,'smartrecruiters','Demo')
        self.assertEqual(jobs[0]['description'],'Python')
        self.assertTrue(reader.request.await_args.args[0].endswith('/postings/1'))

    async def test_lever_pagination(self):
        first=Mock()
        first.json.return_value=[{'id':str(i),'text':'AI Engineer','hostedUrl':f'https://jobs.lever.co/demo/{i}'} for i in range(100)]
        end=Mock()
        end.json.return_value=[]
        reader=AsyncMock()
        reader.request.side_effect=[first,end]
        self.assertEqual(len(await read_board(reader,'lever','demo')),100)
        self.assertEqual(reader.request.await_args.kwargs['params']['skip'],100)

    async def test_invalid_payload_does_not_signal_empty_board(self):
        reader=AsyncMock()
        response=Mock()
        response.json.return_value={'error':'Not a board'}
        reader.request.return_value=response
        with self.assertRaises(KeyError):
            await read_board(reader,'greenhouse','demo')

    async def test_public_page_discovery(self):
        html={'https://example.test/':'<a href="/careers">Careers</a>',
              'https://example.test/careers':'<a href="https://jobs.lever.co/example">Browse roles</a>'}
        reader=SimpleNamespace(request=AsyncMock(side_effect=lambda url:SimpleNamespace(url=url,text=html[url])))
        result=await inspect_company(Company(name='Example',seed_url='https://example.test/'),reader)
        self.assertEqual(result[:3],('https://example.test/careers','lever','example'))

    async def test_robots_wildcard_and_redirect(self):
        def respond(req):
            if req.url.path=='/robots.txt': return httpx.Response(301,headers={'Location':'/rules'})
            if req.url.path=='/rules': return httpx.Response(200,text='User-agent: *\nDisallow: /private*\n')
            self.fail('Restricted page was fetched')
        async with httpx.AsyncClient(transport=httpx.MockTransport(respond)) as client:
            with patch('backend.public_http.public_host',new=AsyncMock(return_value='example.test')):
                with self.assertRaisesRegex(ValueError,'robots.txt'):
                    await PublicReader(client).request('https://example.test/private-job')


class PersistenceTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.engine=create_engine('sqlite:///'+str(Path(self.tmp.name)/'jobs.db'))
        Base.metadata.create_all(self.engine)
        self.session=sessionmaker(self.engine,expire_on_commit=False)

    def tearDown(self):
        self.engine.dispose()
        self.tmp.cleanup()

    def test_duplicate_lifecycle_and_reopen(self):
        item=dict(source_id='7',title='AI Engineer',company='Demo',location='India',description='Python',url='https://example.test/job')
        def sync(db,source,items,complete=True):
            persist_results(db,[(source,'demo',items,True,complete,'')],{(source,'demo'):'Demo'})
        with self.session() as db:
            sync(db,'lever',[item])
            sync(db,'greenhouse',[dict(item,url='https://example.test/alias')])
            self.assertEqual(len(db.scalars(select(Job)).all()),1)
            self.assertEqual(len(db.scalars(select(Posting)).all()),2)
            sync(db,'lever',[])
            self.assertFalse(db.scalar(select(Job)).closed)
            sync(db,'greenhouse',[],False)
            self.assertFalse(db.scalar(select(Job)).closed)
            sync(db,'greenhouse',[])
            self.assertTrue(db.scalar(select(Job)).closed)
            sync(db,'lever',[item])
            self.assertFalse(db.scalar(select(Job)).closed)

    def test_email_folder_replay_is_idempotent(self):
        path=Path(self.tmp.name)/'alerts'
        path.mkdir()
        (path/'alert.eml').write_bytes(b'Subject: AI Engineer\n\nhttps://www.linkedin.com/jobs/view/42')
        self.assertEqual(read_alert_folder(self.session,path)[1],1)
        self.assertEqual(read_alert_folder(self.session,path)[1],0)

    def test_imap_uses_readonly_and_persists_cursor(self):
        msg=b'Subject: NLP Engineer\n\nhttps://www.indeed.com/viewjob?jk=demo'
        mail=Mock()
        mail.select.return_value=('OK',[b'1'])
        mail.response.return_value=('UIDVALIDITY',[b'11'])
        mail.uid.side_effect=lambda cmd,*args: ('OK',[b'3']) if cmd=='search' else ('OK',[(b'3',msg)])
        with patch('imaplib.IMAP4_SSL') as client:
            client.return_value.__enter__.return_value=mail
            self.assertEqual(read_mailbox(self.session,'mail.test','user','test','Alerts')[:2],(True,1))
            self.assertEqual(read_mailbox(self.session,'mail.test','user','test','Alerts')[:2],(True,0))
        mail.select.assert_called_with('"Alerts"',readonly=True)

    def test_disclosed_expiry_closes_partial_source(self):
        item=dict(title='ML Engineer',url='https://example.test/closed',expires=1)
        with self.session() as db:
            persist_results(db,[('himalayas','public',[item],True,False,'')],{})
            self.assertTrue(db.scalar(select(Job)).closed)

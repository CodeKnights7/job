import os, tempfile, unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from backend.services import clean, match, _job, canonical_url, refresh_sources, schedule
from backend.models import Base, Job, SourceRun
import backend.services as services

class ServiceTests(unittest.TestCase):
    def test_html_cleanup(self):
        self.assertEqual(clean('<p>Python AI</p>'), 'Python AI')
    def test_greenhouse_mapping(self):
        j=_job('greenhouse',{'id':3,'title':'AI Engineer','absolute_url':'https://x/jobs/3','location':{'name':'India'},'content':'<p>LLM</p>'})
        self.assertEqual(j['source_id'],'3'); self.assertEqual(j['location'],'India'); self.assertIn('LLM',j['description'])
    def test_lever_mapping(self):
        j=_job('lever',{'id':'lev-1','text':'NLP Engineer','hostedUrl':'https://x/jobs/1','categories':{'location':'India'},'descriptionPlain':'Python and NLP'})
        self.assertEqual(j['source_id'],'lev-1'); self.assertEqual(j['location'],'India'); self.assertIn('Python',j['description'])
    def test_ashby_mapping(self):
        j=_job('ashby',{'id':'ash-1','title':'LLM Engineer','jobUrl':'https://x/jobs/2','location':'Remote','descriptionPlain':'RAG systems'})
        self.assertEqual(j['source_id'],'ash-1'); self.assertEqual(j['location'],'Remote'); self.assertIn('RAG',j['description'])
    def test_smartrecruiters_mapping(self):
        j=_job('smartrecruiters',{'id':'sr-1','name':'AI Engineer','applyUrl':'https://x/jobs/3','location':{'city':'Chennai','country':'India'},'description':'AI'})
        self.assertEqual(j['source_id'],'sr-1'); self.assertEqual(j['location'],'Chennai / India'); self.assertEqual(j['url'],'https://x/jobs/3')
    def test_canonical_url_drops_tracking(self):
        self.assertEqual(canonical_url('https://www.example.com/job/1/?utm_source=x#apply'),'https://example.com/job/1')
    def test_match_score_bounds(self):
        j=Job(title='AI Engineer',company='Test',location='India',url='https://x',description='python machine learning NLP LLM RAG')
        score,found,missing=match(j,'python machine learning NLP LLM RAG')
        self.assertEqual(score,100); self.assertIn('Python',found); self.assertEqual(missing,[])
    def test_role_match_uses_resume_evidence_and_downgrades_senior_roles(self):
        resume='AI Engineer Python FastAPI RAG FAISS BM25 Docker React'
        role=Job(title='AI Engineer',company='A',location='Remote',url='https://a',description='Python FastAPI RAG FAISS BM25 Docker')
        senior=Job(title='Senior AI Engineer',company='A',location='Remote',url='https://b',description='Python FastAPI RAG FAISS BM25 Docker')
        unrelated=Job(title='Accountant',company='A',location='Remote',url='https://c',description='Ledger auditing tax')
        analyst=Job(title='Generative AI Analyst | Spanish Speaker',company='A',location='Remote',url='https://d',description='Python RAG')
        self.assertGreater(match(role,resume)[0],match(senior,resume)[0])
        self.assertGreater(match(role,resume)[0],match(unrelated,resume)[0])
        self.assertLess(match(analyst,resume)[0],match(role,resume)[0])
        self.assertTrue(any('Spanish' in x for x in match(analyst,resume)[2]))
    def test_scheduler_is_ist_twice_daily_and_non_overlapping(self):
        created={}
        class FakeScheduler:
            def __init__(self,timezone): created['timezone']=timezone
            def add_job(self,*args,**kwargs): created['job']=kwargs
            def start(self): created['started']=True
        app=SimpleNamespace(state=SimpleNamespace())
        with patch.dict(os.environ,{'ENABLE_SCHEDULER':'true'}),patch('apscheduler.schedulers.asyncio.AsyncIOScheduler',FakeScheduler):
            schedule(app)
        self.assertEqual(created['timezone'].key,'Asia/Kolkata')
        self.assertEqual(created['job']['hour'],'8,20'); self.assertEqual(created['job']['minute'],0)
        self.assertEqual(created['job']['max_instances'],1); self.assertTrue(created['started'])

class SourceLifecycleTests(unittest.IsolatedAsyncioTestCase):
    async def test_failed_fetch_preserves_jobs_then_success_closes_missing(self):
        with tempfile.TemporaryDirectory() as temp:
            engine=create_engine('sqlite:///'+str(Path(temp)/'source.db'),connect_args={'check_same_thread':False})
            Base.metadata.create_all(engine); local=sessionmaker(engine,expire_on_commit=False)
            with local() as d:
                d.add(Job(title='Still open',company='demo',location='Remote',url='https://demo.test/old',source='greenhouse',source_id='old')); d.commit()
            with patch.object(services,'Session',local),patch.object(services,'PUBLIC_FEEDS',[]),patch.dict(os.environ,{'COMPANY_BOARDS':'[{"source":"greenhouse","board":"demo"}]'}):
                with patch.object(services,'fetch_board',new=AsyncMock(side_effect=RuntimeError('temporary outage'))):
                    await refresh_sources()
                with local() as d:
                    old=d.scalar(select(Job).where(Job.source_id=='old')); self.assertFalse(old.closed)
                    last=d.scalar(select(SourceRun).order_by(SourceRun.id.desc())); self.assertFalse(last.succeeded)
                with patch.object(services,'fetch_board',new=AsyncMock(return_value=[])):
                    await refresh_sources()
                with local() as d:
                    old=d.scalar(select(Job).where(Job.source_id=='old')); self.assertTrue(old.closed)
                    last=d.scalar(select(SourceRun).order_by(SourceRun.id.desc())); self.assertTrue(last.succeeded); self.assertTrue(last.complete)
            engine.dispose()

if __name__=='__main__': unittest.main()

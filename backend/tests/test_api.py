import io, os, tempfile, unittest
from unittest.mock import patch
from docx import Document
from pathlib import Path
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
import pymupdf
import backend.db as db
import backend.main as main

class WorkflowTests(unittest.TestCase):
    def setUp(self):
        isolation=patch.dict(os.environ,{'GROQ_API_KEY':'','ENABLE_SCHEDULER':'false'})
        isolation.start()
        self.addCleanup(isolation.stop)
        self.tmp=tempfile.TemporaryDirectory(); self.old_engine=db.engine; self.old_session=main.Session; self.old_data=main.DATA
        db.engine=create_engine('sqlite:///'+str(Path(self.tmp.name)/'test.db'),connect_args={'check_same_thread':False})
        main.Session=sessionmaker(db.engine,expire_on_commit=False); main.DATA=Path(self.tmp.name)/'uploads'; main.DATA.mkdir()
        self.client=TestClient(main.app); self.client.__enter__()
    def tearDown(self):
        self.client.__exit__(None,None,None); db.engine.dispose(); db.engine=self.old_engine; main.Session=self.old_session; main.DATA=self.old_data; self.tmp.cleanup()
    def test_upload_import_tailor_download_and_submission_gate(self):
        pdf=pymupdf.open(); page=pdf.new_page(); page.insert_text((60,80),'Karthik Kallapiran\nAI Engineer\nPython FastAPI RAG FAISS\nTCS 2025 - Present')
        uploaded=self.client.post('/api/resume/upload',files={'file':('master.pdf',pdf.tobytes(),'application/pdf')})
        self.assertEqual(uploaded.status_code,200); self.assertIn('Karthik Kallapiran',uploaded.json()['text'])
        job=self.client.post('/api/jobs/import',json={'url':'https://example.test/roles/ai','title':'AI Engineer','company':'Example','location':'India','description':'Python FastAPI RAG FAISS'})
        self.assertEqual(job.status_code,200); job_id=job.json()['id']
        blocked=self.client.post('/api/jobs/import',json={'url':'https://example.test/roles/low','title':'AI Engineer','company':'Example','salary_max':15,'currency':'INR'})
        self.assertEqual(blocked.status_code,400)
        international=self.client.post('/api/jobs/import',json={'url':'https://example.test/roles/global','title':'AI Engineer','company':'Example Global','salary_max':15,'currency':'USD'})
        self.assertEqual(international.status_code,200)
        tailored=self.client.post(f'/api/jobs/{job_id}/tailor')
        self.assertEqual(tailored.status_code,200); self.assertTrue(Path(tailored.json()['resume_path']).is_file()); self.assertTrue(Path(tailored.json()['docx_path']).is_file())
        self.assertEqual(self.client.get(f'/api/jobs/{job_id}/documents/pdf').status_code,200)
        self.assertEqual(self.client.get(f'/api/jobs/{job_id}/documents/docx').status_code,200)
        apps=self.client.get('/api/applications').json(); app_id=apps[0]['id']
        denied=self.client.patch(f'/api/applications/{app_id}',json={'status':'submitted'})
        self.assertEqual(denied.status_code,403)
        confirmed=self.client.patch(f'/api/applications/{app_id}',json={'status':'submitted','confirmed':True})
        self.assertEqual(confirmed.status_code,200); self.assertEqual(self.client.get('/api/analytics').status_code,200)

    def test_company_results_filter_before_count_and_pagination(self):
        company=next(c for c in self.client.get('/api/companies').json() if c['name']=='Accenture')
        for i,(title,source) in enumerate([('SAP Logistics Consultant','manual'),('AI Engineer','linkedin-email'),
                                          ('NLP Engineer','manual'),('LLM Engineer','naukri-feed')]):
            self.client.post('/api/jobs/import',json=dict(url=f'https://example.test/jobs/{i}',title=title,company='Accenture',
                             location='India',source=source)).raise_for_status()
        path=f"/api/companies/{company['id']}/jobs"
        first=self.client.get(path,params=dict(limit=1,paged=True)).json()
        second=self.client.get(path,params=dict(limit=1,offset=1,paged=True)).json()
        self.assertEqual(first['total'],3)
        self.assertNotEqual(first['jobs'][0]['id'],second['jobs'][0]['id'])
        params=dict(scope='all',company_id=company['id'],paged=True)
        for portal,title in [('linkedin','AI Engineer'),('naukri','LLM Engineer')]:
            rows=self.client.get('/api/jobs',params={**params,'source':portal}).json()
            self.assertEqual([r['title'] for r in rows['jobs']],[title])
        self.assertEqual(self.client.get(path,params=dict(family='NLP',paged=True)).json()['total'],1)
        self.assertEqual(next(c for c in self.client.get('/api/companies').json() if c['id']==company['id'])['ai_jobs'],3)

    def test_docx_change_preserves_versions_and_fields(self):
        doc=Document()
        for line in ['Alex Morgan','alex@example.test','Technical Skills','Backend: Python','Search: RAG','Experience','Built a Python service for indexing engineering documents.']:
            doc.add_paragraph(line)
        out=io.BytesIO()
        doc.save(out)
        self.client.post('/api/resume/upload',files={'file':('master.docx',out.getvalue())}).raise_for_status()
        payload={'url':'https://example.test/jobs/77','title':'AI Engineer','company':'Example','location':'India','description':'Python and RAG'}
        job=self.client.post('/api/jobs/import',json=payload).json()
        endpoint=f"/api/jobs/{job['id']}/tailor"
        a=self.client.post(endpoint).json()
        self.assertEqual(a['fields']['Email'],'alex@example.test')
        self.assertEqual(self.client.post(endpoint).json()['docx_url'],a['docx_url'])
        payload['description']='RAG retrieval service'
        self.client.post('/api/jobs/import',json=payload).raise_for_status()
        b=self.client.post(endpoint).json()
        self.assertNotEqual(a['docx_url'],b['docx_url'])
        old=self.client.get(a['docx_url'])
        self.assertEqual(old.status_code,200)
        self.assertEqual(len(self.client.get('/api/applications').json()),1)
        original=self.client.post(endpoint+'?layout=original').json()
        self.assertIn('single-column',original['report']['tailoring_note'])
        self.assertEqual(self.client.get(original['pdf_url']).status_code,200)
        self.assertIn(original['format'],('ats','original'))
        if original['format']=='original':
            self.assertIn('master-layout',self.client.get(original['pdf_url']).headers.get('content-disposition',''))

if __name__=='__main__': unittest.main()

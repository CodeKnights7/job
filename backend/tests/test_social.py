import asyncio
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch, Mock

from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

from backend import social
from backend.models import Base, Job, Posting, Resume, HiringPost

# Excerpts supplied by the user. No post permalinks or exact posting dates accompanied them.
EXAMPLES=[
('Rajesh Kumar',"We're hiring for our AI Engineering team at ConnectWise !\nWe have multiple openings across different levels (5+ years of experience)\nSenior Principal Software Engineer (Verified job)Senior Principal Software Engineer\nConnectWise\nBengaluru (Remote)"),
('Vivek Pandey','Scoutit is hiring AI & ML Engineers in Bengaluru, offering exposure to end-to-end model development, deployment, data engineering and production-level AI solutions.\nAI & ML EngineerAI & ML Engineer\nScoutit\nBengaluru (Hybrid)'),
('Arthi R.','EazyML (Gartner-recognized for Responsible AI) is hiring a Senior Agentic AI Engineer, fully remote across India.\nThey want 6+ years in ML with at least 2 years hands-on GenAI, strong Python, and real experience with LLMs and vector databases.\nhttps://lnkd.in/gP9vU7ce\nSenior Agentic AI Engineer – GenAI, LLM, RAG (Verified job)Senior Agentic AI Engineer – GenAI, LLM, RAG\nEazyML\nIndia (Remote)'),
('Sowjanya Kasturi','Agivant Technologies is hiring for AI Product Engineer in Pune.\nWe’re looking for M.Tech graduates in CS, AI or ML from IITs and established NITs (2025, 2026 and 2027 batches)'),
('Candida DSouza','We’re Hiring | Lead Data Engineer - Microsoft Fabric & AI\nApply Here or share your updated CV to candida.dsouza@nuaav.com\nMicrosoft Fabric Data Engineer (Verified job)Microsoft Fabric Data Engineer\nNuaav\nNoida (On-site)'),
('Yakshit ..','Apple hiring for AI/ML Engineer\nHyderabad | India\nTag someone who should apply!\nAI/ML Engineer (Verified job)AI/ML Engineer\nApple\nHyderabad'),
('Priyanka Gupta','We’re hiring: Principal Data Platform Engineer\nWe’re looking for a technical leader with 12+ years in software/data engineering\nPrincipal Data Platform Engineer (Verified job)Principal Data Platform Engineer\nOkta\nBengaluru (Hybrid)'),
('Arthi R.','Atlassian is hiring a Senior Forward Deployed Engineer, AI in Bengaluru (remote).\nWhat it asks for: 5+ years of backend experience, 3+ years delivering AI/ML in production\nApply here: https://lnkd.in/gBJsQ4-x'),
('Joy Kumar','We’re Hiring | AI/ML Engineers | Generative AI | USA Remote\nAt Cogniify, we are hiring Mid-Level and Senior AI/ML Engineers\nLocation: United States (Remote in USA)\nMid-Level: 3 to 6 years\nSenior-Level: 6 to 8 years\nAI/ML Engineer - USAAI/ML Engineer - USA\nCogniify\nUnited States (Remote)\n$140K/yr - $150K/yr'),
('syamanthkumar Ganthala','WE ARE HIRING | AI / ML ENGINEERS – AGENTIC AI WORKFLOWS FOR MNC CLIENT\nExperience: 7–10+ Years\nLocation: Bangalore\nInterested candidates can share their updated resumes via DM or syamanthkumar.g@sierait.com'),
('Pawan Mishra','We’re Hiring: Agentic AI Engineer (IC)\nExperience: 2+ years in AI/ML or systems engineering\nLocation: [Bangalore]\nInterested or know someone who fits? DM me directly'),
('Deepak reddy','Hotlist – Immediate Available Consultants for C2C Opportunities\nDo Not Share Resumes\nAI / ML Engineer'),
('Arthi R.','Accenture in India just posted an AI / ML Engineer opening in Chennai.\nIt asks for 7.5+ years of experience, and the role is on-site, full-time.\nhttps://lnkd.in/gWzEcPzr'),
('Pushpdeep singh',"Hiring | AI Engineer (Full-Time)\nI'm hiring for my team and looking for an AI Engineer with 2+ years of experience to build advanced AI solutions.\nInterested candidates can DM me with their resume.")
]

class SocialTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.engine=create_engine('sqlite:///'+str(Path(self.tmp.name)/'test.db'))
        Base.metadata.create_all(self.engine)
        self.session=sessionmaker(self.engine)
        self.addCleanup(self.tmp.cleanup)
        self.addCleanup(self.engine.dispose)
        self.enterContext(patch.object(social,'Session',self.session))
        self.enterContext(patch.dict(os.environ,{'GROQ_API_KEY':''}))
        with self.session() as d:
            d.add(Resume(filename='test',path='',extracted_text='Alex\nExperience\nEngineer Jan 2025 - Present\nPython NLP machine learning',is_master=True))
            d.commit()

    def test_real_examples_are_leads(self):
        for author,body in EXAMPLES:
            social.save(body,'','Supplied excerpt',author)
        rows=social.listing()
        self.assertEqual(len(rows),14)
        self.assertEqual({r['company'] for r in rows if r['suitable'] and r['company']},{'Apple','Scoutit'})
        self.assertFalse(any(r['job_id'] or r['posted'] or r['url'] for r in rows))
        with self.session() as d: self.assertEqual(d.scalars(select(Job)).all(),[])
        row=next(r for r in rows if r['company']=='Scoutit')
        draft=social.draft_job(row['key'])
        self.assertEqual(social.draft_job(row['key'])['id'],draft['id'])
        with self.session() as d: self.assertFalse(d.get(Job,draft['id']).search_family)

    def test_permalink_dedup_and_verification(self):
        url='https://www.linkedin.com/posts/example-activity-123'
        official='https://employer.example/jobs/321'
        text='Apple hiring for AI/ML Engineer\nHyderabad\nApply here: '+official
        social.ingest(social.Import(url=url))
        social.ingest(social.Import(url=url+'?utm_source=test',content=text))
        with self.session() as d:
            job=Job(title='AI/ML Engineer',company='Apple',location='Hyderabad',url=official,description=text,source='careers')
            d.add(job); d.flush()
            d.add(Posting(source='careers',board='1',key='321',url=official,job_id=job.id,active=True))
            d.commit()
        self.assertEqual(len(social.listing()),1)
        self.assertTrue(social.listing()[0]['job_id'])

    def test_supplied_post_to_application_pack_and_tracker(self):
        import backend.main as main
        from fastapi.testclient import TestClient
        from backend.models import Application
        client=TestClient(main.app)
        self.addCleanup(client.close)
        with patch.object(main,'Session',self.session),patch.object(main,'DATA',Path(self.tmp.name)):
            author,text=EXAMPLES[1]
            client.post('/api/social/import',json={'content':text,'author':author}).raise_for_status()
            leads=client.get('/api/jobs?scope=personalized&paged=true').json()['jobs']
            job=client.post('/api/social/'+leads[0]['social_key']+'/prepare').json()
            pack=client.post('/api/jobs/'+str(job['id'])+'/tailor')
            pack.raise_for_status()
            self.assertIn('Scoutit',pack.json()['cover_letter'])
            if pack.json()['apply_url']: self.assertTrue(pack.json()['apply_url'].startswith('http'))
            for fmt in ('pdf','docx'):
                self.assertEqual(client.get(pack.json()[fmt+'_url']).status_code,200)
            self.assertEqual(client.get('/api/jobs?scope=all').json(),[])
            self.assertEqual(len(client.get('/api/applications').json()),1)

    def test_feed_and_search_transport(self):
        import httpx
        calls=[]
        def handler(request):
            calls.append(str(request.url))
            if request.url.path=='/robots.txt': return httpx.Response(200,text='User-agent: *\\nAllow: /')
            if request.url.host=='hacker-news.firebaseio.com':
                if '/user/' in request.url.path: return httpx.Response(200,json={'submitted':[1]})
                return httpx.Response(200,json={'id':1,'by':'whoishiring','type':'story','title':'Ask HN: Who is hiring? (December 2026)','kids':[]})
            if request.url.host=='publisher.example':
                return httpx.Response(200,text='<rss><channel><item><title>Hiring AI Engineer in India</title><link>https://publisher.example/post</link><pubDate>Tue, 15 Dec 2026 12:00:00 GMT</pubDate></item></channel></rss>')
            return httpx.Response(200,json={'web':{'results':[{'title':'Hiring NLP Engineer in India','url':'https://www.linkedin.com/posts/example-activity-123','description':'Apply here'}]}})
        client=httpx.AsyncClient(transport=httpx.MockTransport(handler))
        from unittest.mock import AsyncMock
        cfg={'HIRING_RSS_URLS':'https://publisher.example/feed','BRAVE_SEARCH_API_KEY':'fixture','HIRING_ROLES':'AI Engineer'}
        with patch.dict(os.environ,cfg),patch.object(httpx,'AsyncClient',return_value=client),patch('backend.public_http.public_host',new_callable=AsyncMock):
            runs=asyncio.run(social.sync())
        self.assertTrue(all(r['success'] for r in runs),runs)
        self.assertEqual(len(social.listing()),2)
        self.assertFalse(any('www.linkedin.com' in u.split('?')[0] for u in calls))
        self.assertTrue(any(r['posted'] for r in social.listing()))
        self.assertFalse(any('linkedin.com' in url for url in calls if '/res/v1/web/search' in url))

    def test_groq_unavailable_and_no_poisoned_fields(self):
        import httpx
        with patch.dict(os.environ,{'GROQ_API_KEY':'fixture'}),patch.object(httpx,'post',side_effect=httpx.ConnectError('unavailable')):
            self.assertEqual(social.analyze(EXAMPLES[1][1])['parser'],'Local')
        response=Mock()
        response.json.return_value={'choices':[{'message':{'content':'{"company":"Invented","application_url":"https://invented.invalid","hiring":true}'}}]}
        with patch.dict(os.environ,{'GROQ_API_KEY':'fixture'}),patch.object(httpx,'post',return_value=response):
            fields=social.analyze(EXAMPLES[1][1])
            self.assertEqual(fields['company'],'Scoutit')
            self.assertFalse(fields['application_url'])

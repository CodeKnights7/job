import json
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock

import httpx

from backend.accenture import SITEMAP, read_india_jobs
from backend.application_pack import materials
from backend.portal_feeds import read_portal_feed
from backend.roles import role_family
from backend.workday import read_workday


class TargetRoleTests(unittest.TestCase):
    def test_titles_and_ai_duties(self):
        for title in ('SAP Logistics Consultant', 'AI Native Engineering Consultant', 'AI Sales Engineer',
                      'Infrastructure Technology Support Practitioner', 'Data Engineering Lead', 'SAP Business Consultant'):
            self.assertFalse(role_family(title, 'Develop machine learning models.'),title)
        self.assertFalse(role_family('Software Engineer','Collaborate with colleagues at our AI company.'))
        self.assertEqual(role_family('Software Engineer','Deploy AI agents for our inference product.'),'AI engineering')
        self.assertEqual(role_family('RAG Engineer'),'Retrieval and RAG')
        self.assertEqual(role_family('Research Engineer','Build neural networks for new language tasks.'),'Applied science and research')

    def test_two_jds_reorder_only_the_current_employer_bullets(self):
        base='Alex\nExperience\nEmployer One, 2023–2024\n• Built a Python service for payroll reconciliation.\n• Deployed a RAG pipeline for internal document search.\nEmployer Two, 2024–2025\n• Improved reporting for external clients.'
        j=SimpleNamespace(title='AI Engineer',company='Example')
        first=materials(base,j,['Python'])['resume_text']
        second=materials(base,j,['RAG'])['resume_text']
        self.assertLess(first.index('• Built'),first.index('• Deployed'))
        self.assertLess(second.index('• Deployed'),second.index('• Built'))
        for resume in (first,second):
            self.assertLess(resume.index('Employer One'),resume.index('• Built'))
            self.assertLess(resume.index('• Deployed'),resume.index('Employer Two'))
            self.assertLess(resume.index('Employer Two'),resume.index('• Improved'))


class SourceTests(unittest.IsolatedAsyncioTestCase):
    async def test_portal_feed_paginates_rss_and_atom_with_direct_postings(self):
        p='https://publisher.example/jobs'
        first='<rss><channel><link rel="next" href="?page=2"/><item><title>LLM Engineer at Example</title><link>https://www.linkedin.com/jobs/view/12</link><description>Python systems</description></item></channel></rss>'
        other='<feed xmlns="http://www.w3.org/2005/Atom"><entry><title>NLP Engineer</title><link href="https://www.linkedin.com/jobs/view/13"/><summary>Build search</summary></entry><entry><title>Offsite</title><link href="https://example.com/jobs/view/14"/></entry></feed>'
        reader=SimpleNamespace(request=AsyncMock(side_effect=[httpx.Response(200,text=data,request=httpx.Request('GET',p)) for data in (first,other)]))
        rows=await read_portal_feed(reader,'linkedin',p)
        self.assertEqual([r['title'] for r in rows],['LLM Engineer','NLP Engineer'])
        self.assertEqual(rows[0]['company'],'Example')
        self.assertEqual(rows[1]['source'],'linkedin-feed')
        self.assertEqual(reader.request.await_args_list[-1].args,(p+'?page=2',))

    async def test_workday_follows_advertised_sitemap_and_filters_before_fetching_details(self):
        host='example.wd3.myworkdayjobs.com'
        site='https://'+host
        jobs=[site+'/careers/job/India/'+slug for slug in ('LLM-Engineer_A','SAP-Consultant_B','NLP-Engineer_C')]
        index='<sitemapindex><sitemap><loc>'+site+'/jobs.xml</loc></sitemap></sitemapindex>'
        pages={site+'/robots.txt':'Sitemap: '+site+'/index.xml',site+'/index.xml':index,
               site+'/jobs.xml':'<urlset>'+''.join('<url><loc>'+url+'</loc></url>' for url in jobs)+'</urlset>'}
        for url in (jobs[0],jobs[2]):
            body={'@type':'JobPosting','title':'LLM Engineer' if url==jobs[0] else 'NLP Engineer','description':'Develop language models'}
            pages[url]='<script type="application/ld+json">'+json.dumps(body)+'</script>'
        async def request(url):
            return httpx.Response(200,request=httpx.Request('GET',url),text=pages[url])
        reader=SimpleNamespace(request=request)
        first=await read_workday(reader,host,batch=1)
        second=await read_workday(reader,host,first.cursor,batch=1)
        self.assertEqual(first.active_ids,set(jobs))
        self.assertEqual([first[0]['url'],second[0]['url']],[jobs[0],jobs[2]])

    async def test_sitemap_cursor_retry_and_confirmed_closures(self):
        base='https://www.accenture.com/in-en/careers/jobdetails?id='
        body='<urlset>'+''.join('<url><loc>'+base+k+'</loc></url>' for k in 'abcd')+'</urlset>'
        posting='<script type="application/ld+json">'+json.dumps({'@type':'JobPosting','title':'AI Engineer','description':'Develop models'})+'</script>'
        async def request(url):
            req=httpx.Request('GET',url)
            if url in (base+'b',base+'c'):
                status=404 if url.endswith('b') else 503
                httpx.Response(status,request=req).raise_for_status()
            return httpx.Response(200,text=body if url==SITEMAP else posting,request=req)
        reader=SimpleNamespace(request=request)
        result=await read_india_jobs(reader,'a',[],batch=3)
        self.assertEqual((result.active_ids,result.cursor,result.retry_ids),({'a','c','d'},'d',{'c'}))
        self.assertEqual(result[0]['source_id'],'d')
        resumed=await read_india_jobs(reader,result.cursor,[],batch=1,retry_ids=result.retry_ids)
        self.assertEqual((resumed[0]['source_id'],resumed.cursor),('a','a'))

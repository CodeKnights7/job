import React,{useEffect,useState} from 'react';

const PAGE_SIZE=25;
const sources=['social','wonderin','dice','linkedin','naukri','indeed','accenture','greenhouse','lever','ashby','smartrecruiters','workday','workable','recruitee','personio','teamtailor','careers','himalayas','hnjobs','remoteok','remotive','jobicy','arbeitnow','manual','foundit','instahyre','hirist','cutshort','wellfound','glassdoor'];
const countries=['India','Remote','United States','United Kingdom','France','Germany','Canada','Australia','Singapore'];

export default function CareerResults({request,companyId,initialScope='matches',onReview,pending,revision=0}) {
  const [filters,setFilters]=useState({scope:initialScope==='matches'?'personalized':initialScope,family:'',q:'',source:'',country:''});
  const [page,setPage]=useState(1);
  const [results,setResults]=useState(null);
  const [families,setFamilies]=useState([]);
  const [error,setError]=useState('');
  const update=(key,value)=>{setPage(1);setFilters(previous=>({...previous,[key]:value}));};
  const params=new URLSearchParams({...filters,limit:PAGE_SIZE,offset:(page-1)*PAGE_SIZE,brief:true,paged:true});
  if(companyId) params.set('company_id',companyId);
  const path='/api/jobs?'+params;
  useEffect(()=>{
    let active=true;
    let loading=false;
    async function load(){
      if(loading)return;
      loading=true;
      try {
        const response=await request(path);
        if(active){
          const last=Math.max(1,Math.ceil(response.total/PAGE_SIZE));
          if(page>last)setPage(last);
          else {setResults(response);setFamilies(response.families);setError('');}
        }
      } catch(e){if(active)setError(e.message);} finally{loading=false;}
    }
    setResults(null);setError('');
    const delay=setTimeout(load,150);
    const timer=setInterval(()=>{if(document.visibilityState==='visible')load();},30000);
    return ()=>{active=false;clearTimeout(delay);clearInterval(timer);};
  },[request,path,page,revision]);
  async function review(job){
    try {await onReview(job.social_key?await request('/api/social/'+job.social_key+'/prepare',{method:'POST'}):job);}
    catch(e){setError(e.message);}
  }
  const pages=Math.max(1,Math.ceil((results?.total||0)/PAGE_SIZE));
  return <section><div className="toolbar">
    {(initialScope==='matches' || companyId) && <select aria-label="Job view" value={filters.scope} onChange={e=>update('scope',e.target.value)}>
      {!companyId&&<option value="personalized">Personalized across all channels</option>}<option value="matches">My résumé matches</option><option value="all">All target AI roles</option>
      {!companyId && <><option value="careers">Company career pages</option><option value="imports">Saved imports</option></>}
    </select>}
    <select aria-label="AI career" value={filters.family} onChange={e=>update('family',e.target.value)}>
      <option value="">All AI careers</option>{families.map(x=><option key={x}>{x}</option>)}
    </select>
    <select aria-label="Source" value={filters.source} onChange={e=>update('source',e.target.value)}>
      <option value="">All sources</option>{sources.map(x=><option key={x} value={x}>{x}</option>)}
    </select>
    <select aria-label="Country" value={filters.country} onChange={e=>update('country',e.target.value)}>
      <option value="">All countries</option>{countries.map(x=><option key={x}>{x}</option>)}
    </select>
    <input aria-label="Search AI jobs" placeholder="Search title, company or skill" value={filters.q} onChange={e=>update('q',e.target.value)}/>
  </div>
  {error && <p role="alert">{error}</p>}
  {!results && !error && <p role="status">Loading AI jobs…</p>}
  {results && <><p role="status">{results.total} AI {results.total===1?'opportunity':'opportunities'}{results.total>0 && ' · Page '+page+' of '+pages}</p>
    {results.jobs.map(job=><div className="job" key={job.id}><div className="job-main">
      <button className="text" disabled={!!pending} onClick={()=>review(job)}>{job.title}</button>
      <small>{job.company} · {job.location} · {job.family} · {job.source}</small>
      <div className="tags"><span>Match {job.score}/100</span>{job.published&&<span>Published {job.published.slice(0,10)}</span>}{job.verified_at&&<span>Employer checked {job.verified_at.slice(0,10)}</span>}{(!job.verified_at) && <span>Confirm availability on the source posting</span>}<span>{job.salary_max ? job.currency+' '+job.salary_max+(job.currency==='INR'?' LPA':' per year') : job.eligibility.salary}</span><span>{job.eligibility.location}</span>
      {job.url&&<a href={job.url} target="_blank" rel="noreferrer">Source posting ↗</a>}</div>
    </div><button className="btn green" disabled={!!pending} onClick={()=>review(job)}>{pending===job.id?'Preparing…':'Review application pack'}</button></div>)}
    {!results.total && <p className="muted">No open AI roles match these filters. The next successful refresh will update this list.</p>}
    {pages>1 && <nav className="toolbar" aria-label="Job result pages">
      <button className="btn" disabled={page<=1} onClick={()=>setPage(page-1)}>Previous</button>
      <label>Page <input type="number" aria-label="Go to page" min="1" max={pages} value={page} onChange={e=>{
        const n=Number(e.target.value);if(Number.isInteger(n)&&n>=1&&n<=pages)setPage(n);
      }}/></label><span>of {pages}</span>
      <button className="btn" disabled={page>=pages} onClick={()=>setPage(page+1)}>Next</button>
    </nav>}
  </>}</section>;
}

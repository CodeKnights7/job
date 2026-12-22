import React, {useEffect, useState} from 'react';

import CareerResults from './CareerResults.jsx';

function useLiveData(request, path, initial, revision = 0) {
  const [data, setData] = useState(initial);
  const [error, setError] = useState('');
  useEffect(() => {
    let active = true;
    let pending = false;
    async function load() {
      if (pending) return;
      pending = true;
      try {
        const response = await request(path);
        if (active) { setData(response); setError(''); }
      } catch (e) { if (active) setError(e.message); }
      finally { pending = false; }
    }
    load();
    const timer = setInterval(load, 30000);
    return () => { active = false; clearInterval(timer); };
  }, [path, request, revision]);
  return [data, error];
}

export function Companies({request,onReview,pending}) {
  const [revision, setRevision] = useState(0);
  const [rows, error] = useLiveData(request, '/api/companies', [], revision);
  const [selected, setSelected] = useState(null);
  const [filter, setFilter] = useState('');
  const [onlyHiring,setOnlyHiring]=useState(false);
  const [companyPage,setCompanyPage]=useState(1);
  const [message, setMessage] = useState('');
  const company = rows.find(row => row.id === selected);
  const filtered=rows.filter(c => c.name.toLowerCase().includes(filter.toLowerCase()) && (!onlyHiring || c.ai_jobs>0));
  const companyPages=Math.max(1,Math.ceil(filtered.length/20));
  const visibleCompanies=filtered.slice((companyPage-1)*20,companyPage*20);
  async function add(event) {
    event.preventDefault();
    const form = event.currentTarget;
    try {
      await request('/api/companies', {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify(Object.fromEntries(new FormData(form)))});
      form.reset(); setRevision(n => n + 1); setMessage('Company queued for the next refresh.');
    } catch (e) { setMessage(e.message); }
  }
  return <section className="card">
    <h2>Company career pages</h2>
    <form className="toolbar" onSubmit={add}>
      <input name="name" aria-label="Company name" placeholder="Company name" required/>
      <input name="url" type="url" aria-label="Official website" placeholder="Official website URL" required/>
      <button className="btn">Monitor company</button>
    </form>
    <p role="status">{error || message}</p>
    <input placeholder="Filter companies" value={filter} onChange={e => {setFilter(e.target.value);setCompanyPage(1);setSelected(null);}}/>
    <label><input type="checkbox" checked={onlyHiring} onChange={e=>{setOnlyHiring(e.target.checked);setSelected(null);}}/> Companies with open AI roles</label>
    <label>Company <select aria-label="Company careers" value={selected||''} onChange={e=>setSelected(Number(e.target.value)||null)}><option value="">All company career pages</option>{filtered.map(c=><option key={c.id} value={c.id}>{c.name}</option>)}</select></label>
    {!company && <CareerResults request={request} initialScope="careers" onReview={onReview} pending={pending}/>}
    {company && <section className="card"><h3>{company.name}</h3>
      <p>{company.status}</p><p>{company.platform || 'ATS unidentified'} {company.board}</p>
      <p>{company.checked ? 'Checked '+new Date(company.checked).toLocaleString() : 'Awaiting first check'}</p>
      <a href={company.career_url || company.seed_url} target="_blank" rel="noreferrer">Visit company website ↗</a>
      <CareerResults key={company.id} companyId={company.id} initialScope="all" request={request} onReview={onReview} pending={pending}/>
      <button className="btn" onClick={() => setSelected(null)}>Close details</button>
    </section>}
    <p className="muted">Showing {filtered.length ? (companyPage-1)*20+1 : 0}–{Math.min(companyPage*20,filtered.length)} of {filtered.length} companies</p>
    {visibleCompanies.map(c =>
      <div className="source" key={c.id}><div><b>{c.name}</b><small>{c.ai_jobs} AI roles · {c.platform || 'Career page'} · {c.status}</small></div>
        <button className="btn" onClick={() => setSelected(c.id)}>Details</button></div>)}
    {companyPages>1 && <nav className="toolbar" aria-label="Company pages"><button className="btn" disabled={companyPage<=1} onClick={()=>setCompanyPage(companyPage-1)}>Previous</button><span>Page {companyPage} of {companyPages}</span><button className="btn" disabled={companyPage>=companyPages} onClick={()=>setCompanyPage(companyPage+1)}>Next</button></nav>}
  </section>;
}

export function SourceSettings({request,refresh}) {
  const [settings,error] = useLiveData(request,'/api/settings',{});
  const [runs,historyError] = useLiveData(request,'/api/sources/history',[]);
  const [result,setResult] = useState('');
  const [syncing,setSyncing]=useState(false);
  async function syncAlerts(){
    setSyncing(true);
    try {const {runs}=await request('/api/alerts/sync',{method:'POST'});
      setResult(runs.map(r=>r.board+' · '+(r.success?r.count+' new AI jobs':r.error)).join(' | '));refresh();
    } catch(e){setResult(e.message);} finally{setSyncing(false);}
  }
  async function importEmail(event) {
    const file = event.target.files[0];
    if (!file) return;
    const body = new FormData(); body.append('file',file);
    try {
      const response = await request('/api/alerts/import',{method:'POST',body});
      setResult(response.found+' direct job links, '+response.added+' newly imported.');
      refresh();
    } catch (e) { setResult(e.message); }
    event.target.value = '';
  }
  return <>
    <section className="card"><h2>Refresh and AI settings</h2>
      <p>{settings.phase} · {settings.scheduler ? 'Scheduled at 08:00 and 20:00 IST' : 'Scheduler disabled'}</p>
      {settings.next_refresh && <p>Next refresh {new Date(settings.next_refresh).toLocaleString('en-IN',{timeZone:'Asia/Kolkata'})} IST</p>}
      <p>Groq {settings.groq_configured ? 'configured · '+settings.model : 'off · local matching active'}</p>
      <small>Set GROQ_API_KEY and GROQ_MODEL in the backend .env file and restart the API to change them.</small>
      <p>{error}</p>
    </section>
    <section className="card"><h2>Import a job-alert email</h2>
      <p>Choose an exported .eml file or save it in data/alerts for the next refresh. Imported links appear in Discover jobs under Saved imports.</p>
      <p>Automatic mailbox import {settings.mailbox_configured?'configured':'off'} · IMAP folder and credentials are configured in the backend .env.</p>
      <p><a href="https://www.linkedin.com/jobs/search/?keywords=AI%20Engineer&location=India" target="_blank" rel="noreferrer">Set up a LinkedIn alert ↗</a> · <a href="https://www.naukri.com/free-job-alerts" target="_blank" rel="noreferrer">Set up a Naukri alert ↗</a></p>
      <p>Publisher feeds configured · {settings.portal_feeds?.join(', ') || 'None'}</p><button className="btn" disabled={syncing} onClick={syncAlerts}>{syncing?'Syncing…':'Sync portal jobs now'}</button>
      <input type="file" accept=".eml,message/rfc822" onChange={importEmail}/><p role="status">{result}</p>
    </section>
    <section className="card"><h2>Recent fetches</h2><p>{historyError}</p>
      {runs.slice(0,100).map(r=><div className="source" key={r.id}><div><b>{r.source} · {r.board}</b>
        <small>{new Date(r.attempted).toLocaleString()} · {r.count} listings</small>
        {r.error && <small>{r.error}</small>}</div><span className="badge">{r.success ? r.complete ? 'Complete' : 'Partial / processed' : 'Failed'}</span></div>)}
    </section>
  </>;
}

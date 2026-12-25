import asyncio, hashlib, os, re, json, shutil, threading, uuid
from datetime import timezone
from docx import Document
from . import application_pack as packs
from .alerts import import_alert, read_alert_folder, read_mailbox
from .discovery import seed_registry
from .boards import SUPPORTED
from .models import ApplyLink, Company, Posting
from .services import canonical_url, eligibility, index_resume, index_job, CAREER_SOURCES, PUBLIC_FEEDS, INDIA_NAMES
from .roles import FAMILIES, role_family
import subprocess, tempfile
from pathlib import Path
from contextlib import asynccontextmanager
from fastapi import FastAPI, UploadFile, File, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from sqlalchemy import select, func, or_, text as sql_text
from .db import Session, init_db, engine
from .models import Job, SourceRun, Resume, Application, Timeline, Contact, Tailored, now
from .services import refresh_sources, match, source_overview, schedule
from .security import EntraAuthenticationMiddleware, validate_production_settings
from .storage import store

DATA=Path(os.getenv('UPLOAD_DIR','./data/uploads')); DATA.mkdir(parents=True,exist_ok=True)
@asynccontextmanager
async def lifespan(app):
    validate_production_settings()
    init_db()
    with Session() as db:
        seed_registry(db)
        index_resume(db)
    schedule(app, run_cycle)
    yield
    if getattr(app.state,'scheduler',None): app.state.scheduler.shutdown(wait=False)
app=FastAPI(title='Career Compass API',version='1.0.0',lifespan=lifespan)
from .social import router as social_router, sync as sync_social
app.include_router(social_router)
app.add_middleware(EntraAuthenticationMiddleware)
cors_origins=[origin.strip().rstrip('/') for origin in os.getenv('CORS_ORIGINS','http://127.0.0.1:5173,http://localhost:5173,http://127.0.0.1:8000').split(',') if origin.strip()]
app.add_middleware(CORSMiddleware,allow_origins=cors_origins,allow_credentials=False,
                   allow_methods=['GET','POST','PATCH','OPTIONS'],allow_headers=['Authorization','Content-Type'])

class ImportJob(BaseModel):
    url:str=''; title:str='Imported job'; company:str='Unknown'; location:str='Unspecified'; description:str=''; source:str='manual'; salary_min:float|None=None; salary_max:float|None=None; currency:str='INR'
class StatusUpdate(BaseModel): status:str; confirmed:bool=False
class ContactIn(BaseModel): job_id:int|None=None; name:str=''; company:str=''; profile_url:str=''; source:str=''; target_role:str=''; draft:str=''

COUNTRY_ALIASES={
    'united states':['united states','usa','new york','nyc','san francisco','california','seattle','boston','austin','chicago','remote - us'],
    'united kingdom':['united kingdom','uk','london','england','scotland'],
    'india':['india','bengaluru','bangalore','chennai','hyderabad','pune','mumbai','gurugram','noida'],
    'canada':['canada','toronto','vancouver','montreal'], 'france':['france','paris'],
    'germany':['germany','berlin','munich'], 'australia':['australia','sydney','melbourne'],
    'singapore':['singapore'], 'remote':['remote'],
}
def country_matches(location:str,country:str)->bool:
    place=(location or '').casefold(); key=country.casefold()
    aliases=COUNTRY_ALIASES.get(key,[key])
    return any(alias in place for alias in aliases)

@app.get('/health')
def health(): return {'ok':True,'service':'Career Compass','timezone':'Asia/Kolkata'}
@app.get('/ready')
def ready():
    try:
        with engine.connect() as connection: connection.execute(sql_text('SELECT 1'))
        store.check_ready()
    except Exception: raise HTTPException(503,'Required data services are unavailable')
    return {'ready':True}
@app.get('/api/dashboard')
def dashboard():
    with Session() as d:
        eligible=select(Job).where(Job.closed==False,Job.search_family!='',Job.score>=50)
        apps=d.scalars(select(Application)).all()
        resume=d.scalar(select(Resume).where(Resume.is_master==True).order_by(Resume.id.desc()))
        evidence=resume.extracted_text if resume else ''
        jobs=d.scalars(eligible.order_by(Job.score.desc(),Job.first_seen.desc()).limit(100)).all()
        total=d.scalar(select(func.count()).select_from(eligible.subquery()))
        shortlisted=d.scalar(select(func.count()).select_from(eligible.where(Job.status=='shortlisted').subquery()))
        return {'jobs':[job_json(j,evidence) for j in jobs],'sources':source_overview(d),'counts':{'jobs':total,'shortlisted':shortlisted,'applications':len(apps),'interviews':sum(a.status=='interview' for a in apps),'awaiting_approval':sum(a.status=='pending approval' for a in apps)},'actions':['Review new high-match jobs','Prepare tailored resume','Approve outreach drafts','Check follow-ups and interviews']}
def job_json(j,evidence=None):
    # Read the uploaded master on demand so the match improves when the profile is completed.
    if evidence is None:
        with Session() as profile_db:
            resume=profile_db.scalar(select(Resume).where(Resume.is_master==True).order_by(Resume.id.desc()))
            evidence=resume.extracted_text if resume else ''
    score,found,missing=match(j,evidence)
    from .social import recent_publication
    return {'published':j.published,'recent':recent_publication(j.published),'verified_at':j.verified_at.isoformat() if j.verified_at else None,'id':j.id,'title':j.title,'company':j.company,'location':', '.join(part.strip() for part in (j.location or '').split(',') if part.strip().casefold() not in ('unavailable','n/a')),'url':j.url,'description':j.description,'source':j.source,'family':j.search_family,'status':j.status,'score':score,'keywords':found,'missing':missing,'eligibility':eligibility(j),'match_basis':'Active master resume and job description','salary_min':j.salary_min,'salary_max':j.salary_max,'currency':j.currency,'seen':j.first_seen.isoformat(),'last_seen':j.last_seen.replace(tzinfo=timezone.utc).isoformat()}
@app.get('/api/jobs')
def jobs(q:str='',source:str='',status:str='',country:str='',limit:int=500,offset:int=0,brief:bool=False,
         family:str='',scope:str='matches',company_id:int|None=None,paged:bool=False):
    with Session() as d:
        resume=d.scalar(select(Resume).where(Resume.is_master==True).order_by(Resume.id.desc()))
        evidence=resume.extracted_text if resume else ''
        query=select(Job).where(Job.closed==False,Job.search_family!='')
        if scope in ('matches','personalized'):
            if scope=='matches':
                query=query.where(Job.score>=50)
            query=query.where(Job.score>=50)
        elif scope=='careers':
            direct=select(Posting.job_id).where(Posting.active==True,Posting.source.in_(CAREER_SOURCES))
            query=query.where(or_(Job.source.in_(CAREER_SOURCES),Job.id.in_(direct)))
        elif scope=='imports':
            alert=select(Posting.job_id).where(Posting.board=='alert')
            query=query.where(or_(~Job.source.in_([*CAREER_SOURCES,*PUBLIC_FEEDS]),Job.id.in_(alert)))
        elif scope!='all':
            raise HTTPException(400,'Unknown job view')
        if company_id is not None:
            company=d.get(Company,company_id)
            if not company: raise HTTPException(404,'Company not found')
            linked=select(Posting.job_id).where(Posting.active==True,or_(
                (Posting.source=='careers') & (Posting.board==str(company_id)),
                (Posting.source==company.platform) & (Posting.board==company.board)))
            query=query.where(or_(Job.id.in_(linked),func.lower(Job.company)==company.name.casefold()))
        if family: query=query.where(Job.search_family==family)
        if q: query=query.where(or_(*[col.icontains(q,autoescape=True) for col in (Job.title,Job.company,Job.description)]))
        if source:
            sources=[source,source+'-email',source+'-feed'] if source in ('linkedin','naukri','indeed','dice','wellfound','hirist','cutshort','instahyre','foundit','glassdoor') else [source]
            observed=select(Posting.job_id).where(Posting.source.in_(sources),or_(Posting.active==True,Posting.board=='alert'))
            query=query.where(or_(Job.source.in_(sources),Job.id.in_(observed)))
        if status: query=query.where(Job.status==status)
        if country:
            aliases=INDIA_NAMES if country.casefold()=='india' else COUNTRY_ALIASES.get(country.casefold(),[country])
            query=query.where(or_(*[Job.location.icontains(a,autoescape=True) for a in aliases]))
        if scope=='personalized':
            from .social import load_leads
            rows=[]
            known=set()
            ranked_ids=set()
            for j in d.scalars(query):
                r=job_json(j,evidence)
                if not r['eligibility']['geography_verified'] or any('experience requirement' in m or 'Seniority needs review' in m for m in r['missing']): continue
                if brief: r.pop('description',None)
                rows.append(r)
                known.add(canonical_url(j.url))
                ranked_ids.add(j.id)
            for p in load_leads(Session):
                if not p['suitable'] or p['job_id'] or p['related_job'] in ranked_ids or source and source!='social' or status or company_id: continue
                linked={canonical_url(u) for u in [p['url'],p['application_url']] if u}
                if linked & known: continue
                fam=role_family(p['title'],p['content'])
                if (family and family!=fam) or (country and not country_matches(p['location'],country)) or q.casefold() not in (p['content']+' '+p['company']).casefold(): continue
                known.update(linked)
                rows.append(dict(id='social-'+p['key'],social_key=p['key'],title=p['title'],family=fam,score=p['score'],company=p['company'] or 'Company unconfirmed',
                    location=p['location'],source='social',url=p['url'],recent=p['recent'],seen=p['first_seen'],eligibility={'salary':p['salary'] or 'Undisclosed / unverified','location':p['location']}))
            rows.sort(key=lambda r:(bool(r.get('recent')),r['score'],r['seen']),reverse=True)
            page=rows[max(0,offset):max(0,offset)+min(max(1,limit),500)]
            return {'jobs':page,'total':len(rows),'families':FAMILIES} if paged else page
        total=d.scalar(select(func.count()).select_from(query.subquery())) if paged else None
        query=query.order_by(Job.score.desc(),Job.first_seen.desc(),Job.id).offset(max(0,offset)).limit(min(max(1,limit),500))
        rows=[job_json(j,evidence) for j in d.scalars(query)]
        if brief:
            for row in rows: row.pop('description',None)
        return {'jobs':rows,'total':total,'families':FAMILIES} if paged else rows
@app.post('/api/jobs/import')
def import_job(payload:ImportJob):
    if not payload.url.startswith(('http://','https://')): raise HTTPException(400,'Provide the original job URL')
    payload.currency=payload.currency.upper()
    if eligibility(Job(**payload.model_dump()))['blocked']: raise HTTPException(400,'The disclosed salary or work authorization restriction falls outside your eligibility rules')
    with Session() as d:
        j=d.scalar(select(Job).where(Job.url==payload.url))
        if not j:
            canonical=canonical_url(payload.url)
            same=next((job_id for job_id,url in d.execute(select(Job.id,Job.url)) if canonical_url(url)==canonical),None)
            if same: j=d.get(Job,same)
        if not j: j=Job(**payload.model_dump()); d.add(j)
        else:
            for k,v in payload.model_dump(exclude_unset=True).items():
                if k not in ('source','url') and v not in ('',None): setattr(j,k,v)
        master=d.scalar(select(Resume).where(Resume.is_master==True).order_by(Resume.id.desc()))
        evidence=master.extracted_text if master else ''
        index_job(j,evidence)
        d.commit(); d.refresh(j); return job_json(j,evidence)
@app.post('/api/sources/refresh')
async def refresh(): return await run_cycle()
@app.get('/api/sources')
def sources():
    with Session() as d: return source_overview(d)
@app.post('/api/resume/upload')
async def upload_resume(file:UploadFile=File(...)):
    ext=Path(file.filename or '').suffix.lower()
    if ext not in ('.pdf','.docx'): raise HTTPException(400,'Upload a PDF or DOCX')
    raw=await file.read(12*1024*1024+1)
    if len(raw)>12*1024*1024: raise HTTPException(413,'Maximum resume size is 12 MB')
    safe=re.sub(r'[^\w.-]','_',Path(file.filename).name); key=f'masters/{uuid.uuid4().hex}_{safe}'
    text=''
    try:
        if ext=='.pdf':
            import pymupdf
            with pymupdf.open(stream=raw,filetype='pdf') as doc: text='\n'.join(page.get_text(sort=True) for page in doc)
        else:
            from docx import Document
            import io
            doc=Document(io.BytesIO(raw)); text=packs.docx_text(doc)
    except Exception as e: raise HTTPException(422,f'Could not extract resume text: {e}')
    if not text.strip(): raise HTTPException(422,'Upload a document with selectable text')
    reference=store.save_bytes(key,raw,DATA)
    with Session() as d:
        prior=d.scalars(select(Resume).where(Resume.is_master==True)).all()
        for p in prior: p.is_master=False
        row=Resume(filename=safe,path=reference,extracted_text=text); d.add(row); d.flush(); index_resume(d,force=True); d.refresh(row)
        return {'id':row.id,'filename':row.filename,'text':text,'uploaded':row.uploaded.isoformat(),'master_preserved':True}
@app.get('/api/resume')
def get_resume():
    with Session() as d:
        r=d.scalar(select(Resume).where(Resume.is_master==True).order_by(Resume.id.desc()))
        return None if not r else {'id':r.id,'filename':r.filename,'text':r.extracted_text,'uploaded':r.uploaded.isoformat()}
_pack_locks=[threading.Lock() for _ in range(32)]


def pack_response(row, text=None):
    report=json.loads(row.report)
    pdf_ref=row.resume_path
    docx_ref=store.sibling(pdf_ref,'.docx')
    if not store.exists(docx_ref) or not store.exists(pdf_ref):
        raise HTTPException(404,'Saved documents are missing. Generate this pack again.')
    from io import BytesIO
    preview=text or packs.docx_text(Document(BytesIO(store.read_bytes(docx_ref))))
    email=re.search(r'[\w.\-+]+@[\w.\-]+\.[A-Za-z]{2,}',preview)
    fields={'Name':preview.splitlines()[0]} if preview.strip() else {}
    if email: fields['Email']=email.group()
    return dict(report=report,fields=fields,approval_required=True,resume_path=pdf_ref,docx_path=docx_ref,
                pdf_url=f'/api/jobs/{row.job_id}/documents/pdf?version={row.id}',docx_url=f'/api/jobs/{row.job_id}/documents/docx?version={row.id}',
                resume_text=preview,cover_letter=row.cover_letter,
                **{key:report.get(key) for key in ('achievements','application_question','application_answer','application_answers','recruiter_draft')})


def prepare_pack(job_id,layout='ats',track=True):
    if layout not in ('ats','original'): raise HTTPException(400,'Unknown resume layout')
    with _pack_locks[job_id%len(_pack_locks)], Session() as d:
        j=d.get(Job,job_id)
        r=d.scalar(select(Resume).where(Resume.is_master==True).order_by(Resume.id.desc()))
        if not j: raise HTTPException(404,'Job not found')
        if not r: raise HTTPException(409,'Upload your master resume first')
        if j.closed or eligibility(j)['blocked']: raise HTTPException(409,'This job is closed or outside your eligibility rules')
        signature=hashlib.sha256(json.dumps([9,r.id,r.extracted_text,j.title,j.company,j.location,j.description,j.salary_min,j.salary_max,layout]).encode()).hexdigest()
        row=d.scalar(select(Tailored).where(Tailored.job_id==job_id,Tailored.report.contains(signature)).order_by(Tailored.id.desc()))
        fresh=not row or not store.exists(row.resume_path) or not store.exists(store.sibling(row.resume_path,'.docx'))
        if not fresh and track and os.getenv('GROQ_API_KEY'):
            previous=json.loads(row.report)
            fresh=bool(previous.get('matched_job_terms') and previous.get('ranking_method')=='Local matching' and not previous.get('reviewed_on_demand'))
        text=None
        if fresh:
            score,matched,missing=match(j,r.extracted_text)
            matched,method=packs.order_skills(j,matched,use_ai=track)
            material=packs.materials(r.extracted_text,j,matched)
            text=material.pop('resume_text')
            summary=material.pop('summary')
            letter=material.pop('cover_letter')
            folder=DATA/'tailored'/str(job_id)/uuid.uuid4().hex
            folder.mkdir(parents=True)
            stem=re.sub(r'[^\w-]+','_',j.company+'_'+j.title).strip('_')[:64] or 'Application'
            pdf=folder/(stem+'_Resume.pdf')
            docx=pdf.with_suffix('.docx')
            note='Single-column ATS layout. The complete extracted master text follows the targeted qualifications.'
            try:
                packs.write_ats(text,docx,pdf)
                if layout=='original':
                    source=folder/('master'+Path(r.filename).suffix.lower())
                    source.write_bytes(store.read_bytes(r.path))
                    try:
                        if source.suffix.lower()=='.docx':
                            _tailor_docx_in_original_layout(source,docx,summary)
                            text=packs.docx_text(Document(docx))
                            _convert_docx_to_pdf(docx,pdf)
                        else:
                            _tailor_pdf_in_original_layout(source,pdf,summary)
                            import pymupdf
                            with pymupdf.open(pdf) as actual:
                                text='\n'.join(p.get_text(sort=True) for p in actual)
                            # Mirror the actual PDF content into an editable Word version.
                            duplicate=folder/'preview.pdf'
                            packs.write_ats(text,docx,duplicate)
                            duplicate.unlink()
                        note='Used the master layout for the original file type. Review the exported files before applying.'
                    except (HTTPException,OSError,ValueError,RuntimeError):
                        text=packs.materials(r.extracted_text,j,matched)['resume_text']
                        packs.write_ats(text,docx,pdf)
                        note='The original layout could not be exported safely. Both files use the single-column ATS layout.'
                report=dict(signature=signature,internal_ats_estimate=score,matched_job_terms=matched,missing_or_unverified=missing,
                            eligibility=eligibility(j),ranking_method=method,reviewed_on_demand=track,tailoring_note=note,review_required=True,**material)
                key=f'tailored/{job_id}/{folder.name}/{stem}_Resume.pdf'
                pdf_ref=store.save_bytes(key,pdf.read_bytes(),DATA)
                store.save_bytes(store.sibling(key,'.docx'),docx.read_bytes(),DATA)
                if store.blob_enabled: shutil.rmtree(folder,ignore_errors=True)
                row=Tailored(job_id=job_id,resume_path=pdf_ref,cover_letter=letter,report=json.dumps(report))
                d.add(row)
                d.flush()
            except Exception:
                shutil.rmtree(folder)
                raise
        if track:
            application=d.scalar(select(Application).where(Application.job_id==job_id))
            if not application:
                application=Application(job_id=job_id,status='ready for review')
                d.add(application)
            if not application.submitted_at:
                application.resume_path=row.resume_path
                application.cover_letter=row.cover_letter
            if j.status=='new': j.status='shortlisted'
        d.commit()
        if track:
            response=pack_response(row,text)
            supplied=(j.description or '').strip()
            headline=supplied.casefold() in ('',j.title.casefold(),(j.title+' at '+j.company).casefold())
            response['job_description']='' if headline else supplied
            link=d.get(ApplyLink,job_id)
            response['apply_url']=link.url if link and link.url.startswith(('https://','http://')) else (j.url if j.url.startswith(('https://','http://')) else '')
            response['format']='original' if 'Used the master layout' in json.loads(row.report).get('tailoring_note','') else 'ats'
            response['sources']=[dict(source=o.source,board=o.board,url=o.url) for o in d.scalars(select(Posting).where(Posting.job_id==job_id))]
            return response
        return fresh


@app.post('/api/jobs/{job_id}/tailor')
def tailor(job_id:int,layout:str='ats'):
    return prepare_pack(job_id,layout)


@app.get('/api/jobs/{job_id}/pack')
def saved_pack(job_id:int):
    with Session() as db:
        application=db.scalar(select(Application).where(Application.job_id==job_id))
        query=select(Tailored).where(Tailored.job_id==job_id)
        row=db.scalar(query.where(Tailored.resume_path==application.resume_path).order_by(Tailored.id.desc())) if application else None
        row=row or db.scalar(query.order_by(Tailored.id.desc()))
        if not row: raise HTTPException(404,'No saved application pack')
        response=pack_response(row)
        link=db.get(ApplyLink,job_id)
        job=db.get(Job,job_id)
        response['apply_url']=link.url if link and link.url.startswith(('https://','http://')) else (job.url if job and job.url.startswith(('https://','http://')) else '')
        response['format']='original' if 'Used the master layout' in json.loads(row.report).get('tailoring_note','') else 'ats'
        return response


def _tailor_docx_in_original_layout(source:Path,target:Path,summary:str):
    from docx import Document
    doc=Document(source)
    paragraphs=doc.paragraphs
    for index,p in enumerate(paragraphs):
        if p.text.strip().casefold()!='professional summary': continue
        body=next((q for q in paragraphs[index+1:] if q.text.strip()),None)
        if body is None or body.text.strip().casefold() in packs.HEADINGS: break
        if body.runs:
            body.runs[0].text=summary
            for run in body.runs[1:]: run._element.getparent().remove(run._element)
        else: body.add_run(summary)
        skill_header=next((i for i,q in enumerate(paragraphs) if q.text.strip().casefold().rstrip(':') in ('technical skills','skills','core competencies')),None)
        if skill_header is not None and not any('deepeval' in q.text.casefold() for q in paragraphs[skill_header+1:]):
            insert=next((q for q in paragraphs[skill_header+1:] if q.text.strip().casefold() in packs.HEADINGS),None)
            from docx.text.paragraph import Paragraph
            from docx.oxml import OxmlElement
            new=OxmlElement('w:p')
            (insert._p if insert is not None else paragraphs[-1]._p).addprevious(new) if insert is not None else doc.element.body.append(new)
            added=Paragraph(new,doc)
            if skill_header+1<len(paragraphs): added.style=paragraphs[skill_header+1].style
            added.add_run('LLM Evaluation: DeepEval')
        doc.save(target); return
    raise HTTPException(422,'Could not find the Professional Summary paragraph in the master DOCX')

def _convert_docx_to_pdf(source:Path,target:Path):
    candidates=[Path(r'C:\Program Files\LibreOffice\program\soffice.exe'),Path(r'C:\Program Files (x86)\LibreOffice\program\soffice.exe')]
    executable=next((str(p) for p in candidates if p.is_file()),shutil.which('soffice'))
    if not executable:
        raise HTTPException(503,'Free PDF export needs LibreOffice installed on the backend host; the format-preserving DOCX is ready to download.')
    target.unlink(missing_ok=True)
    with tempfile.TemporaryDirectory(dir=target.parent) as profile:
        profile_uri=Path(profile).resolve().as_uri()
        try:
            result=subprocess.run([executable,'--headless',f'-env:UserInstallation={profile_uri}','--convert-to','pdf','--outdir',str(target.parent),str(source)],capture_output=True,text=True,timeout=60)
        except (OSError,subprocess.TimeoutExpired) as exc:
            raise HTTPException(503,f'LibreOffice could not export the tailored PDF: {exc}')
    if result.returncode!=0 or not target.is_file():
        raise HTTPException(503,'LibreOffice did not produce the tailored PDF. The format-preserving DOCX is ready to download.')

def _tailor_pdf_in_original_layout(source:Path,target:Path,summary:str):
    import pymupdf
    doc=pymupdf.open(source)
    page=doc[0]
    headers=page.search_for('PROFESSIONAL SUMMARY')
    if not headers: raise HTTPException(422,'Could not locate the summary section in the master PDF')
    header=headers[0]
    end=min((b[1] for b in page.get_text('blocks') if b[1]>header.y1 and b[4].strip().casefold() in packs.HEADINGS),default=None)
    if end is None: raise HTTPException(422,'Could not identify the end of the summary safely')
    blocks=[b for b in page.get_text('blocks') if b[1]>=header.y1-1 and b[3]<=end and b[4].strip().casefold() not in packs.HEADINGS]
    if not blocks: raise HTTPException(422,'Could not locate the summary text in the master PDF')
    rect=pymupdf.Rect(blocks[0][:4])
    for block in blocks[1:]: rect.include_rect(pymupdf.Rect(block[:4]))
    page.add_redact_annot(rect,fill=(1,1,1)); page.apply_redactions(images=0,graphics=0,text=0)
    system_font=Path(r'C:\Windows\Fonts\Carlito-Regular.ttf')
    font_name='ResumeBody'
    if system_font.is_file(): page.insert_font(fontname=font_name,fontfile=str(system_font))
    else: font_name='helv'
    inserted=-1
    for size in (9.5,9.2,8.9,8.6,8.3,8.0):
        inserted=page.insert_textbox(rect+(-0.5,-0.5,0.5,0.5),summary,fontname=font_name,fontsize=size,lineheight=1.15,color=(0.33,0.33,0.33),overlay=True)
        if inserted>=0: break
    if inserted<0: raise HTTPException(422,'The tailored summary does not fit the original layout safely')
    doc.save(target,garbage=4,deflate=True)
    doc.close()

@app.get('/api/jobs/{job_id}/documents/{kind}')
def tailored_document(job_id:int,kind:str,version:int|None=None):
    if kind not in ('pdf','docx'): raise HTTPException(404,'Document type not found')
    with Session() as d:
        query=select(Tailored).where(Tailored.job_id==job_id)
        if version is not None: query=query.where(Tailored.id==version)
        row=d.scalar(query.order_by(Tailored.id.desc()))
        if not row: raise HTTPException(404,'Tailored document not found')
        path=row.resume_path if kind=='pdf' else store.sibling(row.resume_path,'.docx')
        if not store.exists(path): raise HTTPException(404,'Document file missing')
        report=json.loads(row.report)
        suffix='-master-layout' if 'master layout' in report.get('tailoring_note','').casefold() else '-ats'
        base_name=path[7:] if path.startswith('blob://') else path
        filename=f'{Path(base_name).stem}{suffix}{Path(base_name).suffix}'
        media='application/pdf' if kind=='pdf' else 'application/vnd.openxmlformats-officedocument.wordprocessingml.document'
        return Response(content=store.read_bytes(path),media_type=media,headers={'Content-Disposition':f'attachment; filename="{filename}"'})
@app.get('/api/applications')
def applications():
    with Session() as d:
        rows=d.scalars(select(Application).order_by(Application.updated.desc())).all()
        result=[]
        for a in rows:
            job=d.get(Job,a.job_id)
            # A stale or manually edited database row must not crash the whole Applications page.
            if job is None: continue
            version=d.scalar(select(Tailored.id).where(Tailored.job_id==a.job_id,Tailored.resume_path==a.resume_path).order_by(Tailored.id.desc()))
            result.append({'version':version,'id':a.id,'job_id':a.job_id,'job':job_json(job),'status':a.status,'resume_path':a.resume_path,'cover_letter':a.cover_letter,'submitted_at':a.submitted_at.isoformat() if a.submitted_at else None})
        return result
@app.patch('/api/applications/{app_id}')
def update_application(app_id:int,p:StatusUpdate):
    allowed=['shortlisted','tailoring in progress','resume ready','ready for review','application in progress','pending approval','submitted','confirmation received','assessment','interview','offer','rejected','withdrawn','closed']
    if p.status.lower() not in allowed: raise HTTPException(400,'Unknown application status')
    with Session() as d:
        a=d.get(Application,app_id)
        if not a: raise HTTPException(404,'Application not found')
        a.status=p.status.lower()
        if a.status=='submitted' and not p.confirmed: raise HTTPException(403,'Confirm that you submitted this application on the employer portal first.')
        if a.status=='submitted': a.submitted_at=now()
        d.add(Timeline(application_id=a.id,event=a.status,note='Candidate confirmed submission' if a.status=='submitted' else 'Updated by candidate')); d.commit(); return {'ok':True,'status':a.status}
@app.get('/api/analytics')
def analytics():
    with Session() as d:
        apps=d.scalars(select(Application)).all(); counts={}
        for a in apps: counts[a.status]=counts.get(a.status,0)+1
        responses=sum(counts.get(s,0) for s in ['assessment','interview','offer','rejected','confirmation received'])
        interviews=counts.get('interview',0)+counts.get('offer',0)
        by_source={}; by_title={}
        for a in apps:
            job=d.get(Job,a.job_id); key=job.source if job else 'unknown'; bucket=by_source.setdefault(key,{'applications':0,'responses':0,'interviews':0})
            bucket['applications']+=1; bucket['responses']+=int(a.status in ['assessment','interview','offer','rejected','confirmation received']); bucket['interviews']+=int(a.status in ['interview','offer'])
            title=job.title if job else 'unknown'; tb=by_title.setdefault(title,{'applications':0,'responses':0,'interviews':0}); tb['applications']+=1; tb['responses']+=int(a.status in ['assessment','interview','offer','rejected','confirmation received']); tb['interviews']+=int(a.status in ['interview','offer'])
        return {'applications':len(apps),'by_status':counts,'by_source':by_source,'by_title':by_title,'application_to_response_rate':round(responses/len(apps)*100,1) if apps else None,'response_to_interview_rate':round(interviews/responses*100,1) if responses else None,'interview_to_offer_rate':round(counts.get('offer',0)/interviews*100,1) if interviews else None,'sample_warning':'Directional only; wait for at least 10 applications per segment before drawing conclusions.'}
@app.post('/api/contacts')
def add_contact(p:ContactIn):
    with Session() as d:
        c=Contact(**p.model_dump()); d.add(c); d.commit(); d.refresh(c); return {'id':c.id,'approval':'draft','sent':False}
@app.get('/api/contacts')
def contacts():
    with Session() as d: return [{'id':c.id,'name':c.name,'company':c.company,'profile_url':c.profile_url,'source':c.source,'target_role':c.target_role,'draft':c.draft,'approval':c.approval,'follow_up':c.follow_up} for c in d.scalars(select(Contact)).all()]
@app.get('/api/profile/optimize')
def profile_optimizer(): return {'status':'Draft recommendations only','sections':['Headline','About','Skills','Experience','Projects','Featured'],'suggestions':['State target AI/ML role and verified specialization in the headline.','Use measurable, resume-supported project outcomes in About.','Keep skills ordered by demonstrated relevance.','Show DecisionTwin AI and PaperMind/RAG work with clear ownership.'],'approval_required':True}
@app.get('/api/interviews')
def interviews(): return {'questions':{'AI/ML':['How do you select evaluation metrics for an imbalanced problem?','How do you separate data drift from model regressions?'],'NLP and LLM':['How would you evaluate retrieval separately from generation in a RAG system?','When would hybrid BM25 and vector retrieval help?'],'Agentic AI':['How do you constrain tools and validate agent state transitions?'],'Backend':['How would you design a reliable FastAPI inference service?'],'Behavioral':['Describe a verified project where feedback changed your technical design.']},'company_research':'Add verified research manually per role. Do not invent candidate anecdotes.'}
@app.get('/api/daily-plan')
def daily_plan(): return {'date':now().date().isoformat(),'items':['Review new high-fit roles','Finish resume and job facts review','Approve or edit outreach drafts','Check due follow-ups and interview preparation'],'generated_from':'Local application data'}

_cycle_lock=asyncio.Lock()
_cycle_phase='Idle'


_portal_lock=asyncio.Lock()


@app.post('/api/alerts/sync')
async def sync_portals():
    import httpx
    from .alerts import save_imports
    from .public_http import HEADERS, PublicReader
    from .portal_feeds import read_portal_feed
    async with _portal_lock:
        runs=[]
        def record(source,board,count,ok,error):
            with Session() as db:
                db.add(SourceRun(source=source,board=board,count=count,succeeded=ok,error=error))
                db.commit()
            runs.append(dict(source=source,board=board,count=count,success=ok,error=error))
        outcome,count=await asyncio.to_thread(read_alert_folder,Session,os.getenv('ALERT_DIR','./data/alerts'))
        record('email','folder',count,outcome[3],outcome[5])
        if os.getenv('ALERT_IMAP_HOST'):
            ok,n,reason=await asyncio.to_thread(read_mailbox,Session,os.environ['ALERT_IMAP_HOST'],os.getenv('ALERT_IMAP_USER'),os.getenv('ALERT_IMAP_PASSWORD'),os.getenv('ALERT_IMAP_FOLDER','Job Alerts'))
            record('email','imap',n,ok,reason)
        async with httpx.AsyncClient(timeout=20,headers=HEADERS) as client:
            reader=PublicReader(client)
            for portal in ('linkedin','naukri'):
                url=os.getenv(portal.upper()+'_FEED_URL')
                if not url: continue
                try:
                    rows=await read_portal_feed(reader,portal,url)
                    with Session() as db:
                        _,added=save_imports(db,rows)
                        db.commit()
                    record(portal+'-feed','publisher',added,True,'')
                except (ValueError,httpx.HTTPError,OSError,SyntaxError) as exc:
                    record(portal+'-feed','publisher',0,False,'Publisher feed unavailable ('+type(exc).__name__+')')
        return {'runs':runs}


async def run_cycle():
    global _cycle_phase
    if _cycle_lock.locked(): raise HTTPException(409,'Refresh already running')
    async with _cycle_lock:
        try:
            _cycle_phase='Checking career pages and public boards'
            runs=await refresh_sources()
            _cycle_phase='Importing saved alerts'
            runs.extend((await sync_portals())['runs'])
            runs.extend(await sync_social())
            with Session() as d:
                candidates=d.scalars(select(Job).where(Job.closed==False,Job.score>=65).order_by(Job.score.desc())).all()
                master=d.scalar(select(Resume).where(Resume.is_master==True).order_by(Resume.id.desc()))
                ids=[j.id for j in candidates if master and eligibility(j)['geography_verified'] and j.description and match(j,master.extracted_text)[1]]
            generated=0
            failed=[]
            for i,job_id in enumerate(ids,1):
                _cycle_phase=f'Preparing application packs {i}/{len(ids)}'
                try:
                    generated+=int(await asyncio.to_thread(prepare_pack,job_id,'ats',False))
                except Exception as exc:
                    failed.append(f'Job {job_id}: {str(exc)[:180]}')
            with Session() as d:
                d.add(SourceRun(source='application packs',board='local',succeeded=not failed,count=generated,error=' | '.join(failed)[:1000]))
                d.commit()
            return dict(runs=runs,generated=generated,pack_errors=failed)
        finally:
            _cycle_phase='Idle'


@app.get('/api/settings')
def settings():
    scheduler=getattr(app.state,'scheduler',None)
    job=scheduler.get_job('job-refresh') if scheduler and scheduler.running else None
    return dict(portal_feeds=[p for p in ('linkedin','naukri') if os.getenv(p.upper()+'_FEED_URL')],mailbox_configured=bool(os.getenv('ALERT_IMAP_HOST') and os.getenv('ALERT_IMAP_USER') and os.getenv('ALERT_IMAP_PASSWORD')),groq_configured=bool(os.getenv('GROQ_API_KEY')),model=os.getenv('GROQ_MODEL') or packs.MODEL,
                scheduler=bool(job),next_refresh=job.next_run_time.isoformat() if job else None,phase=_cycle_phase)


@app.get('/api/sources/history')
def history(limit:int=100):
    with Session() as d:
        return [dict(id=r.id,source=r.source,board=r.board,attempted=r.attempted.replace(tzinfo=timezone.utc).isoformat(),
                     success=r.succeeded,complete=r.complete,count=r.count,error=r.error)
                for r in d.scalars(select(SourceRun).order_by(SourceRun.id.desc()).limit(min(max(limit,1),500)))]


@app.get('/api/companies')
def companies():
    with Session() as d:
        by_name={}
        open_roles=select(Job.id).where(Job.closed==False,Job.search_family!='')
        by_employer={}
        for job_id,name in d.execute(select(Job.id,Job.company).where(Job.id.in_(open_roles))):
            by_employer.setdefault(name.casefold(),set()).add(job_id)
        by_board={}
        for job_id,src,board in d.execute(select(Posting.job_id,Posting.source,Posting.board).where(Posting.active==True,Posting.job_id.in_(open_roles))):
            by_board.setdefault((src,board),set()).add(job_id)
        for c in d.scalars(select(Company).order_by(Company.id)):
            ids=by_employer.get(c.name.casefold(),set()) | by_board.get((c.platform,c.board),set()) | by_board.get(('careers',str(c.id)),set())
            status=c.status
            checked=c.checked
            if c.name.casefold()=='accenture':
                latest=d.scalar(select(SourceRun).where(SourceRun.source=='accenture').order_by(SourceRun.id.desc()).limit(1))
                if latest: checked=latest.attempted
                status=('India careers sitemap · '+('partial check' if latest.succeeded else latest.error)) if latest else 'India careers sitemap queued'
            if c.platform=='workday' and c.name.casefold()!='accenture':
                run=d.scalar(select(SourceRun).where(SourceRun.source=='workday',SourceRun.board==c.board).order_by(SourceRun.id.desc()).limit(1))
                if run:
                    checked=run.attempted
                    status=('Public Workday sitemap · partial check' if run.succeeded else run.error)
            by_name.setdefault(c.name.casefold(),dict(id=c.id,name=c.name,seed_url=c.seed_url,career_url=c.career_url,
                platform=c.platform,board=c.board,status=status,ai_jobs=len(ids),checked=checked.replace(tzinfo=timezone.utc).isoformat() if checked else None))
        return sorted(by_name.values(),key=lambda c:c['name'].casefold())


@app.get('/api/companies/{company_id}/jobs')
def company_jobs(company_id:int,offset:int=0,limit:int=50,family:str='',paged:bool=False):
    return jobs(scope='all',company_id=company_id,offset=offset,limit=limit,family=family,brief=True,paged=paged)


class CompanyInput(BaseModel):
    name:str
    url:str


@app.post('/api/companies')
def add_company(payload:CompanyInput):
    from urllib.parse import urlsplit
    parsed=urlsplit(payload.url)
    if parsed.scheme!='https' or not parsed.hostname or not payload.name.strip(): raise HTTPException(400,'Provide a company name and official HTTPS URL')
    with Session() as d:
        row=d.scalar(select(Company).where(Company.seed_url==payload.url))
        if not row:
            row=Company(name=payload.name.strip(),seed_url=payload.url)
            d.add(row)
            d.commit()
        return dict(id=row.id,status=row.status)


@app.post('/api/alerts/import')
async def upload_alert(file:UploadFile=File(...)):
    raw=await file.read(8*1024*1024+1)
    if len(raw)>8*1024*1024: raise HTTPException(413,'Maximum alert size is 8 MB')
    with Session() as d:
        try: count,added=import_alert(d,raw)
        except ValueError as exc: raise HTTPException(422,str(exc)) from exc
        d.add(SourceRun(source='email',board='upload',succeeded=True,count=added))
        d.commit()
        return dict(found=count,added=added)


@app.get('/api/imports')
def recent_imports():
    return jobs(scope='imports')


ui=Path(__file__).resolve().parents[1]/'frontend'
dist=ui/'dist'
if dist.exists(): app.mount('/assets',StaticFiles(directory=dist/'assets'),name='assets')
@app.get('/manifest.webmanifest')
def manifest():
    candidates=[dist/'manifest.webmanifest',ui/'public'/'manifest.webmanifest']
    target=next((p for p in candidates if p.is_file()),None)
    if not target: raise HTTPException(404,'Manifest unavailable')
    return FileResponse(target,media_type='application/manifest+json')
@app.get('/sw.js')
def service_worker():
    candidates=[dist/'sw.js',ui/'public'/'sw.js']
    target=next((p for p in candidates if p.is_file()),None)
    if not target: raise HTTPException(404,'Service worker unavailable')
    return FileResponse(target,media_type='application/javascript')
@app.get('/icon.svg')
def icon():
    candidates=[dist/'icon.svg',ui/'public'/'icon.svg']
    target=next((p for p in candidates if p.is_file()),None)
    if not target: raise HTTPException(404,'Icon unavailable')
    return FileResponse(target,media_type='image/svg+xml')
@app.get('/{path:path}')
def frontend(path:str):
    target=(dist/path).resolve()
    if not target.is_relative_to(dist.resolve()) or path.startswith('api/'): raise HTTPException(404,'Page unavailable')
    for candidate in [target,dist/'index.html',ui/'index.html']:
        if candidate.is_file(): return FileResponse(candidate)
    raise HTTPException(404,'Frontend not built')

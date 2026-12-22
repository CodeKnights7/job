import hashlib
import re
from email import policy
from email.parser import BytesParser
from html import unescape
from pathlib import Path
from urllib.parse import urlsplit, parse_qs

from sqlalchemy import select

from .discovery import Page
from .roles import role_family
from .models import IndexState, Job, Posting
from .services import canonical_url, index_resume, index_job

PORTALS = {
    'dice':(r'(?:[\w-]+\.)*dice\.com',r'/job-detail/'),
    'linkedin':(r'(?:[\w-]+\.)*linkedin\.com',r'/(?:comm/)?jobs/view/'),
    'indeed':(r'(?:[\w-]+\.)*indeed\.(?:com|co\.in|co\.uk|ca|de|fr)',r'/(?:viewjob|rc/clk|pagead/clk)'),
    'naukri':(r'(?:[\w-]+\.)*naukri\.com',r'/job-listings?-'),
    'foundit':(r'(?:[\w-]+\.)*foundit\.in',r'/job/'),
    'instahyre':(r'(?:[\w-]+\.)*instahyre\.com',r'/job-'),
    'hirist':(r'(?:[\w-]+\.)*hirist\.(?:tech|com)',r'/j/'),
    'cutshort':(r'(?:[\w-]+\.)*cutshort\.io',r'/job/'),
    'wellfound':(r'(?:[\w-]+\.)*wellfound\.com',r'/(?:jobs/|company/[^/]+/jobs/)'),
    'glassdoor':(r'(?:[\w-]+\.)*glassdoor\.(?:com|co\.in)',r'/(?:job-listing|partner/jobListing)'),
}


def extract_alert(raw):
    message=BytesParser(policy=policy.default).parsebytes(raw)
    subject=str(message.get('subject') or '')
    parts=message.walk() if message.is_multipart() else [message]
    jobs={}
    for part in parts:
        if part.get_content_type() not in ('text/html','text/plain') or part.get_content_disposition()=='attachment':
            continue
        body=part.get_content()
        page=Page('')
        page.feed(body)
        links=list(page.links)
        if part.get_content_type()=='text/plain':
            previous=''
            for line in body.splitlines():
                for url in re.findall(r'https?://[^\s<>"]+',line):
                    links.append((url.rstrip(').,'),line.split(url)[0].strip(' -:') or previous))
                if line.strip(): previous=line.strip()
        for url,label in links:
            p=urlsplit(unescape(url))
            # Some alert buttons contain the actual posting URL in an encoded query field.
            # Read the local email only. A tracking link itself is never requested.
            destinations=[v for k,vs in parse_qs(p.query).items() if k.lower() in ('url','dest','destination','redirecturl') for v in vs]
            for dest in destinations:
                target=urlsplit(dest)
                if target.scheme=='https' and any(re.fullmatch(h,target.hostname or '',re.I) and re.search(pattern,target.path,re.I) for h,pattern in PORTALS.values()):
                    url,p=dest,target
                    break
            if p.scheme not in ('http','https') or not p.hostname: continue
            portal=next((name for name,(host,path) in PORTALS.items() if re.fullmatch(host,p.hostname,re.I) and re.search(path,p.path,re.I)),None)
            if not portal: continue
            title=' '.join(label.split())
            if not title or title.startswith('http') or re.fullmatch(r'(?:view|apply|see)(?: (?:this|the))? (?:job|now|role)',title,re.I):
                title=subject or 'Imported alert'
            key=canonical_url(url)
            role,sep,company=title.partition(' at ')
            if key in jobs and role_family(jobs[key]['title']) and not role_family(role): continue
            jobs[key]=dict(url=url,title=role[:300],company=company[:300] if sep else 'Unknown',location='Unspecified',
                           source=portal+'-email',description=title[:500])
    return list(jobs.values())


def import_alert(db,raw):
    rows=extract_alert(raw)
    if not rows: raise ValueError('No supported direct job links found. Use manual import for tracking-only links.')
    return save_imports(db,rows)


def save_imports(db,rows):
    master=index_resume(db)
    added=0
    known={canonical_url(url):job_id for job_id,url in db.execute(select(Job.id,Job.url))}
    for item in rows:
        key=canonical_url(item['url'])
        job_id=known.get(key)
        if not role_family(item['title'],item.get('description')): continue
        if not job_id:
            job=Job(**item)
            index_job(job,master.extracted_text if master else '')
            db.add(job)
            db.flush()
            job_id=job.id
            known[key]=job_id
            added+=1
        elif item['source'].endswith('-feed'):
            existing=db.get(Job,job_id)
            if existing.source in (item['source'],item['source'].replace('-feed','-email')) and item['description']:
                existing.title=item['title']
                existing.description=item['description']
                if item['company']!='Unknown': existing.company=item['company']
                if item['location']!='Unspecified': existing.location=item['location']
                index_job(existing,master.extracted_text if master else '')
        # An email supplies provenance. A later board check determines availability.
        db.merge(Posting(source=item['source'],board='alert',key=key,url=item['url'],job_id=job_id,active=False))
    return len(rows),added


def read_alert_folder(session,folder):
    path=Path(folder)
    path.mkdir(parents=True,exist_ok=True)
    count=0
    errors=[]
    with session() as db:
        for file in path.glob('*.eml'):
            try:
                if file.stat().st_size>8*1024*1024: raise ValueError('Email exceeds 8 MB')
                raw=file.read_bytes()
                key='eml:'+hashlib.sha256(raw).hexdigest()
                if db.get(IndexState,key): continue
                _,added=import_alert(db,raw)
                db.add(IndexState(key=key,value='imported'))
                db.commit()
                count+=added
            except (ValueError,OSError) as exc:
                db.rollback()
                errors.append(file.name+': '+str(exc))
    return ('email','folder',[],not errors,False,' | '.join(errors)[:500]),count


def read_mailbox(session, host, username, password, folder):
    """Read the user's dedicated alert folder using read-only IMAP and BODY.PEEK."""
    import imaplib
    import ssl
    count=0
    if not username or not password:
        return False,0,'IMAP credentials are incomplete'
    try:
        with imaplib.IMAP4_SSL(host,ssl_context=ssl.create_default_context(),timeout=20) as mail, session() as db:
            mail.login(username,password)
            status,_=mail.select('"'+folder.replace('"','')+'"',readonly=True)
            if status!='OK': return False,0,'Alert folder unavailable'
            validity=mail.response('UIDVALIDITY')[1][0]
            key='imap:'+hashlib.sha256(repr((host,username,folder,validity)).encode()).hexdigest()
            state=db.get(IndexState,key)
            last=int(state.value) if state else 0
            status,data=mail.uid('search',None,'UID',f'{last+1}:*')
            if status!='OK': return False,0,'IMAP UID search failed'
            skipped=0
            for uid in sorted((v for v in data[0].split() if int(v)>last),key=int):
                status,parts=mail.uid('fetch',uid,'(RFC822.SIZE BODY.PEEK[]<0.8388609>)')
                if status!='OK': return False,count,'Could not read an alert email'
                raw=next((part[1] for part in parts if isinstance(part,tuple)),None)
                if raw is None: return False,count,'Alert message unavailable'
                if len(raw)<=8*1024*1024 and extract_alert(raw):
                    _,added=import_alert(db,raw)
                    count+=added
                else: skipped+=1
                db.merge(IndexState(key=key,value=uid.decode('ascii')))
                db.commit()
            return True,count,(f'{skipped} messages without supported direct links or over 8 MB' if skipped else '')
    except (OSError,imaplib.IMAP4.error,ValueError) as exc:
        return False,count,f'Mailbox unavailable ({type(exc).__name__}). Check TLS, folder and account settings.'

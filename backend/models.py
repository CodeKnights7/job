from datetime import datetime, timezone
from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

def now(): return datetime.now(timezone.utc)
class Base(DeclarativeBase): pass

class Job(Base):
    __tablename__='jobs'
    id: Mapped[int]=mapped_column(primary_key=True)
    title: Mapped[str]=mapped_column(String(300)); company: Mapped[str]=mapped_column(String(300),default='Unknown')
    location: Mapped[str]=mapped_column(String(300),default='Unspecified'); url: Mapped[str]=mapped_column(String(1500),unique=True)
    description: Mapped[str]=mapped_column(Text,default=''); source: Mapped[str]=mapped_column(String(80),default='manual')
    source_id: Mapped[str|None]=mapped_column(String(300),nullable=True); salary_min: Mapped[float|None]=mapped_column(Float,nullable=True)
    salary_max: Mapped[float|None]=mapped_column(Float,nullable=True); currency: Mapped[str]=mapped_column(String(8),default='INR')
    status: Mapped[str]=mapped_column(String(40),default='new'); score: Mapped[float]=mapped_column(Float,default=0)
    first_seen: Mapped[datetime]=mapped_column(DateTime(timezone=True),default=now); last_seen: Mapped[datetime]=mapped_column(DateTime(timezone=True),default=now)
    closed: Mapped[bool]=mapped_column(Boolean,default=False)
    published: Mapped[str|None]=mapped_column(String(80),nullable=True)
    verified_at: Mapped[datetime|None]=mapped_column(DateTime(timezone=True),nullable=True)
    search_family: Mapped[str]=mapped_column(String(80),default='',server_default='')

class SourceRun(Base):
    __tablename__='source_runs'
    id: Mapped[int]=mapped_column(primary_key=True); source: Mapped[str]=mapped_column(String(80)); board: Mapped[str]=mapped_column(String(300),default='')
    attempted: Mapped[datetime]=mapped_column(DateTime(timezone=True),default=now); succeeded: Mapped[bool]=mapped_column(Boolean,default=False)
    complete: Mapped[bool]=mapped_column(Boolean,default=False); count: Mapped[int]=mapped_column(Integer,default=0); error: Mapped[str]=mapped_column(Text,default='')

class Resume(Base):
    __tablename__='resumes'
    id: Mapped[int]=mapped_column(primary_key=True); filename: Mapped[str]=mapped_column(String(300)); path: Mapped[str]=mapped_column(String(1200))
    extracted_text: Mapped[str]=mapped_column(Text,default=''); uploaded: Mapped[datetime]=mapped_column(DateTime(timezone=True),default=now); is_master: Mapped[bool]=mapped_column(Boolean,default=True)

class Application(Base):
    __tablename__='applications'
    id: Mapped[int]=mapped_column(primary_key=True); job_id: Mapped[int]=mapped_column(ForeignKey('jobs.id')); status: Mapped[str]=mapped_column(String(50),default='shortlisted')
    resume_path: Mapped[str]=mapped_column(String(1200),default=''); cover_letter: Mapped[str]=mapped_column(Text,default=''); submitted_at: Mapped[datetime|None]=mapped_column(DateTime(timezone=True),nullable=True)
    updated: Mapped[datetime]=mapped_column(DateTime(timezone=True),default=now,onupdate=now)

class Timeline(Base):
    __tablename__='timeline'
    id: Mapped[int]=mapped_column(primary_key=True); application_id: Mapped[int]=mapped_column(ForeignKey('applications.id')); event: Mapped[str]=mapped_column(String(120)); note: Mapped[str]=mapped_column(Text,default=''); at: Mapped[datetime]=mapped_column(DateTime(timezone=True),default=now)

class Contact(Base):
    __tablename__='contacts'
    id: Mapped[int]=mapped_column(primary_key=True); job_id: Mapped[int|None]=mapped_column(ForeignKey('jobs.id'),nullable=True); name: Mapped[str]=mapped_column(String(200),default=''); company: Mapped[str]=mapped_column(String(200),default='')
    profile_url: Mapped[str]=mapped_column(String(1200),default=''); source: Mapped[str]=mapped_column(String(500),default=''); target_role: Mapped[str]=mapped_column(String(300),default='')
    draft: Mapped[str]=mapped_column(Text,default=''); approval: Mapped[str]=mapped_column(String(40),default='draft'); follow_up: Mapped[str]=mapped_column(String(40),default='')

class Tailored(Base):
    __tablename__='tailored'
    id: Mapped[int]=mapped_column(primary_key=True); job_id: Mapped[int]=mapped_column(ForeignKey('jobs.id')); resume_path: Mapped[str]=mapped_column(String(1200),default='')
    cover_letter: Mapped[str]=mapped_column(Text,default=''); report: Mapped[str]=mapped_column(Text,default=''); created: Mapped[datetime]=mapped_column(DateTime(timezone=True),default=now)


class Company(Base):
    __tablename__ = 'company_registry'
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(300))
    seed_url: Mapped[str] = mapped_column(String(1500), unique=True)
    career_url: Mapped[str] = mapped_column(String(1500), default='')
    platform: Mapped[str] = mapped_column(String(80), default='')
    board: Mapped[str] = mapped_column(String(300), default='')
    status: Mapped[str] = mapped_column(String(500), default='Awaiting verification')
    checked: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Posting(Base):
    __tablename__ = 'job_observations'
    source: Mapped[str] = mapped_column(String(80), primary_key=True)
    board: Mapped[str] = mapped_column(String(300), primary_key=True)
    key: Mapped[str] = mapped_column(String(1500), primary_key=True)
    url: Mapped[str] = mapped_column(String(1500))
    job_id: Mapped[int] = mapped_column(ForeignKey('jobs.id'), index=True)
    active: Mapped[bool] = mapped_column(Boolean, default=True)


class IndexState(Base):
    __tablename__ = 'index_state'
    key: Mapped[str] = mapped_column(String(80), primary_key=True)
    value: Mapped[str] = mapped_column(String(300))


class ApplyLink(Base):
    __tablename__ = 'apply_links'
    job_id: Mapped[int] = mapped_column(ForeignKey('jobs.id'), primary_key=True)
    url: Mapped[str] = mapped_column(String(1500))


class PostingExpiry(Base):
    __tablename__ = 'posting_expiry'
    source: Mapped[str] = mapped_column(String(80), primary_key=True)
    board: Mapped[str] = mapped_column(String(300), primary_key=True)
    key: Mapped[str] = mapped_column(String(1500), primary_key=True)
    expires: Mapped[datetime] = mapped_column(DateTime(timezone=True))

class HiringPost(Base):
    __tablename__='hiring_posts'
    key: Mapped[str]=mapped_column(String(64),primary_key=True)
    url: Mapped[str]=mapped_column(Text,default='')
    source: Mapped[str]=mapped_column(String(80))
    author: Mapped[str]=mapped_column(String(300),default='')
    content: Mapped[str]=mapped_column(Text)
    fields: Mapped[str]=mapped_column(Text)
    posted: Mapped[str]=mapped_column(String(100),default='')
    first_seen: Mapped[datetime]=mapped_column(DateTime(timezone=True),default=now)

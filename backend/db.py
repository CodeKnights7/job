import os
from pathlib import Path
from dotenv import load_dotenv
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from .models import Base

load_dotenv()
URL=os.getenv('DATABASE_URL','sqlite:///./data/career_compass.db')
if URL.startswith('postgresql://'):
    URL=URL.replace('postgresql://','postgresql+psycopg://',1)
if URL.startswith('sqlite'):
    Path('./data').mkdir(exist_ok=True)
engine=create_engine(URL,connect_args={'check_same_thread':False,'timeout':60} if URL.startswith('sqlite') else {},pool_pre_ping=True)
Session=sessionmaker(engine,expire_on_commit=False)
def init_db():
    if engine.dialect.name=='sqlite':
        with engine.connect() as connection:
            connection.exec_driver_sql('PRAGMA journal_mode=WAL')
    Base.metadata.create_all(engine)
    if engine.dialect.name=='sqlite':
        with engine.begin() as connection:
            columns = connection.exec_driver_sql('PRAGMA table_info(jobs)').all()
            names={column.name for column in columns}
            if 'published' not in names: connection.exec_driver_sql('ALTER TABLE jobs ADD COLUMN published VARCHAR(80)')
            if 'verified_at' not in names: connection.exec_driver_sql('ALTER TABLE jobs ADD COLUMN verified_at DATETIME')
            if 'search_family' not in {column.name for column in columns}:
                connection.exec_driver_sql("ALTER TABLE jobs ADD COLUMN search_family VARCHAR(80) NOT NULL DEFAULT ''")
            connection.exec_driver_sql('CREATE INDEX IF NOT EXISTS ix_jobs_family ON jobs(search_family,closed,score DESC)')
            connection.exec_driver_sql('CREATE INDEX IF NOT EXISTS ix_jobs_open_score ON jobs(closed,score DESC,first_seen DESC)')
            connection.exec_driver_sql('CREATE INDEX IF NOT EXISTS ix_source_runs_board ON source_runs(source,board,attempted DESC)')
            connection.exec_driver_sql('CREATE INDEX IF NOT EXISTS ix_tailored_job ON tailored(job_id,id DESC)')

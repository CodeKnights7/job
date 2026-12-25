"""Copy a local SQLite workspace and its résumé files to PostgreSQL and Blob Storage.

Stop the app first. The PostgreSQL target must be empty. Blob uploads use stable
keys, so rerunning after a failed database copy is safe for the copied files.
"""
import argparse
import os
from pathlib import Path


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--env-file',required=True,help='Untracked file with DATABASE_URL and Azure Blob settings')
    parser.add_argument('--source-db',default='sqlite:///./data/career_compass.db')
    args=parser.parse_args()
    env_file=Path(args.env_file)
    if not env_file.is_file(): raise SystemExit(f'Environment file not found: {env_file}')

    from dotenv import load_dotenv
    load_dotenv(env_file,override=True)
    from sqlalchemy import create_engine,select,func,text
    from sqlalchemy.engine import make_url
    from .models import Base,Resume,Tailored,Application
    from .storage import FileStore

    target_url=make_url(os.environ.get('DATABASE_URL',''))
    if target_url.get_backend_name()!='postgresql': raise SystemExit('DATABASE_URL must point to PostgreSQL')
    store=FileStore()
    if not store.blob_enabled: raise SystemExit('AZURE_STORAGE_CONNECTION_STRING is required')
    source=create_engine(args.source_db,connect_args={'check_same_thread':False,'timeout':60})
    target=create_engine(target_url,pool_pre_ping=True)
    if source.dialect.name!='sqlite': raise SystemExit('--source-db must be a SQLite URL')
    Base.metadata.create_all(target)
    with target.connect() as conn:
        occupied=[table.name for table in Base.metadata.sorted_tables
                  if conn.execute(select(func.count()).select_from(table)).scalar_one()]
    if occupied: raise RuntimeError('Target database is not empty; refusing to merge tables: '+', '.join(occupied))

    file_map={}
    def copy_file(old_ref,key,local_root):
        if not old_ref: return old_ref
        if old_ref.startswith('blob://'): return old_ref
        path=Path(old_ref)
        if not path.is_file(): raise FileNotFoundError(f'Referenced local file is missing: {old_ref}')
        reference=store.save_bytes(key,path.read_bytes(),local_root)
        file_map[old_ref]=reference
        return reference

    try:
        with source.connect() as src:
            for row in src.execute(select(Resume.__table__)).mappings():
                copy_file(row['path'],f'migrated/masters/{row["id"]}_{Path(row["filename"]).name}',Path('data/uploads'))
            for row in src.execute(select(Tailored.__table__)).mappings():
                old_pdf=row['resume_path']
                if not old_pdf: continue
                pdf=Path(old_pdf)
                new_pdf=copy_file(old_pdf,f'migrated/tailored/{row["job_id"]}/{row["id"]}_resume{pdf.suffix or ".pdf"}',Path('data/uploads'))
                old_docx=str(pdf.with_suffix('.docx'))
                copy_file(old_docx,f'migrated/tailored/{row["job_id"]}/{row["id"]}_resume.docx',Path('data/uploads'))
                file_map[old_pdf]=new_pdf

            with target.begin() as dest:
                for table in Base.metadata.sorted_tables:
                    batch=[]
                    for row in src.execute(select(table)).mappings():
                        item=dict(row)
                        if table.name=='resumes': item['path']=file_map[item['path']]
                        elif table.name=='tailored': item['resume_path']=file_map.get(item['resume_path'],item['resume_path'])
                        elif table.name=='applications' and item['resume_path']:
                            item['resume_path']=file_map.get(item['resume_path'],item['resume_path'])
                        batch.append(item)
                        if len(batch)>=500:
                            dest.execute(table.insert(),batch); batch.clear()
                    if batch: dest.execute(table.insert(),batch)
                if dest.dialect.name=='postgresql':
                    for table in Base.metadata.sorted_tables:
                        if 'id' not in table.c: continue
                        sequence=dest.execute(text('SELECT pg_get_serial_sequence(:table_name, :column_name)'),
                                              {'table_name':table.name,'column_name':'id'}).scalar()
                        maximum=dest.execute(select(func.max(table.c.id))).scalar()
                        if sequence and maximum is not None:
                            dest.execute(text('SELECT setval(CAST(:sequence_name AS regclass), :value, true)'),
                                         {'sequence_name':sequence,'value':maximum})
        print(f'Migrated {len(file_map)} résumé and tailored document references and all database tables.')
        print('Verify the production API and Blob objects before retiring the local copy.')
    finally:
        source.dispose(); target.dispose()


if __name__=='__main__':
    main()

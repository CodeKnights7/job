import os
import asyncio
import tempfile
import unittest
import time
from pathlib import Path
from unittest.mock import patch
from types import SimpleNamespace

import jwt
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from sqlalchemy import create_mock_engine
from sqlalchemy.orm import Session
import backend.security as security
from backend.security import auth_configured, validate_production_settings
from backend.storage import FileStore
from backend.security import EntraAuthenticationMiddleware
from backend.social import dialect_insert
from backend.models import HiringPost


class ProductionConfigurationTests(unittest.TestCase):
    def test_production_fails_closed_without_identity_database_and_blob(self):
        with patch.dict(os.environ,{'APP_ENV':'production'},clear=True):
            with self.assertRaisesRegex(RuntimeError,'Production configuration is incomplete'):
                validate_production_settings()

    def test_production_accepts_complete_secure_configuration(self):
        values={
            'APP_ENV':'production','ENTRA_TENANT_ID':'tenant-id','ENTRA_API_CLIENT_ID':'api-client',
            'ENTRA_ALLOWED_CLIENT_ID':'spa-client','ENTRA_ALLOWED_USER_IDS':'user-object-id',
            'CORS_ORIGINS':'https://example.azurestaticapps.net',
            'DATABASE_URL':'postgresql+psycopg://user:password@db.example/app',
            'AZURE_STORAGE_CONNECTION_STRING':'UseDevelopmentStorage=false;example',
            'AZURE_STORAGE_CONTAINER':'career-compass','ENABLE_SCHEDULER':'true'
        }
        with patch.dict(os.environ,values,clear=True):
            self.assertTrue(auth_configured())
            validate_production_settings()

    def test_local_file_store_round_trips_without_external_storage(self):
        with tempfile.TemporaryDirectory() as folder,patch.dict(os.environ,{'AZURE_STORAGE_CONNECTION_STRING':''}):
            store=FileStore()
            reference=store.save_bytes('masters/test.docx',b'resume bytes',Path(folder))
            self.assertTrue(store.exists(reference))
            self.assertEqual(store.read_bytes(reference),b'resume bytes')
            self.assertTrue(store.sibling(reference,'.pdf').endswith('test.pdf'))

    def test_entra_token_requires_expected_tenant_client_user_and_scope(self):
        private=rsa.generate_private_key(public_exponent=65537,key_size=2048)
        private_bytes=private.private_bytes(serialization.Encoding.PEM,serialization.PrivateFormat.PKCS8,serialization.NoEncryption())
        public=private.public_key()
        class FakeJwks:
            def get_signing_key_from_jwt(self,token): return SimpleNamespace(key=public)
        values={'ENTRA_TENANT_ID':'tenant-id','ENTRA_API_CLIENT_ID':'api-client',
                'ENTRA_ALLOWED_CLIENT_ID':'spa-client','ENTRA_ALLOWED_USER_IDS':'user-object-id',
                'ENTRA_REQUIRED_SCOPE':'access_as_user'}
        now=int(time.time())
        claims={'aud':'api-client','iss':'https://login.microsoftonline.com/tenant-id/v2.0',
                'tid':'tenant-id','azp':'spa-client','oid':'user-object-id','scp':'access_as_user',
                'iat':now-5,'exp':now+300}
        token=jwt.encode(claims,private_bytes,algorithm='RS256',headers={'kid':'test-key'})
        with patch.dict(os.environ,values,clear=True),patch.object(security,'jwks_client',return_value=FakeJwks()):
            self.assertEqual(security.decode_access_token(token)['oid'],'user-object-id')
            blocked=jwt.encode({**claims,'oid':'another-user'},private_bytes,algorithm='RS256',headers={'kid':'test-key'})
            with self.assertRaises(jwt.InvalidTokenError): security.decode_access_token(blocked)

    def test_api_auth_middleware_rejects_missing_bearer(self):
        middleware=EntraAuthenticationMiddleware(lambda scope,receive,send:None)
        middleware.enabled=True
        request=SimpleNamespace(url=SimpleNamespace(path='/api/private'),headers={})
        async def next_handler(_request): raise AssertionError('Unauthenticated request reached the API')
        response=asyncio.run(middleware.dispatch(request,next_handler))
        self.assertEqual(response.status_code,401)

    def test_social_upsert_uses_postgresql_dialect(self):
        engine=create_mock_engine('postgresql+psycopg://',lambda *args,**kwargs:None)
        with Session(engine) as db:
            stmt=dialect_insert(db,HiringPost).values(key='k',source='Pasted post',content='text',fields='{}')
            sql=str(stmt.on_conflict_do_nothing(index_elements=['key']).compile(dialect=engine.dialect))
            self.assertIn('ON CONFLICT (key) DO NOTHING',sql)


if __name__=='__main__':
    unittest.main()

"""Microsoft Entra access-token validation for the private application API."""
import os
from functools import lru_cache

import jwt
from fastapi import Request
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import JSONResponse


def auth_configured():
    return all(os.getenv(key) for key in ('ENTRA_TENANT_ID','ENTRA_API_CLIENT_ID','ENTRA_ALLOWED_CLIENT_ID','ENTRA_ALLOWED_USER_IDS'))


def validate_production_settings():
    if os.getenv('APP_ENV','development').casefold() != 'production':
        return
    missing=[]
    if not auth_configured(): missing.extend(['ENTRA_TENANT_ID','ENTRA_API_CLIENT_ID','ENTRA_ALLOWED_CLIENT_ID','ENTRA_ALLOWED_USER_IDS'])
    if not os.getenv('CORS_ORIGINS'): missing.append('CORS_ORIGINS')
    elif any(not origin.strip().startswith('https://') for origin in os.getenv('CORS_ORIGINS','').split(',')):
        missing.append('CORS_ORIGINS (HTTPS origins only)')
    if not os.getenv('DATABASE_URL','').startswith(('postgresql://','postgresql+psycopg://')): missing.append('DATABASE_URL (PostgreSQL)')
    if not os.getenv('AZURE_STORAGE_CONNECTION_STRING'): missing.append('AZURE_STORAGE_CONNECTION_STRING')
    if not os.getenv('AZURE_STORAGE_CONTAINER'): missing.append('AZURE_STORAGE_CONTAINER')
    if 'ENABLE_SCHEDULER' not in os.environ: missing.append('ENABLE_SCHEDULER')
    if missing:
        raise RuntimeError('Production configuration is incomplete: '+', '.join(missing))


@lru_cache(maxsize=8)
def jwks_client(tenant_id):
    return jwt.PyJWKClient(f'https://login.microsoftonline.com/{tenant_id}/discovery/v2.0/keys',cache_keys=True)


def decode_access_token(token):
    tenant=os.environ['ENTRA_TENANT_ID']
    audience=os.environ['ENTRA_API_CLIENT_ID']
    allowed_client=os.environ['ENTRA_ALLOWED_CLIENT_ID']
    allowed_users={item.strip() for item in os.environ['ENTRA_ALLOWED_USER_IDS'].split(',') if item.strip()}
    signing_key=jwks_client(tenant).get_signing_key_from_jwt(token).key
    claims=jwt.decode(token,signing_key,algorithms=['RS256'],audience=audience,
                      issuer=f'https://login.microsoftonline.com/{tenant}/v2.0',
                      options={'require':['exp','iat','iss','aud','tid']})
    scopes=set((claims.get('scp') or '').split())
    required_scope=os.getenv('ENTRA_REQUIRED_SCOPE','access_as_user')
    if (claims.get('tid')!=tenant or claims.get('azp')!=allowed_client or
        claims.get('oid') not in allowed_users or required_scope not in scopes):
        raise jwt.InvalidTokenError('Token is not authorized for this application')
    return claims


class EntraAuthenticationMiddleware(BaseHTTPMiddleware):
    def __init__(self,app):
        super().__init__(app)
        self.enabled=auth_configured()

    async def dispatch(self,request:Request,call_next):
        path=request.url.path
        if not path.startswith('/api/') or not self.enabled:
            return await call_next(request)
        header=request.headers.get('authorization','')
        if not header.startswith('Bearer '):
            response=JSONResponse({'detail':'Sign in with your work or school account.'},status_code=401)
            response.headers['Cache-Control']='no-store'
            return response
        try:
            import asyncio
            await asyncio.to_thread(decode_access_token,header[7:].strip())
        except (jwt.PyJWTError,jwt.PyJWKClientError,KeyError,ValueError,OSError):
            response=JSONResponse({'detail':'Your sign-in expired or is invalid. Sign in again.'},status_code=401)
            response.headers['Cache-Control']='no-store'
            return response
        response=await call_next(request)
        response.headers['Cache-Control']='no-store'
        return response


def require_auth_configuration():
    if os.getenv('APP_ENV','development').casefold()=='production' and not auth_configured():
        raise HTTPException(503,'Production authentication is not configured')

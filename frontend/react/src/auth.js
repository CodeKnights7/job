import {PublicClientApplication} from '@azure/msal-browser';

const tenant=import.meta.env.VITE_ENTRA_TENANT_ID||'';
const clientId=import.meta.env.VITE_ENTRA_CLIENT_ID||'';
const apiScope=import.meta.env.VITE_ENTRA_API_SCOPE||'';
export const authConfigured=Boolean(tenant&&clientId&&apiScope);

const client=authConfigured?new PublicClientApplication({
  auth:{clientId,authority:`https://login.microsoftonline.com/${tenant}`,redirectUri:window.location.origin},
  cache:{cacheLocation:'sessionStorage'}
}):null;
let ready;

export async function initializeAuth(){
  if(!authConfigured)return false;
  ready??=client.initialize().then(async()=>{
    const result=await client.handleRedirectPromise();
    const account=result?.account||client.getActiveAccount()||client.getAllAccounts()[0]||null;
    if(account)client.setActiveAccount(account);
    return Boolean(account);
  });
  return ready;
}

export async function signIn(){
  await initializeAuth();
  const result=await client.loginPopup({scopes:[apiScope]});
  client.setActiveAccount(result.account);
  return result.account;
}

export async function signOut(){
  await initializeAuth();
  await client.logoutPopup({account:client.getActiveAccount(),postLogoutRedirectUri:window.location.origin});
}

export async function getApiToken(){
  if(!authConfigured)return '';
  await initializeAuth();
  const account=client.getActiveAccount()||client.getAllAccounts()[0];
  if(!account)throw new Error('Sign in to access your private job data.');
  try{
    const result=await client.acquireTokenSilent({scopes:[apiScope],account});
    return result.accessToken;
  }catch{
    throw new Error('Your sign-in needs attention. Select Sign in again to continue.');
  }
}

# Career Compass

This upgrade runs in the existing FastAPI, SQLite and React workspace. Discover jobs, open **Review application pack**, and inspect the résumé, cover letter, application answers, achievements, work links, recruiter draft and missing qualifications. The tracker retains manual control of submission, interview stages and outcomes.

## Windows 11 setup

Extract the standalone deployment ZIP to a folder such as `C:\Jobagent` on a new machine. For an existing installation, keep its local .env and data directory. The deployment ZIP includes the built web app, source, tests and configuration template.

```powershell
Set-Location C:\Jobagent
if (!(Test-Path .\.venv\Scripts\python.exe)) { py -3.12 -m venv .venv }
& .\.venv\Scripts\python.exe -m pip install -r requirements.txt
if (!(Test-Path .env)) { Copy-Item .env.example .env }
Push-Location frontend
npm ci
npm run build
Pop-Location
& .\.venv\Scripts\python.exe -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

Install Python 3.12 and Node.js 22.12 or newer if the commands are missing. The production server serves the built React app at [localhost](http://127.0.0.1:8000). For frontend development, leave the backend running and use a second PowerShell window.

```powershell
Set-Location C:\Jobagent\frontend
npm run dev -- --host 127.0.0.1
```

Vite proxies API requests to port 8000. For a separately hosted frontend, configure `VITE_API_BASE` before building. LibreOffice is optional for converting a master-layout DOCX to PDF. The single-column export works with the Python dependencies alone.

## Private deployment with Docker Compose

In the extracted project root, use these PowerShell commands on a machine with Docker Compose and internet access to install dependencies. The named volume retains the database, résumés and application packs across restarts.

```powershell
if (!(Test-Path .env)) { Copy-Item .env.example .env }
docker compose up -d --build
docker compose logs --tail 50
Invoke-RestMethod http://127.0.0.1:8000/health
```

Open the app locally on port 8000. The compose port binds to loopback. For remote access, place an authenticated HTTPS gateway or SSH tunnel in front of the private service. The container starts with a fresh data volume. Keep the Windows workspace when using its existing history and absolute document paths.

## Existing database and files

The startup migration creates the company registry, per-board posting observations, application links, expiry records, score-index state and lookup indexes. It reuses existing job, master résumé, tracker, timeline, contact and tailored-document tables. Scores are rebuilt when the active master or scoring version changes. Repeated startup is safe. Existing stored paths point to the local uploads directory, so retain that directory alongside SQLite.

To back up a separate installation before upgrading, stop its backend, then run the following in the project root.

```powershell
$backup = Join-Path $PWD ('data-backup-' + (Get-Date -Format yyyyMMdd-HHmmss))
Copy-Item -LiteralPath .\data -Destination $backup -Recurse
```

Restart the backend to apply the migration. A fresh installation can upload its first master under **Career profile**. Uploading another document creates a new master file and recalculates matches. Choose a PDF with selectable text or a DOCX. Review the extracted text for reading-order issues with multi-column masters.

## Fetch cycles and source coverage

The scheduler runs at **08:00 and 20:00 Asia/Kolkata** while the backend is running and Windows is awake. Run a single backend worker against this SQLite workspace. **Sources & settings** shows the next scheduled refresh, latest successful checks, current phase and recent source errors. The dashboard polls for changes every 30 seconds. **Refresh now** runs the same cycle. A complete authoritative board can close absent postings. Failed and bounded feeds retain earlier observations. An explicit posting expiry can close a job from a partial feed.

**Company discovery** starts with the companies in `backend/company_seeds.tsv`. It follows public career links, detects hosted ATS links, and reads public JobPosting metadata or identifiable role links. Boards observed in collected listings and identifiable employer links from Hacker News hiring posts can add companies on later cycles. You can also enter an official company website. Restricted pages and pages requiring a JavaScript search may provide only a link for manual review. Company details show the check result and any detected platform or board.

The **Company** dropdown opens an individual employer. **All company career pages** combines direct boards. Use **AI career** to select from nine target families and **Next** to browse pages of 25. The employer view shows all target roles that pass explicit eligibility rules. **My résumé matches** adds the score threshold. A generic software title requires evidence of AI engineering duties in its description. Click the title to open the complete pack and inspect the exact job text used. A title-only alert is labelled and can be enriched by importing its URL with the full description.

Accenture India publishes an ID-based sitemap. Each run checks a rotating batch and revisits identified AI postings. Supported Workday tenants advertise sitemaps in robots.txt. The adapter checks title-bearing role URLs, reads public posting details in batches and resumes with a saved cursor. Source history identifies partial checks and unavailable employer pages. [Accenture India job sitemap](https://www.accenture.com/in-en/jobpostings-sitemap.xml)

LinkedIn, Indeed, Naukri, Foundit, Instahyre, Hirist, Cutshort, Wellfound and Glassdoor support direct-link alert import and manual entry. The old portal selector only labelled manually supplied rows. It had no portal-fetch adapter or email parser. The upgraded import extracts supported direct posting links from multipart HTML or text alerts. Choose **Saved imports** to review records even before adding missing job details. Tracking-only links can be imported manually after you open the posting and copy its URL. [LinkedIn alerts](https://www.linkedin.com/help/linkedin/answer/a511279/job-alerts-on-linkedin), [Indeed alerts](https://www.indeed.com/help/job-seekers/articles/204488890-starting-stopping-and-managing-job-alerts?co=US&hl=en), [Naukri alerts](https://www.naukri.com/free-job-alerts)

### Configuration

Edit the backend `.env` and restart. Keep the local API bound to loopback when working with personal data. The application has no built-in account authentication.

| Variable | Purpose |
|---|---|
| `GROQ_API_KEY`, `GROQ_MODEL` | Optional server-side skill ordering. The request contains job text and matched skill names. The app validates returned names against the local evidence list. |
| `COMPANY_BOARDS` | Optional JSON list with `source`, `board` and optional `company`. Empty uses the built-in public boards. Discovered boards are added to the refresh plan. |
| `ENABLE_SCHEDULER` | Set to `true` for twice-daily refresh. |
| `ALERT_DIR` | Folder for exported .eml files. The default is `./data/alerts`. Successful files are keyed by content hash. |
| `ALERT_IMAP_HOST`, `ALERT_IMAP_USER`, `ALERT_IMAP_PASSWORD`, `ALERT_IMAP_FOLDER` | Optional TLS IMAP connection to a dedicated alert folder. Use an account credential supported by your provider. The importer opens the folder read-only, reads new messages, and checkpoints each processed UID. Providers requiring OAuth-only access can use .eml import. |
| `LINKEDIN_FEED_URL`, `NAUKRI_FEED_URL` | Optional RSS/Atom URLs from a publisher authorized to supply the respective portal's postings. The importer reads same-host next pages and accepts direct portal posting links. |
| `DATABASE_URL`, `UPLOAD_DIR` | Existing SQLite and upload locations. |

Create official job alerts for the roles and locations you want. Deliver them to the configured IMAP folder or export messages into `ALERT_DIR`. In **Sources & settings**, use **Sync portal jobs now** to import them immediately. Source labels distinguish email and publisher-feed records. Availability depends on what your alerts or feed contain.

### Matching and tailoring

India salary inputs use **LPA**. Other manual salary inputs use annual local-currency units. Disclosed India caps at or below ₹15 LPA are excluded. Undisclosed pay remains unverified. Dated employment evidence, skill overlap, role family, seniority and explicit work restrictions contribute to review. International listings without clear mobility information are labelled for verification. A match score is an internal ranking estimate. The portal determines its own parsing and hiring requirements.

Matching jobs score at least 50. The automatic preparation threshold is 65 and requires an open job, matching résumé evidence, job text and a recognized India, worldwide or mobility signal. Scheduled generation uses local ranking and leaves application tracking to the user. On-demand preparation can use Groq. The single-column format prioritizes supported skills and reorders identifiable skills categories and complete achievement bullets within their original role or project while retaining the extracted master text. **Use master layout** attempts the original format and reports any fallback. Each version stores files on disk and paths in SQLite.

**Open application page** opens the supplied application link or source listing. Copy fields, answers and links from the pack. Submit on the employer site after reviewing its requirements, then explicitly confirm the submitted status in the tracker. The existing profile tools, contacts, interview questions, daily plan, analytics and PWA routes remain available.

## Verification

```powershell
Set-Location C:\Jobagent
& .\.venv\Scripts\python.exe -m unittest discover -s backend/tests
& .\.venv\Scripts\python.exe -m backend.check_source all
& .\.venv\Scripts\python.exe -m backend.check_source company "Freshworks"
& .\.venv\Scripts\python.exe -m backend.check_source company "Accenture"
& .\.venv\Scripts\python.exe -m backend.check_source workday postman.wd108.myworkdayjobs.com
Invoke-RestMethod http://127.0.0.1:8000/api/settings
Invoke-RestMethod http://127.0.0.1:8000/api/sources/history
```

For per-adapter commands, current per-company results and validation scope, see [the source report](SOURCE_STATUS.md). Live checks consume source requests. Respect provider refresh intervals, especially Remotive's six-hour interval.

## Azure production deployment

This project now has a production backend path: Microsoft Entra access-token validation, PostgreSQL support, private Azure Blob file storage, exact CORS origins, and production startup checks. The backend refuses to start in `APP_ENV=production` if identity, PostgreSQL, Blob Storage, HTTPS CORS origins, or an explicit scheduler choice is missing. Local development stays on SQLite and local files.

### 1. Create the Static Web App and note its URL

Create an Azure Static Web App connected to this GitHub repository and `main`. Use app location `frontend`, leave API location blank, and set output location `dist`. The checked-in workflow is `.github/workflows/azure-static-web-apps-green-sky-0d233af10.yml`; its `VITE_*` values are build-time public configuration. Azure's build settings describe these path values in the [Static Web Apps build guide](https://learn.microsoft.com/en-us/azure/static-web-apps/build-configuration?tabs=github-actions).

Copy the generated HTTPS hostname, for example `https://<name>.azurestaticapps.net`. Add your custom domain later through **Settings → Custom domains** and include both origins in `CORS_ORIGINS` and the Entra SPA redirect URIs. Azure can issue HTTPS certificates for the generated and supported custom domains. [Custom-domain setup](https://learn.microsoft.com/en-us/azure/static-web-apps/custom-domain).

### 2. Configure Microsoft Entra authentication

Create one app registration for the API and one for the React single-page app:

1. In the API registration, expose a delegated scope named `access_as_user`.
2. In the SPA registration, add the Static Web Apps HTTPS URL as a **Single-page application** redirect URI, then add permission to the API scope and grant consent.
3. Record the tenant ID, API application/client ID, SPA application/client ID, and the allowed user's Entra object ID.
4. Configure the API registration to issue v2 access tokens; add the SPA client to the API's authorized client applications if your tenant requires it.

Set these values in the backend environment: `ENTRA_TENANT_ID`, `ENTRA_API_CLIENT_ID`, `ENTRA_ALLOWED_CLIENT_ID` (the SPA client ID), `ENTRA_ALLOWED_USER_IDS` (comma-separated object IDs), and `ENTRA_REQUIRED_SCOPE=access_as_user`. The backend checks signature, tenant, issuer, API audience, calling SPA, scope, and allowed user object ID. The frontend signs in with MSAL and sends the bearer token on API calls.

### 3. Provision persistent data services

Create an Azure Database for PostgreSQL database and a private Azure Storage blob container. The connection string and database URL must be supplied as Container App secrets or Key Vault references, not in Git or the frontend. Set:

| Backend setting | Value |
| --- | --- |
| `APP_ENV` | `production` |
| `DATABASE_URL` | `postgresql+psycopg://...` for the private PostgreSQL database |
| `AZURE_STORAGE_CONNECTION_STRING` | Secret for the storage account |
| `AZURE_STORAGE_CONTAINER` | The private blob container name |
| `CORS_ORIGINS` | Comma-separated exact HTTPS origins for the SWA hostname and custom domain |
| `ENABLE_SCHEDULER` | `true` for the built-in 08:00 and 20:00 IST refresh, or `false` if you run it elsewhere |
| `GROQ_API_KEY` | A newly rotated Groq key, stored as a backend secret; blank uses the local parser |

To preserve the current local workspace, stop the app, create an untracked `data/azure-migration.env` with the target `DATABASE_URL`, `AZURE_STORAGE_CONNECTION_STRING`, and `AZURE_STORAGE_CONTAINER`, and run:

```powershell
& .\.venv\Scripts\python.exe -m backend.migrate_to_azure --env-file data/azure-migration.env
```

The migration copies every SQLite table plus all stored master résumé and tailored PDF/DOCX files. It refuses a nonempty PostgreSQL target. Keep the local `data` backup until production records and downloads are verified.

### 4. Deploy the FastAPI container

Deploy the repository's `Dockerfile` to Azure Container Apps. The image listens on port `8000`, exposes `/health` for liveness and `/ready` to check PostgreSQL and Blob Storage. Enable HTTPS ingress. When the built-in scheduler is enabled, keep the app at **one minimum and one maximum replica** and one Uvicorn worker; additional replicas would run duplicate refreshes. Container Apps supports HTTPS ingress and runtime secrets. [Container Apps overview](https://learn.microsoft.com/en-us/azure/container-apps/overview), [Container Apps secrets](https://learn.microsoft.com/en-us/azure/container-apps/manage-secrets).

After the API starts, verify `https://<api-host>/health`. Copy that API origin with no trailing slash.

### 5. Configure the Static Web Apps build

In GitHub **Settings → Secrets and variables → Actions**, add:

- Secret `AZURE_STATIC_WEB_APPS_API_TOKEN`: the deployment token for this Static Web App.
- Variables `VITE_API_BASE` (API HTTPS origin), `VITE_ENTRA_TENANT_ID`, `VITE_ENTRA_CLIENT_ID` (SPA client ID), and `VITE_ENTRA_API_SCOPE` (`api://<API-client-id>/access_as_user`).

Push to `main`. The workflow builds and deploys the UI with those public values; API credentials stay in Container Apps. Azure Static Web Apps can connect to separately hosted APIs, while its managed API is Azure Functions rather than this FastAPI service. [Static Web Apps API options](https://learn.microsoft.com/en-us/azure/static-web-apps/apis-overview).

### 6. Verify before using personal data

Open the production URL, sign in with the allowed Entra account, load jobs, upload the master résumé, generate and download a pack, update the tracker, and run a source refresh. Confirm PostgreSQL records and Blob objects persist after a new Container Apps revision. Enable PostgreSQL backups and Blob soft-delete/versioning before importing personal documents. Never put the Groq key or database/storage credentials in a `VITE_*` variable.

The manifest and service worker are included. On Android or iOS, open the deployed HTTPS site and choose **Install app / Add to Home Screen**.

## Social hiring posts

Personalized job views use a two-year experience ceiling. A posting with a clearly stated requirement above two years is retained for source history but removed from the personalized and company AI-role views. Listings with no stated experience remain visible as unverified. This prevents a strong title match from hiding a seniority mismatch, including Twilio's Forward Deployed Engineer posting.

The company registry is paginated in the UI and now includes 96 seeded employer entries, including Alibaba Group, ByteDance, Tencent, Huawei, Walmart Global Tech, Myntra, Meesho, Grab, Uber, Airbnb, Booking.com and major Indian technology employers. A seed is a monitoring target, not a claim that the employer exposes a public feed.

Wonderin.ai has no public job-feed integration configured in this workspace. Wonderin URLs can be imported through **Import job** with source `wonderin`, or pasted from an authorized alert. The app does not log in to Wonderin or scrape its private portal.

Open **Social hiring posts → Import LinkedIn posts** and paste a post with its author and original URL when available. For copied search results, separate posts with a line containing `Feed post`. Content pasted without a URL stays unattributed to any specific permalink. A URL alone creates a bookmark. Paste its text to analyze it. **Imported leads** includes excluded and incomplete announcements. **Matches** uses the active master résumé, experience evidence, geography and India salary floor. An undisclosed requirement remains unknown.

**Discover jobs → Personalized across all channels** combines qualifying announcements and existing vacancies. Exact employer posting links reuse the vacancy and its tracker record. A title/company/location match is a candidate for manual verification. A pack prepared from an unverified announcement uses the supplied text and is tracked as a draft outside the active vacancy index. PDF, DOCX, cover letter and recruiter drafts use the existing review flow.

The 08:00 and 20:00 IST refresh also processes public HN hiring records, optional publisher RSS/Atom feeds, indexed hiring queries and known employer posting links. In the backend environment set `HIRING_RSS_URLS` to comma-separated permitted feed URLs. For automated indexed search, set `BRAVE_SEARCH_API_KEY` with a search plan permitting storage of excerpts. `HIRING_ROLES` and `HIRING_PHRASES` accept comma-separated terms. A browser search link works without a search key. The backend never visits a LinkedIn post, profile or activity feed. Search excerpts and incoming alerts cover only what their publishers provide. [Brave Search API](https://api-dashboard.search.brave.com/documentation/services/web-search)

Groq receives the imported excerpt server-side for classification and extraction. Extracted fields must occur in the input. A local parser handles missing credentials and service failures. Exact publication dates and publisher timestamps are retained when supplied. Relative labels in copied posts remain in the text. Only confirmed timestamps qualify for the last-24-hours filter.

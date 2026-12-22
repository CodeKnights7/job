# Source verification and changed files

## Hiring discovery expansion on 16 December 2026

| Channel | Implementation and observed coverage |
|---|---|
| Indexed LinkedIn posts and recruiter announcements | One actual indexed LinkedIn announcement was saved with author attribution. [Indexed hiring post](https://www.linkedin.com/posts/priyadharshini-b-b69ba1276_hiring-aiengineer-genai-activity-7493189027135934464-5lmp) Automated searches use a configured search API. The local installation has no search key. RSS/Atom and search response handling were tested with isolated transports. |
| LinkedIn Jobs, Indeed, Naukri, Wellfound, Foundit, Cutshort, Hirist, Instahyre | Existing direct-link alert and manual imports. LinkedIn and Naukri also support authorized publisher feeds. Automatic email requires a configured mailbox. |
| HN Who Is Hiring | Six previously collected HN job stories entered the social view. A separate live scan of the monthly Who Is Hiring thread imported three recruiter comments, with original HN links, authors and timestamps. |
| Y Combinator Work at a Startup | YC company vacancy pages are included in indexed vacancy queries. There is no direct full-board synchronization. [YC startup jobs](https://www.workatastartup.com/market) |
| Remote OK and Remotive | Existing public feed adapters and per-source status below. |
| Dice | Direct job-detail links from exported or IMAP alerts and manual import. No account-wide search integration was exercised. [Dice job alerts](https://www.dice.com/support/candidate-help/finding-a-job/job-alerts-and-setting-them-up.html) |
| Turing | Manual role and URL import. Automated discovery from Turing is unsupported. |
| Public employer newsletters and RSS | Publisher-authorized RSS/Atom endpoints, including newsletter feeds with job announcements. General newsletter email parsing is unsupported. No user-specific publisher feed was configured. |
| Individual employers and startups | Existing company registry, public ATS adapters and HN employer discovery. Exact links and recognized employer hosts support verification. Search-only employer hits remain leads until public vacancy evidence is available. |

The 14 supplied recruiter excerpts were tested in isolation. The local dashboard also holds their supplied announcement bodies and available job-card details. Apple and Scoutit passed the candidate filters. Neither supplied post included a definitive employer requisition URL. The Apple title/location has a potential employer listing. [Apple Hyderabad role](https://jobs.apple.com/en-in/details/200699236-1052/ai-ml-engineer?team=SFTWR)

The combined regression suite passed 38 tests. A supplied Scoutit announcement produced a résumé, cover letter, both download formats and a tracker entry in an isolated database. Edge exercised the social dashboard, imported-lead filters, paste form and unified results. No application was submitted. The original Simran Sharma, Rippling and Honeywell examples were unavailable.

## Workspace snapshot on 15 December 2026

The local workspace returned 961 open target-role records, including 611 with direct employer or ATS provenance. 698 scored at least 50 against the active master. The registry displayed 78 employers, of which 38 had target roles. These counts can change after any source check. Alerts and bounded feeds can retain a posting until a closure is observed.

The complete scheduled-workflow check prepared 207 new local packs with zero generation errors. Follow-up Workday checks ran independently. The Accenture India check read 68 structured postings from a sitemap containing 24,095 posting URLs. It resumes scanning across refreshes. Public Workday sitemaps yielded structured postings for Adobe, Intel, NVIDIA, Postman, PwC and Salesforce. [Accenture India sitemap](https://www.accenture.com/in-en/jobpostings-sitemap.xml), [Postman careers](https://www.postman.com/company/careers/open-positions/), [Postman sitemap declaration](https://postman.wd108.myworkdayjobs.com/robots.txt)

## Public boards and feeds

Run the listed arguments after `.\.venv\Scripts\python.exe -m backend.check_source` from the project root. Counts in this table are adapter rows in the last check, before eligibility and résumé scoring. A partial check retains other previously observed roles. Rate-limited sources may require waiting until their next scheduled refresh.

| Source | Board | Latest recorded check | Diagnostic arguments |
|---|---|---|---|
| accenture | india | 68 rows · partial | `accenture` |
| arbeitnow | public | Client error '429 Too Many Requests' for url 'https://www.arbeitnow.com/api/job-board-api?page=19' | `arbeitnow` |
| ashby | 9-mothers | robots.txt unavailable (HTTP 401) | `ashby 9-mothers` |
| ashby | Nango | robots.txt unavailable (HTTP 401) | `ashby Nango` |
| ashby | bild-ai | robots.txt unavailable (HTTP 401) | `ashby bild-ai` |
| ashby | openai | robots.txt unavailable (HTTP 401) | `ashby openai` |
| ashby | weave-os | robots.txt unavailable (HTTP 401) | `ashby weave-os` |
| ashby | zeit-ai | robots.txt unavailable (HTTP 401) | `ashby zeit-ai` |
| greenhouse | airtable | 11 rows · complete | `greenhouse airtable` |
| greenhouse | anthropic | 717 rows · complete | `greenhouse anthropic` |
| greenhouse | asana | 120 rows · complete | `greenhouse asana` |
| greenhouse | braze | 403 rows · complete | `greenhouse braze` |
| greenhouse | capco | 687 rows · complete | `greenhouse capco` |
| greenhouse | cloudflare | 556 rows · complete | `greenhouse cloudflare` |
| greenhouse | coinbase | 228 rows · complete | `greenhouse coinbase` |
| greenhouse | databricks | 792 rows · complete | `greenhouse databricks` |
| greenhouse | discord | 27 rows · complete | `greenhouse discord` |
| greenhouse | doordashusa | 396 rows · complete | `greenhouse doordashusa` |
| greenhouse | encora10 | 271 rows · complete | `greenhouse encora10` |
| greenhouse | figma | 154 rows · complete | `greenhouse figma` |
| greenhouse | gitlab | 232 rows · complete | `greenhouse gitlab` |
| greenhouse | instacart | 103 rows · complete | `greenhouse instacart` |
| greenhouse | intersystems | 78 rows · complete | `greenhouse intersystems` |
| greenhouse | launchdarkly | 30 rows · complete | `greenhouse launchdarkly` |
| greenhouse | razorpaysoftwareprivatelimited | 25 rows · complete | `greenhouse razorpaysoftwareprivatelimited` |
| greenhouse | reddit | 179 rows · complete | `greenhouse reddit` |
| greenhouse | scaleai | 165 rows · complete | `greenhouse scaleai` |
| greenhouse | sigmoid | 46 rows · complete | `greenhouse sigmoid` |
| greenhouse | stripe | 736 rows · complete | `greenhouse stripe` |
| greenhouse | twilio | 103 rows · complete | `greenhouse twilio` |
| greenhouse | valtech | 136 rows · complete | `greenhouse valtech` |
| himalayas | public | 2000 rows · partial | `himalayas` |
| hnjobs | public | 28 rows · partial | `hnjobs` |
| jobicy | public | 1659 rows · partial | `jobicy` |
| lever | ciandt | 78 rows · complete | `lever ciandt` |
| lever | easypost-2 | 0 rows · complete | `lever easypost-2` |
| lever | palantir | 312 rows · complete | `lever palantir` |
| lever | provectus | 32 rows · complete | `lever provectus` |
| lever | rackspace | 0 rows · complete | `lever rackspace` |
| personio | ottonova.jobs.personio.de | 11 rows · complete | `personio ottonova.jobs.personio.de` |
| recruitee | miaplaza.recruitee.com | 10 rows · complete | `recruitee miaplaza.recruitee.com` |
| remoteok | public | 100 rows · partial | `remoteok` |
| remotive | public | 11 rows · complete | `remotive` |
| smartrecruiters | Freshworks | Restricted by robots.txt | `smartrecruiters Freshworks` |
| smartrecruiters | SAPITBusinessSysteme | Restricted by robots.txt | `smartrecruiters SAPITBusinessSysteme` |
| teamtailor | career.teamtailor.com | 12 rows · partial | `teamtailor career.teamtailor.com` |
| workable | huggingface | 7 rows · complete | `workable huggingface` |
| workable | infosys-consulting-europe | 159 rows · complete | `workable infosys-consulting-europe` |
| workday | adobe.wd5.myworkdayjobs.com | 4 rows · partial | `workday adobe.wd5.myworkdayjobs.com` |
| workday | intel.wd1.myworkdayjobs.com | 9 rows · partial | `workday intel.wd1.myworkdayjobs.com` |
| workday | nvidia.wd5.myworkdayjobs.com | 12 rows · partial | `workday nvidia.wd5.myworkdayjobs.com` |
| workday | postman.wd108.myworkdayjobs.com | 5 rows · partial | `workday postman.wd108.myworkdayjobs.com` |
| workday | pwc.wd3.myworkdayjobs.com | 30 rows · partial | `workday pwc.wd3.myworkdayjobs.com` |
| workday | salesforce.wd12.myworkdayjobs.com | 5 rows · partial | `workday salesforce.wd12.myworkdayjobs.com` |

BambooHR links can be detected on employer pages. Public structured job details can be imported when an employer exposes them. The current release has no dedicated BambooHR board feed.

## Portals and alert sources

The live workspace has Groq configured. It has no configured alert mailbox or LinkedIn/Naukri publisher feed. Portal-wide coverage is unavailable with this configuration. Direct job links in exported alerts or pasted postings work independently. The RSS/Atom pagination and direct-link filters were tested using isolated fixtures. [LinkedIn alerts](https://www.linkedin.com/help/linkedin/answer/a511279/job-alerts-on-linkedin), [Naukri alerts](https://www.naukri.com/free-job-alerts)

| Portal | Integration and verification |
|---|---|
| LinkedIn | Email, manual import and optional publisher RSS/Atom. Alert link extraction covered by automated tests. |
| Indeed | Email and manual import. Alert link extraction covered by automated tests. |
| Naukri | Email, manual import and optional publisher RSS/Atom. Alert link extraction covered by automated tests. |
| Foundit | Email and manual import. Alert link extraction covered by automated tests. |
| Instahyre | Email and manual import. Alert link extraction covered by automated tests. |
| Hirist | Email and manual import. Alert link extraction covered by automated tests. |
| Cutshort | Email and manual import. Alert link extraction covered by automated tests. |
| Wellfound | Email and manual import. Alert link extraction covered by automated tests. |
| Glassdoor | Email and manual import. Alert link extraction covered by automated tests. |

## Employer registry

Direct tenant checks appear in the board table. Counts here combine direct observations and other sources attributed to that employer. Use `backend.check_source company "Company Name"` for a built-in seed. For an automatically discovered company, use its board command or the app’s refresh.

| Employer | Career page or board | Check status | Open target roles |
|---|---|---|---|
| [9 Mothers](https://9mothers.com/) | ashby | Public board linked | 0 |
| [Accenture](https://www.accenture.com/in-en/careers/jobsearch) | Career page | India careers sitemap · partial check | 18 |
| [Adobe](https://careers.adobe.com/us/en/search-results/) | workday | Public Workday sitemap · partial check | 4 |
| [airtable](https://job-boards.greenhouse.io/airtable/jobs/8403107002) | greenhouse | Public board linked | 0 |
| [Amazon](https://www.amazon.jobs/en) | Career page | Manual review · no public listings extracted | 0 |
| [Anthropic](https://www.anthropic.com/careers) | greenhouse | Public board linked | 79 |
| [Apple](https://jobs.apple.com/en-us/search) | Career page | ReadTimeout | 0 |
| [Artie](https://artie.com/) | Career page | Public structured listings | 0 |
| [Ashby](https://www.ashbyhq.com/) | Career page | Manual review · no public listings extracted | 0 |
| [Bild AI](https://jobs.ashbyhq.com/bild-ai/f147abf8-7548-46e4-bf0f-5873fdf16036) | ashby | Public board linked | 2 |
| [Bitmovin](https://bitmovin.com/) | Career page | Manual review · no public listings extracted | 0 |
| [Braze](https://job-boards.greenhouse.io/braze) | greenhouse | Public board linked | 13 |
| [Capco](https://job-boards.greenhouse.io/capco) | greenhouse | Public board linked | 32 |
| [Capgemini](https://www.capgemini.com/in-en/careers/join-capgemini/job-search/) | Career page | Manual review · no public listings extracted | 0 |
| [CI&T](https://jobs.lever.co/ciandt) | lever | Public board linked | 8 |
| [Cisco](https://careers.cisco.com/global/en/search-results) | Career page | Manual review · no public listings extracted | 1 |
| [cloudflare](https://boards.greenhouse.io/cloudflare/jobs/8419243?gh_jid=8419243) | greenhouse | Public board linked | 30 |
| [Cognizant](https://careers.cognizant.com/india-en/jobs) | Career page | Public structured listings | 1 |
| [Converge](https://www.runconverge.com/) | Career page | Manual review · no public listings extracted | 0 |
| [Deloitte](https://www.deloitte.com/global/en/careers/job-search.html) | Career page | Manual review · no public listings extracted | 0 |
| [discord](https://job-boards.greenhouse.io/discord/jobs/8945798002) | greenhouse | Public board linked | 2 |
| [DoorDash](https://job-boards.greenhouse.io/doordashusa) | greenhouse | Public board linked | 14 |
| [EasyPost](https://www.easypost.com/) | lever | Public board linked | 0 |
| [Encora](https://job-boards.greenhouse.io/encora10) | greenhouse | Public board linked | 15 |
| [Evidence](https://evidence.dev/) | Career page | robots.txt unavailable (HTTP 403) | 0 |
| [EY](https://careers.ey.com/) | Career page | Manual review · no public listings extracted | 0 |
| [figma](https://boards.greenhouse.io/figma/jobs/6280374004?gh_jid=6280374004) | greenhouse | Public board linked | 10 |
| [Flipkart](https://www.flipkartcareers.com/jobslist) | Career page | Manual review · no public listings extracted | 0 |
| [Freshworks](https://www.freshworks.com/company/careers/) | smartrecruiters | Public board linked | 0 |
| [GitLab](https://job-boards.greenhouse.io/gitlab) | greenhouse | Public board linked | 13 |
| [Globant](https://career.globant.com/) | Career page | Manual review · no public listings extracted | 0 |
| [Google](https://www.google.com/about/careers/applications/jobs/results/) | Career page | Public structured listings | 1 |
| [HCLTech](https://careers.hcltech.com/) | Career page | Manual review · no public listings extracted | 0 |
| [Hugging Face](https://huggingface.co/) | workable | Public board linked | 4 |
| [IBM](https://www.ibm.com/careers/search) | Career page | Manual review · no public listings extracted | 0 |
| [Infosys](https://www.infosys.com/careers/apply/) | workable | Public board linked | 1 |
| [Intel](https://www.intel.com/content/www/us/en/jobs/locations.html) | workday | Public Workday sitemap · partial check | 9 |
| [InterSystems](https://job-boards.greenhouse.io/intersystems) | greenhouse | Public board linked | 2 |
| [Jiga](https://jiga.io/) | Career page | Manual review · no public listings extracted | 0 |
| [KPMG](https://kpmg.com/) | Career page | Manual review · no public listings extracted | 0 |
| [LaunchDarkly](https://job-boards.greenhouse.io/launchdarkly) | greenhouse | Public board linked | 1 |
| [Linear](https://linear.app/careers) | Career page | Manual review · no public listings extracted | 0 |
| [Meta](https://www.meta.com/about/company-info/) | Career page | Manual review · no public listings extracted | 0 |
| [Miaplaza](https://miaplaza.recruitee.com/o/american-sign-language-curriculum-developer) | recruitee | Public board linked | 0 |
| [Microsoft](https://apply.careers.microsoft.com/careers) | Career page | Manual review · no public listings extracted | 0 |
| [Nango](https://nango.dev/) | ashby | Public board linked | 0 |
| [NVIDIA](https://jobs.nvidia.com/) | workday | Public Workday sitemap · partial check | 12 |
| [OpenAI](https://openai.com/careers/search/) | ashby | Public board linked | 1 |
| [Oracle](https://www.oracle.com/careers/) | Career page | Manual review · no public listings extracted | 0 |
| [ottonova](https://ottonova.jobs.personio.de/job/2690964) | personio | Public board linked | 1 |
| [Palantir](https://jobs.lever.co/palantir/ca222ecd-b659-4e3e-aee5-d85655c7bbc8) | lever | Public board linked | 74 |
| [Persistent Systems](https://careers.persistent.com/explore-opportunities) | Career page | Manual review · no public listings extracted | 0 |
| [PhonePe](https://www.phonepe.com/careers/job-openings/) | Career page | Manual review · no public listings extracted | 0 |
| [Postman](https://www.postman.com/company/careers/open-positions/) | workday | Public Workday sitemap · partial check | 5 |
| [Provectus](https://jobs.lever.co/provectus) | lever | Public board linked | 4 |
| [PwC](https://www.pwc.com/careers.html) | workday | Public Workday sitemap · partial check | 27 |
| [Qualcomm](https://www.qualcomm.com/company/careers) | Career page | Manual review · no public listings extracted | 0 |
| [QuestDB](https://questdb.com/) | Career page | Manual review · no public listings extracted | 0 |
| [Rackspace Technology](https://jobs.lever.co/rackspace) | lever | Public board linked | 0 |
| [Razorpay](https://razorpay.com/careers/) | greenhouse | Public board linked | 0 |
| [Reddit](https://job-boards.greenhouse.io/reddit) | greenhouse | Public board linked | 31 |
| [Salesforce](https://careers.salesforce.com/en/jobs/) | workday | Public Workday sitemap · partial check | 5 |
| [SAP](https://jobs.sap.com/en/jobs/) | smartrecruiters | Public board linked | 2 |
| [scaleai](https://job-boards.greenhouse.io/scaleai/jobs/4753839005) | greenhouse | Public board linked | 41 |
| [ServiceNow](https://careers.servicenow.com/jobs/) | Career page | Public structured listings | 6 |
| [Sigmoid](https://job-boards.greenhouse.io/sigmoid) | greenhouse | Public board linked | 2 |
| [Spotify](https://www.lifeatspotify.com/) | Career page | Manual review · no public listings extracted | 0 |
| [Swiggy](https://careers.swiggy.in/explore-jobs) | Career page | Manual review · no public listings extracted | 0 |
| [Tasklet](https://tasklet.ai/) | Career page | Public structured listings | 1 |
| [TCS](https://www.tcs.com/careers/india) | Career page | Manual review · no public listings extracted | 0 |
| [Teamtailor](https://career.teamtailor.com/jobs/7069638-smb-account-executive-singapore) | teamtailor | Public board linked | 0 |
| [Twilio](https://job-boards.greenhouse.io/twilio) | greenhouse | Public board linked | 9 |
| [Valtech](https://job-boards.greenhouse.io/valtech) | greenhouse | Public board linked | 0 |
| [Walmart Global Tech](https://tech.walmart.com/content/walmart-global-tech/en_us/careers.html) | Career page | Manual review · no public listings extracted | 0 |
| [Weave](https://jobs.ashbyhq.com/weave-os) | ashby | Public board linked | 1 |
| [Wipro](https://careers.wipro.com/go/India/9649255/) | Career page | Manual review · no public listings extracted | 0 |
| [Zeit AI](https://jobs.ashbyhq.com/zeit-ai/92c655b7-3369-4a8d-8bff-07c53beda593) | ashby | Public board linked | 1 |
| [Zoho](https://www.zoho.com/careers/) | Career page | Manual review · no public listings extracted | 0 |

## Workflow verification

- 33 automated tests cover role filtering, pagination, employer and portal provenance, Workday and Accenture sitemaps, retries, deduplication, closure, expiry, scheduling, Groq fallback, factual tailoring, both document exports, tracker approval and persistent state.
- Headless Edge opened a real Accenture job by its title on a separate workspace database. The review contained the employer JD, résumé preview, answers, fields, achievements, cover letter, recruiter draft, missing qualifications and downloadable PDF and DOCX files. Changing the career filter reset pagination to page one.
- The production React build passed. A clean extraction of the standalone deployment ZIP served the built app, PWA routes, health endpoint, empty database, seeded employer registry and nine career filters. Docker Compose is provided for private deployment. Docker was unavailable on the Windows validation host.

## Files in the upgrade

| File | Change |
|---|---|
| `.env.example`, `requirements.txt` | Schedule, Groq and optional mailbox settings, robots parser and Windows time zone dependency |
| `backend/models.py`, `backend/db.py` | Registry, posting ownership, expiry, apply links, score state, SQLite indexes and write timeout |
| `backend/services.py` | Job mapping, scoring, eligibility, refresh coordination, persistence and source lifecycle |
| `backend/public_http.py`, `backend/boards.py` | Public requests, robots rules, retry handling and ATS adapters |
| `backend/discovery.py`, `backend/company_seeds.tsv` | Official-site seeds, career-page inspection and observed board discovery |
| `backend/alerts.py` | Email parsing, .eml replay and optional read-only IMAP ingestion |
| `backend/application_pack.py` | Résumé-backed drafts, Groq ordering and single-column document generation |
| `backend/main.py` | Existing API integration, immutable uploads, versioned downloads, review workflow, history and monitoring |
| `backend/check_source.py` | Read-only live source diagnostics |
| `backend/tests/test_api.py`, `backend/tests/test_upgrade.py` | Workflow and integration regression tests |
| `frontend/react/src/ui.jsx`, `frontend/react/src/Discovery.jsx` | Existing review and tracker integration, sources, alerts, company pages and dashboard updates |
| `frontend/vite.config.js` | Local frontend development API proxy |
| `frontend/dist/index.html`, `frontend/dist/assets/` | Compiled React application for the existing FastAPI host |
| `README.md`, `SOURCE_STATUS.md` | Windows setup, database migration, diagnostics and observed coverage |
| `backend/roles.py`, `backend/accenture.py`, `backend/workday.py` | Target AI career families and public employer sitemap coverage |
| `backend/portal_feeds.py`, `backend/tests/test_career_roles.py` | Publisher RSS/Atom support and follow-up workflow regression checks |
| `frontend/react/src/CareerResults.jsx` | Shared paginated employer and job browsing with one-click pack review |
| `Dockerfile`, `compose.yaml`, `.dockerignore` | Private persistent full-stack deployment |

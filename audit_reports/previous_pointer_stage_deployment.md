# TESPH-DSS — Deployment and acceptance guide

**Release blocked until LFS payload recovery and actual acceptance tests.** The supplied audit candidate contains 76 CSV pointers, not the CSV payloads. Do not deploy it as-is for the defense. Do not push it over the existing remote branch without retaining the original LFS objects.

## 1. Recover genuine data from the authorized repository

Install Git and Git LFS on your local computer. In a terminal, clone the existing repository separately, using your authorized account. The user-supplied release branch and commit are reproduced below; they have not been remotely verified here.

```bash
git lfs install
git clone --branch tesph-final-dss https://github.com/Charcoal25/Streamlit-Community-Cloud.git tesph-original
git -C tesph-original checkout 94e0ae0e8f11009c26a9218fb8f2c809e196f5eb
git -C tesph-original lfs pull
git -C tesph-original lfs fsck
```

Copy genuine CSV payloads from the recovered checkout into the corresponding paths in the extracted audit candidate. Do not replace source workbooks, copy runtime databases, or copy old source code over the corrections. If the remote cannot provide a specific object, recover from the original verified local backup using the expected SHA-256 and size in `final_system_manifest.json`. An LFS pointer itself is not an object. Never fabricate a missing refund or sales CSV. The 64 archival CSVs may be restored separately if runtime testing confirms they are not consumed, but all are needed for full archival completeness. The 12 non-archival objects should be recovered before the full test suite.

From the extracted candidate root:

```bash
python baseline_integrity.py
python baseline_integrity.py --all-lfs
```

The first command checks the prepared transactions, return/refund evidence and raw stock workbook; the second checks all recorded LFS payloads. Both must exit zero for a complete release. Retain a new integrity manifest of recovered files; the provided manifest describes the actual delivered candidate before recovery.

## 2. Local environment and configuration

Use a clean Python 3.11 or 3.12 environment as a candidate; actual dependency resolution must be verified on your chosen version. The existing Streamlit and PyArrow constraints are preserved, with Altair declared directly. No compatible Streamlit/PyArrow version was installed or validated in the audit environment. If installation fails, capture the resolver output; do not blindly change analytical package versions.

Windows PowerShell:

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements-dev.txt
python -m pip check
Copy-Item .streamlit\secrets.toml.example .streamlit\secrets.toml
python -m pytest -q
python -m streamlit run app.py
```

Linux/macOS:

```bash
python3.11 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -r requirements-dev.txt
python -m pip check
cp .streamlit/secrets.toml.example .streamlit/secrets.toml
python -m pytest -q
python -m streamlit run app.py
```

Edit local secrets using real values privately. Never commit `.streamlit/secrets.toml`. For cloud use the same TOML in the app's Secrets settings, not a committed file. Example placeholders:

```toml
[auth]
username = "YOUR_AUTHORIZED_USERNAME"
password = "YOUR_STRONG_PASSWORD"
email = "owner@example.com"

[email]
smtp_host = "smtp.example.com"
smtp_port = "587"
smtp_username = "YOUR_SMTP_USERNAME"
smtp_password = "YOUR_SMTP_PASSWORD"
from_email = "no-reply@example.com"
app_base_url = "https://YOUR_APP.streamlit.app"
```

Email settings are optional for login; verify actual recovery behavior with configured SMTP before relying on Forgot Password. This project uses a single shared sales/refund authority. Restrict it to one authorized business account; multi-tenant isolation has not been implemented. Do not commit secrets, runtime SQLite files, or logs containing credentials. Keep data-bearing repository and app access restricted to authorized parties.

## 3. Streamlit Community Cloud

After local tests and data restoration, commit the approved candidate changes from a proper Git checkout, preserving existing LFS attributes and objects. The audit did not publish or alter any branch. Verify `git lfs status` and `git lfs fsck`; verify the checked-out files themselves after deployment, not merely Git LFS tracking metadata. Set the cloud entry point to `app.py`, choose the locally verified Python version, and paste secrets in the app's settings. CORS/XSRF protections are enabled in this candidate; verify upload and custom browser components. No paid service is required by these changes.

Cloud runtime storage is ephemeral; account changes, stock, refund review, manual sales uploads and persisted analytical bundles can disappear on restart/redeployment. Do not promise durable user data or restore intentionally removed data if all runtime records are lost. If durable data is required, use an approved persistent storage architecture with backups and authorization before production; do not commit private runtime DBs to Git.

## 4. First-login verification and acceptance checklist

- [ ] Preflight and Git LFS checks succeed; no pointer used as CSV.
- [ ] Clean local startup; valid secrets; wrong password denied; protected routes inaccessible before authentication; Remember Me and logout verified across browser tabs; configured recovery email tested.
- [ ] Baseline sales loaded: 226,203 records, 133,586 distinct orders, 2,116 product/variation records, 20 categories; May 22, 2020 to April 24, 2026. Verify counts independently.
- [ ] Original refund evidence activated automatically: 2,839 requests, 7,451 counted units, recorded coverage. Check exact statuses and exclusions.
- [ ] Upload & Manage Data offers bundled stock without reupload. Confirm net sellable meaning only when authorized; validate September 9, 2026 stock and check 1,980 rows. Subsequent login restores metadata and snapshot, no duplicate activation.
- [ ] Check official forecast 480 eligible products, 3,360 rows, April 25–May 1, 2026, zero demand if genuine calculations reproduce it; check MA, ES, LR, model selection and forecast horizon. Do not force counts.
- [ ] Verify Inventory Risk and Restock outputs (480 each) and MCA (462 eligible ranks) against actual values, original global ranks, equal-third weights and exclusions. Historical stock/forecast mismatch must remain disclosed.
- [ ] Test every page's Apply/Reset, combined/dependent filters, date bounds, empty results, exact Item Codes (including leading zeros), KPI/chart/table consistency, exports, historical cutoff cache reuse, and no ordinary display-filter recomputation or MCA renormalization.
- [ ] Test valid/invalid manual transaction, stock and refund uploads; replacement authorization, prior data preservation, failed-processing recovery, conflicting concurrent writes, and browser refresh/new tab. Test the HTTP 500 on real Cloud; inspect actual server traceback.
- [ ] Test restart with valid saved DB, absent DB and corrupt DB separately. Verify no unrelated baseline overwrite; verify storage loss plan and authorized access.
- [ ] Validate Cloud performance and memory using genuine baseline data, capture actual timings and deployment logs. Only after all gates pass describe the app as deployment-ready.

## 5. Troubleshooting

**Git LFS pointer error:** restore verified object; rerun preflight. **Stock requires confirmation:** obtain client confirmation then use bundled activation or manual stock upload. **HTTP 500:** inspect actual Streamlit Cloud logs for upload transport, session, reverse proxy, dependency and server errors. Stock workbook is 156,153 bytes, well below ordinary upload limits; do not assume file size alone caused the issue. Reproduce with a fresh browser session and compare local vs cloud; do not disable XSRF as a blind workaround. **Missing stock-linked outputs:** validate stock, open Inventory Risk or Product Priorities, review actual server logs, and verify dependency identities and source coverage. **MCA unavailable:** do not convert missing evidence to zero; inspect coverage and request review. **Sales restore failure:** preserve existing runtime DB, recover authorized backup or restore exact baseline and use explicit retry. Do not delete user data as a routine troubleshooting step. **Dependency resolver error:** record the failed package and Python version, choose supported compatible versions and rerun all acceptance checks.

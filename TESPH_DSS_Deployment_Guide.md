# TESPH-DSS — Final restored package deployment guide

**Status:** all 76 original LFS CSVs verified. Do not perform recovery again for this ZIP. Backend baseline reproduced; browser and Streamlit Community Cloud acceptance pending. Do not publish until required checks pass. Keep the repository private and access restricted to the single authorized business owner.

## 1. Extract and verify

Extract `TESPH_DSS_Final_Complete_System.zip` to a clean folder. Open its inner project directory (contains `app.py`, `requirements.txt`, `baseline_integrity.py`) in VS Code. Keep the original ZIP for backup. Use a fresh Python 3.11 or 3.12 venv as a compatibility candidate, or your known working local Python version. Audit backend ran Python 3.13.5; complete dependency installation was blocked by DNS, so no Python/Streamlit/PyArrow combination is certified here.

Windows PowerShell:

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements-dev.txt
python -m pip check
python baseline_integrity.py --all-lfs
Copy-Item .streamlit\secrets.toml.example .streamlit\secrets.toml
```

Linux/macOS:

```bash
python3.11 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -r requirements-dev.txt
python -m pip check
python baseline_integrity.py --all-lfs
cp .streamlit/secrets.toml.example .streamlit/secrets.toml
```

Both integrity and dependency checks must exit zero. Do not downgrade packages blindly. Record installed versions (`python -m pip freeze`) after successful validation. Current `requirements.txt` includes Streamlit >=1.64,<2, pandas >=2.2,<4, NumPy >=1.26,<3, PyArrow >=14,<25, Altair >=5,<7, OpenPyXL, filelock and Pillow. Actual resolution must be tested locally. If pip reports no matching version, check available compatible releases before changing bounds and rerun the complete suite.

## 2. Configure Secrets securely

Edit `.streamlit/secrets.toml` privately. Never commit real credentials or runtime DBs. Cloud uses app Settings > Secrets. One authorized business account only. Example placeholders:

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

Email settings optional for basic login; actual recovery requires working configured delivery. Use the local URL for local email-link tests. After first bootstrap, the saved account database is authoritative for changed credentials. Do not delete it as a routine password reset. Use configured recovery or an authorized backup.

## 3. Run and test locally

```powershell
python -m pytest -q --tb=short
python qa/final_restored_bootstrap.py
python -m streamlit run app.py
```

Open http://localhost:8501. The broad audit found one legacy fixture expecting schema-less empty evidence to mean zero; actual safeguarded behavior treats it as unknown. Review the current test summary rather than ignoring other failures. To independently reproduce genuine calculations in a disposable copy, run `python qa/final_acceptance_analysis.py`; it writes its historical aggregate QA file. It uses a simulated stock confirmation solely for the audit, not business authorization.

## 4. First-login and acceptance checklist

- [ ] Log in with configured credentials; wrong password denied; protected pages inaccessible when logged out; refresh/new tabs, Remember Me, timeout and logout verified. Test Forgot Password using real configured recovery privately.
- [ ] Sales auto-available: 226,203 rows, 133,586 distinct orders, 2,116 products/variations, 20 categories. Coverage May 22, 2020–April 24, 2026.
- [ ] Refund evidence auto-initializes: 2,839 requests, 7,451 counted units and 48 unresolved lines (Needs Review). Check actual status and evidence coverage; do not convert unresolved to zero.
- [ ] After login, verify the bundled historical stock snapshot is automatically loaded (September 9, 2026; 1,980 structurally valid rows). No upload, activation or physical sellability confirmation is required to view historical results. The Current Stock Inventory dataset card must show Ready because the historical snapshot is loaded and structurally validated. Physical sellability remains pending until legitimately confirmed; manual stock updates retain their confirmation requirements. Refresh and verify the same snapshot and results are restored.
- [ ] Open Demand Forecast, Inventory Risk, Restock Recommendations and Product Prioritization. Check 480 eligible products, 3,360 forecast rows, 480 risk and restock rows each, 462 MCA ranks. Zero forecasts and all historical comparisons are expected for unchanged baseline. September stock does not align with April forecast; no current purchasing advice.
- [ ] On all six analytical pages, test Apply, Reset, dependent category/product/Item Code options, valid dates, empty selection, combined filters, export/KPI/chart/table parity. Historical cutoff exploration must not overwrite baseline and ordinary filters must not regenerate models or renormalize MCA.
- [ ] In a separate disposable copy/runtime, test valid and invalid CSV/XLSX sales, stock, and refund uploads; failed replacements retain prior valid authority. Verify repeated uploads, concurrent tabs, recovery after error, legitimate replacements and updated choices. Do not test destructive changes on owner data.
- [ ] Verify saved DB restart, absent DB, corrupt DB recovery independently. Preserve backups. Check actual timing and memory. Do not present Data Ready as evidence every analytical output is available.

## 5. Publish safely without losing LFS objects

The audit performed no GitHub writes. Use a separate authorized working checkout of the original repository with a clean worktree; do not initialize a new unrelated repository or force push. These read-only/local commands establish original data:

```powershell
git lfs install
git clone --branch tesph-final-dss https://github.com/Charcoal25/Streamlit-Community-Cloud.git TESPH-Publish
cd TESPH-Publish
git lfs pull
git lfs fsck
git rev-parse HEAD
git status --short
```

Compare HEAD with original `94e0ae0e8f11009c26a9218fb8f2c809e196f5eb` before copying. If remote advanced, review differences first. Create a local new review branch (`git switch -c tesph-restored-final-review`) only when ready. Copy the extracted final project files into the checkout, excluding `.git`, `.venv`, secrets, runtime DBs and local cache. Do not delete remote history or overwrite a newer release. Verify `python baseline_integrity.py --all-lfs`, review `git status --short`, `git diff --stat`, and `git lfs status`; stage only reviewed project files (including existing `.gitattributes`). Confirm no credentials or private runtime files are staged. When you personally approve, `git commit -m "Restore verified TESPH datasets and final audit fixes"`, `git lfs fsck`, then `git push -u origin tesph-restored-final-review`. Only you authorize publication. Merge via review after local checks. The 76 CSVs must retain original Git LFS SHA-256 objects; don't disable LFS or commit pointer text as ordinary CSV.

## 6. Streamlit Community Cloud

After successful local acceptance, open https://share.streamlit.io/ using an authorized GitHub account. Select the reviewed repository and branch, `app.py` entry point, and the Python version you actually tested. Configure Secrets privately. Restrict access appropriately; the underlying repository contains confidential transaction data. `.streamlit/config.toml` enables CORS/XSRF protections. Confirm Cloud has real LFS payloads and all integrity checks pass; a GitHub source archive may still contain pointers even if the repository is correct. Test all first-login and upload workflows using an authorized account. Monitor actual server logs, memory and startup. The audit cannot verify that Community Cloud downloads LFS objects or that it is compatible with the pinned requirements without deployment.

Cloud storage is not guaranteed durable across restarts/redeployments. Back up authorized runtime sales uploads, stock snapshots, refund decisions and account data securely outside Git. Use approved persistent storage if required; no paid external database introduced. If storage is lost, baseline restoration cannot recover manually updated business data or remembered confirmations. Do not claim permanence.

## 7. Troubleshooting

**Missing/invalid payload:** verify `python baseline_integrity.py --all-lfs`; restore exact hash-matching LFS object from authorized clone or backup. Do not fabricate. **HTTP 500 uploading stock/refund:** inspect actual Cloud server logs/traceback, browser request and session state; compare local upload. Check dependency install, temp permissions, storage/SQLite locks, memory and proxy/session/XSRF issues. File size alone is not evidence; do not disable protections blindly. **Stock not ready:** check the automatic initialization warning and logs; use the normal manual replacement workflow for future verified stock. Do not treat historical reported quantities as confirmed sellable stock. **MCA needs review:** inspect actual unresolved return lines and coverage; don't force zero. **Runtime restore failure:** retain existing DB and backups, use explicit retry and logs. **Slow first startup:** initial sales parsing/fingerprint took ~21 s in audit, refund ~2.8 s; actual Cloud speed varies. Profile page reruns independently. **Pip resolver:** save exact error and choose supported versions; run all regression and browser checks. No actual Cloud deployment or HTTP 500 resolution is claimed.

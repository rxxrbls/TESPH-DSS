# Setup and manual acceptance

Extract the ZIP into a new folder. Open that folder (containing `app.py`) in VS Code, then use a terminal. On Windows PowerShell:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m pip install -r requirements-dev.txt
Copy-Item .streamlit\secrets.toml.example .streamlit\secrets.toml
```

Edit the local secrets file with your own authorized login values, following the existing example. Never commit the real secrets. Then:

```powershell
python -m streamlit run app.py
```

Read `DEPLOY_STREAMLIT_CLOUD.md` and `docs/integration_candidate_setup.md` for deployment. SQLite storage on a hosted instance may not survive rebuilds; back up authorized data. Restore the missing `prepared_return_refund_backend.csv` payload using `git lfs pull` in your authenticated original repository checkout (not this ZIP, which has no Git history), then verify the source before copying the actual CSV to the project root. Or upload actual return/refund evidence with confirmed coverage through the existing management page. The remaining validation-output LFS pointers are historical QA artifacts, not substitute data. Avoid publicly sharing the raw exports.

## Acceptance before defense or deployment
1. Start the app, authenticate with configured local credentials and verify every page loads without traceback.
2. Dashboard: All categories and one category; a narrow, empty, reset, and full date range. Compare totals with filtered prepared rows.
3. Sales Performance: select category, exact product, search, status and date together; clear, sort and paginate. Check similarly named products and literal/leading-zero SKUs.
4. Forecast: generate explicitly once; test full and shorter saved forecast dates, exact eligible SKU, category, empty results and reset. Compare saved daily totals and exports; verify filters never retrain.
5. Risk and restock: upload a valid dated stock snapshot, including real zero stock, unmapped and missing-stock cases. Check exact SKU, category, risk/recommendation group, stock date and unchanged calculated values. Verify stale and missing inputs are flagged, not silently zero.
6. MCA: restore valid refund evidence and coverage first; compute full ranking, then filter to a non-first SKU and verify its rank and score do not change. Check tied values and unavailable inputs.
7. Upload and management: duplicate upload, invalid file, append/replace confirmations, rollback on failed validation, fresh dataset identifiers, changed stock/refund invalidation; do not test on production database without backup.
8. Run all automated tests, including browser tests in the intended environment; resolve failures before treating this as a deployed release. Review cross-session behavior if using multiple operators.

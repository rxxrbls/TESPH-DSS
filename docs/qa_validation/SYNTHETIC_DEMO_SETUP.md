# TESPH-DSS synthetic demo on Windows

For Aizel and the integration member. Start in the root of your existing `tesph-sab` checkout with the project's Python environment active. The April 25–September 9, 2026 gap contains simulated sales. The September 10–16 forecast and decisions are demonstration results.

## 1. Check the checkout and obtain the approved inputs

Use the Windows checkout with Git and Git LFS available. Hydrate the authorized historical inputs and keep them unchanged. The launcher checks the original client data and governed ETL files against the baseline's SHA-256 hashes.

```powershell
git branch --show-current
git lfs pull
python -m qa.launch_streamlit_review --help
```

The launcher reads the saved scenario and QA files from disk. It does **not** download them. Obtain the following 12 files separately through a client-authorized private channel and preserve their filenames and contents. All paths are relative to the repository root.

| Directory | Required files |
| --- | --- |
| `.artifacts/ta_stock_scenarios/6cae56d5-040f-4547-bf5f-96cb9d2b72f9/` | `scenario_manifest.json`, `synthetic_transactions.csv`, `stock_reconciliation.csv` |
| `.artifacts/supabase_qa/37589497-2e8b-43b1-9ab1-a10e43520f7c/` | `local_manifest.json`, `tesph_qa_source.csv`, `tesph_qa_actual.csv`, `tesph_qa_mapping.csv`, `tesph_qa_stock.csv`, `tesph_qa_forecast.csv`, `tesph_qa_eligibility.csv`, `tesph_qa_decisions.csv`, `tesph_qa_refunds.csv` |

If you receive an approved ZIP containing the top-level `.artifacts` directory and the target files are absent, extract it from the repository root. Otherwise, place the approved files directly in the directories listed above.

```powershell
$approvedZip = (Read-Host 'Full path to the approved demo ZIP').Trim('"')
Expand-Archive -LiteralPath $approvedZip -DestinationPath (Get-Location).Path
```

The launcher restores the saved scenario and checks the eight QA exports against `local_manifest.json`. Use the saved baseline for exact reproduction because regenerated QA exports have different hashes. Keep the inputs and generated runtime in ignored local directories, and use a disposable account on each laptop. Existing account files, databases, cached forecast exports, and screenshots are unnecessary.

## 2. Start your isolated demo

Run only your block in a dedicated PowerShell window. `TESPH_AUTH_USERNAME` names your local demo account. The hidden prompt supplies `TESPH_AUTH_PASSWORD` for this window and its child processes. Use a unique demo password and sign in with that account. If the assigned port is busy, choose a free port and use it in both commands and the browser URL.

`--warm-only` restores the scenario, prepares the outputs, and exits before starting Streamlit. Initial preparation can take several minutes. The second command starts the app using that runtime. Keep the same label, username, and password when reopening a saved run.

### Aizel

```powershell
$env:TESPH_AUTH_USERNAME = 'aizel-demo-local'
$demoPassword = Read-Host 'Choose a password for this local demo' -AsSecureString
$env:TESPH_AUTH_PASSWORD = [pscredential]::new($env:TESPH_AUTH_USERNAME, $demoPassword).GetNetworkCredential().Password
try {
    python -m qa.launch_streamlit_review synthetic --run aizel-demo --scenario 6cae56d5-040f-4547-bf5f-96cb9d2b72f9 --port 8502 --warm-only
    if ($LASTEXITCODE -ne 0) { throw 'Demo preparation failed. Check the launcher error.' }
    python -m qa.launch_streamlit_review synthetic --run aizel-demo --scenario 6cae56d5-040f-4547-bf5f-96cb9d2b72f9 --port 8502
} finally {
    Remove-Item Env:\TESPH_AUTH_PASSWORD, Env:\TESPH_AUTH_USERNAME -ErrorAction SilentlyContinue
}
```

Open [http://127.0.0.1:8502](http://127.0.0.1:8502). The runtime is under `.artifacts/frontend_qa/aizel-demo/synthetic/`.

### Integration member

```powershell
$env:TESPH_AUTH_USERNAME = 'integration-demo-local'
$demoPassword = Read-Host 'Choose a password for this local demo' -AsSecureString
$env:TESPH_AUTH_PASSWORD = [pscredential]::new($env:TESPH_AUTH_USERNAME, $demoPassword).GetNetworkCredential().Password
try {
    python -m qa.launch_streamlit_review synthetic --run integration-demo --scenario 6cae56d5-040f-4547-bf5f-96cb9d2b72f9 --port 8509 --warm-only
    if ($LASTEXITCODE -ne 0) { throw 'Demo preparation failed. Check the launcher error.' }
    python -m qa.launch_streamlit_review synthetic --run integration-demo --scenario 6cae56d5-040f-4547-bf5f-96cb9d2b72f9 --port 8509
} finally {
    Remove-Item Env:\TESPH_AUTH_PASSWORD, Env:\TESPH_AUTH_USERNAME -ErrorAction SilentlyContinue
}
```

Open [http://127.0.0.1:8509](http://127.0.0.1:8509). The runtime is under `.artifacts/frontend_qa/integration-demo/synthetic/`.

## 3. Verify the demo

Check for the **SYNTHETIC DATA** banner and keep the default page filters unless a check specifies otherwise.

| Page | Action | Expected result |
| --- | --- | --- |
| Dashboard | Select **Show simulated gap** | 218 simulated sales lines and 488 simulated units. This date filter excludes the historical prefix from the displayed totals. |
| Sales Forecast | Check inventory-linked coverage and the forecast window. **Generate Forecast** can restore the warmed result. | September 10–16, 2026, with 482 forecast-eligible products. The backend contains 3,374 daily rows and approximately 0.413343 forecast units. Screen values may round fractional demand. |
| Inventory Risk | Check the unfiltered results or **Download full product details** for local verification. | 481 **No Forecast Demand** and 1 **Low** risk. |
| Restock Recommendations | Check the unfiltered recommendations or **Export Restock Plan** for local verification. | Zero positive restock recommendations. |

These expectations come from the verified local run and the existing [website QA report](STREAMLIT_FULL_SITE_QA_REPORT.md) and [performance QA report](FINAL_PERFORMANCE_AND_INTERACTION_QA.md). Keep downloaded details private with the other local demo files.

## 4. Integration checklist

- [ ] Preserve original client source files, source order statuses, and quantities. Rebuild only derived data in the authorized test runtime.
- [ ] Verify that SQLite keeps the derived `actual_sales_lines` table and its `processed_sales` view separate from the source rows.
- [ ] Preserve the provisional rule: exact **Completed** or **Order Received** after trimming whitespace and normalizing case, with a valid order date and positive finite quantity. **Delivered** and open return/refund-deadline variants are excluded. Return flags alone do not qualify a sale.
- [ ] Reconcile the recognized sales inputs across Sales Performance, Forecasting, Inventory Risk, Restock Recommendations, and Product Priorities. Verify returns remain a separate evidence input where applicable.
- [ ] Keep simulated transactions and generated outputs in the isolated demo runtime. Check that the official dataset remains free of simulated records.
- [ ] After an authorized merge, rerun the integration tests and smoke-test the two data modes in an isolated environment. From the merged checkout, run `python -m pytest -q` with the test dependencies from `requirements-dev.txt` installed.
- [ ] Obtain the Technical Adviser's confirmation of the provisional sales rule and outstanding methodology decisions. [Pending TA decisions](TA_APPROVAL_PENDING.md)
- [ ] Keep remote Supabase verification pending until an authorized operator runs the separate checks against the correct environment. [Dataset and query guide](DATASET_AND_QUERY_GUIDE.md)

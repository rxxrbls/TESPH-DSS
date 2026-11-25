# TESPH-DSS local Streamlit website QA

Review branch `review/actual-sales-etl-filters`. The review started at `ea5ef8f`. This report accompanies the local website QA commit. Run `git rev-parse --short HEAD` from the checkout to verify the exact revision. Live browser evidence is private and generated in the ignored run directory below.

## Open the verified website and gallery

- **Synthetic demonstration** at [127.0.0.1:8502](http://127.0.0.1:8502)
- **Real historical review** at [127.0.0.1:8501](http://127.0.0.1:8501)
- **Screenshot gallery and interaction log** at `.artifacts/frontend_qa/site-qa-20261122/index.html`
- **Screenshots** at `.artifacts/frontend_qa/site-qa-20261122/screenshots/`

The disposable account settings are stored locally in `local-login.json` in the run folder. Open it privately when signing in. The gallery and screenshots omit its password. URLs are loopback-only and require a server on this machine.

Run the following from the review checkout in PowerShell. Use a separate PowerShell window for each server. If a server already occupies the listed port, use its existing link or launch with a different port.

```powershell
$reviewRun = 'site-qa-20261122'
$reviewRoot = Join-Path (Get-Location) ".artifacts/frontend_qa/$reviewRun"
$reviewAuth = Get-Content (Join-Path $reviewRoot 'local-login.json') -Raw | ConvertFrom-Json
$env:TESPH_AUTH_USERNAME = $reviewAuth.username
$env:TESPH_AUTH_PASSWORD = $reviewAuth.password
$reviewPython = '..\..\..\.venv\Scripts\python.exe'
& $reviewPython qa/launch_streamlit_review.py synthetic --run $reviewRun --port 8502
# In the second window, set the same variables, then run:
& $reviewPython qa/launch_streamlit_review.py real --run $reviewRun --port 8501
```

For a fresh machine with the authorized input artifacts, use a new run label and set disposable, local-only credentials through `TESPH_AUTH_USERNAME` and `TESPH_AUTH_PASSWORD`. Use `python` after activating the project virtual environment.

For a fresh run, append `--warm-only` to each launch command once to calculate and save the normal local decision cache, then launch without it. On this machine the initial warm-up took 367.3 seconds for real data and 355.1 seconds for the scenario under concurrent QA. The cache is scoped to the active dataset, stock snapshot, and methodology and evidence version.

```powershell
$reviewRoot = Join-Path (Get-Location) '.artifacts/frontend_qa/site-qa-20261122'
Invoke-Item -LiteralPath (Join-Path $reviewRoot 'index.html')
Invoke-Item -LiteralPath (Join-Path $reviewRoot 'screenshots')
```

## Dashboard comparison

| Scope | Dates | Qualifying lines | Sold units |
| --- | --- | ---: | ---: |
| Real order archive | May 22, 2020–April 24, 2026 | 196,013 | 637,356 |
| Simulated gap only | April 25–September 9, 2026 | 218 | 488 |
| Combined demonstration | May 22, 2020–September 9, 2026 | 196,231 | 637,844 |

Use **Show simulated gap** on the synthetic Dashboard to see the gap-only monthly sales trend, category mix, top products and counts. **Reset** restores combined scope. The source coverage badge describes the available dataset dates, while the Date Range control describes the displayed selection. Stored gap events are restored from the saved scenario. The normal app bootstraps the real baseline separately. Transaction, account, inventory, refund and recommendation stores are redirected into per-mode local folders before app imports. The synthetic copy uses the verified September ending stock once. Its pre-gap history remains read-only. Historic refund evidence is only used for the covered real historical workflow. The scenario has no gap refund evidence.

## Forecast and decision comparison

The official April 25–May 1 forecast has 480 eligible products with zero projected demand. The September 10–16 scenario has 482 eligible products and one positive prediction, totaling about 0.413343 units across the cohort. Two existing mapped products gain enough calendar history in the simulated extension, with zero generated units and zero predicted units for either product. The synthetic holdout compares generated September 3–9 outcomes with models fit through September 2. The holdout shows simulated outcomes and uses no September 9 stock input. The recorded-sales backtests remain on the real-data site.

The scenario's approved risk and replenishment formulas use forecast demand and the observed September balance. The reference is 481 No Forecast Demand and one Low risk, with zero positive replenishment. The one product with positive forecast had sufficient ending stock under the configured target. A separate test fixture verifies positive restock. The real run supports the historical MCA evidence and the scenario MCA leaves the unavailable refund criterion empty.

## Browser evidence and coverage

The private HTML gallery lists the actual Playwright actions, expected and observed outcomes, timings, and images, followed by the controls discovered in each rendered state. A page screenshot confirms rendering only. Controls outside the executed checks remain unverified. Use the route and filename labels in the gallery to find desktop screen captures, filtered Dashboard captures and forecast comparison states. The browser exercise uses credentials from the disposable account and masks buyer-bearing upload grids. Screenshots remain local because product labels and commercial aggregates can still be visible.

| Page | Browser evidence | Representative screenshot filename |
| --- | --- | --- |
| Login | Valid and invalid sign-in checked in both modes. Cancel and confirm logout replayed on the synthetic site. Confirming logout also returned the real site to sign-in. | `real-login-confirmation-dialog.png` |
| Dashboard | Baseline, combined and gap-only counts matched the data. The gap preset, Apply and Reset worked. | `synthetic-dashboard-show-simulated-gap-1440.png` |
| Upload & Manage Data | Processed-sales CSV downloaded. Transaction, stock and refund sections opened. An invalid transaction file produced validation feedback on the isolated site. | `synthetic-upload-rejected-fixture.png` |
| Sales Performance | Category and sales-status drafts selected. Apply and Reset updated or restored the selection. | `synthetic-sales-performance-navigation-1440.png` |
| Sales Forecast | Both populations and date ranges shown. Eligibility exports downloaded. The real historical positive and zero presets, model selection and reset worked. The synthetic holdout and model selector rendered independently. Using **Generate Forecast** on the synthetic site returned the same 482-product horizon in 482.94 seconds. | `real-sales-forecast-historical-positive-example-1440.png`, `synthetic-sales-forecast-generated.png` |
| Inventory Risk | Both unfiltered exports checked for the correct population and positive or zero total demand. Category and risk filters, Apply and Reset tested. | `synthetic-inventory-risk-navigation-1440.png` |
| Restock Recommendations | Decision modal opened and closed. Pagination and reset exercised. Both CSVs confirmed zero recommended replenishment quantities. | `synthetic-restock-recommendations-view-details-1440.png` |
| Product Priorities | The real rankings download contained 462 distinct ranks. The scenario readiness audit exposed unavailable refund evidence and no eligible ranks. | `synthetic-product-priorities-navigation-1440.png` |
| Settings | Tabs and the open/cancel actions for profile, password and 2FA checked with the disposable account. | `synthetic-settings-navigation-1440.png` |
| Help & Guide | All nine topic buttons opened their assigned topics. | `synthetic-help-topic-9.png` |

All nine signed-in routes were opened in both modes with route-specific Playwright checks. Desktop and laptop captures used 1440×900 and 1366×768. At 390×844 the collapsed sidebar initially covered the left edge of the Dashboard. The narrow layout was corrected and Playwright verified that the metrics begin to the right of the rail without document overflow. The desktop capture of a long page is capped at 9,000 pixels. Additional interaction captures cover sections beyond that point.

This is a local review of the listed workflows. Menu variants and control combinations outside the logged actions, successful stock or refund replacement through the browser, saved credential changes and mail delivery were outside the verified browser coverage. The synthetic scenario has no refund evidence, so generating a synthetic MCA ranking is inapplicable. Remote operations and final hosting acceptance are assigned separately.

The cold browser pass encountered forecast timeouts while the page showed its preparation spinner. Later checks used the cache populated by the production forecasting and decision functions. The rehydration path initially failed validation because mixed timestamps could not be bound by SQLite and the restored variation keys did not retain their original axis name. Both were corrected before the valid runtime publication. The Dashboard trend now labels observed months once using UTC month ticks, and expanded sidebar links wrap the long route labels.

## Backend verification

- Full-tree pytest completed with **588 passed, zero failed, zero skipped** and one warning from the intentionally malformed-date fixture, in 902.57 seconds. A later **14-test focused run** also passed and contains the added monthly chart label regression.
- Isolated SQLite passed 11 application integrity checks and `PRAGMA integrity_check`. An independent readback matched 196,013 historical sale lines and all 218 saved generated lines by date, status and quantity. The stock replay passed all 150,696 daily balances.
- The actual app's locally scoped cache contains 3,360 real baseline forecasts and 3,374 scenario forecasts. The scenario's daily predictions, risk classifications and stock inputs matched the previously saved result rows. The real cache retained 462 MCA rankings, and the scenario cache had no ranks. Both restock runs retained zero positive recommendations.
- All 97 protected inputs and the original QA package hashes were verified. The production transactions database was absent and the synthetic data was published to the isolated runtime path.

## Messages for handoff

**Aizel** — We opened the actual Streamlit review app with a separate local scenario database. The Dashboard reconciles the original, simulated-gap, and combined totals. The local gallery records the browser interactions and the decision-page checks. Team integration and remote verification remain with their assigned owners.

**Sir Manalang** — We loaded the saved April–September simulated sales into the actual Dashboard. The date-filtered demo shows 218 generated lines and 488 units. We checked the September ending stock and the following seven-day decision outputs. The exercise demonstrates how the workflow responds to simulated data. Actual sales in the missing period and prospective forecast accuracy remain unverified.

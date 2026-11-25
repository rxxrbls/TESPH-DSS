# Test stock and return/refund uploads locally

Use the integrated `tesph-ready` checkout and authorized historical data. The reference results below come from local testing of `71c12ff0d2e85f1205917d3857a43a235a0fd686` on November 25, 2026. The expected counts apply to these inputs, dates, and default filters.

## 1. Start an isolated local session

1. In VS Code, open the repository folder that contains `app.py`. Open a PowerShell terminal there.
2. Use an existing Python environment with the repository's dependencies installed. If it needs updating, run `python -m pip install -r requirements.txt` in that environment. The reference run used Python 3.13.3 and PyArrow 24.0.0, within the project's `pyarrow>=14,<25` requirement.
3. Run the following from the repository root. Enter a new disposable password when PowerShell prompts for one.

```powershell
git status --short --branch
git rev-parse HEAD
$env:TESPH_AUTH_USERNAME = 'upload-manual-review'
$demoPassword = Read-Host 'Choose a local test password' -AsSecureString
$env:TESPH_AUTH_PASSWORD = [pscredential]::new($env:TESPH_AUTH_USERNAME, $demoPassword).GetNetworkCredential().Password
try {
    python -m qa.launch_streamlit_review real --run stock-refund-manual --port 8538
} finally {
    Remove-Item Env:\TESPH_AUTH_PASSWORD, Env:\TESPH_AUTH_USERNAME -ErrorAction SilentlyContinue
    Remove-Variable demoPassword -ErrorAction SilentlyContinue
}
```

4. Open [http://127.0.0.1:8538](http://127.0.0.1:8538) and sign in as `upload-manual-review` with your chosen password. If the port is already in use, choose a free port in both the command and URL. The launcher stores this run's writes in the ignored local directory `.artifacts/frontend_qa/stock-refund-manual/real/`.

## 2. Verify the files before uploading

| Section | Accepted formats | Historical input | Exact size |
| --- | --- | --- | ---: |
| Transaction Data | CSV or XLSX | Leave the reference sales history active for this replay. | |
| Stock Inventory | XLSX | `raw_data/current_stock/shopee_current_stock_raw_2026-09-09.xlsx` | 156,153 bytes |
| Return/Refund Data | CSV or a ZIP with exactly one entry ending in `prepared_return_refund_backend.csv` | `prepared_return_refund_backend.csv` at the repo root | 1,950,874 bytes |

Use the authorized team channel for private inputs that are unavailable in your checkout. Both the source-upload handoff ZIP and the separate screenshots/instructions ZIP are private handoffs. Extract the source-upload ZIP privately, then select the XLSX and CSV individually. Keep source files, screenshots, and exports in authorized storage.

A **132-byte refund CSV** is an unresolved Git LFS pointer. In the checkout run `git lfs install` if LFS has never been initialized on that laptop, then `git lfs pull`. Check the files again before selecting them. In an archive-only copy, obtain the hydrated CSV through the authorized channel.

```powershell
$stock = 'raw_data\current_stock\shopee_current_stock_raw_2026-09-09.xlsx'
$refund = 'prepared_return_refund_backend.csv'
Get-Item -LiteralPath $stock, $refund | Select-Object Name, Length
Get-FileHash -LiteralPath $stock, $refund -Algorithm SHA256
```

| File | Expected SHA-256 |
| --- | --- |
| Stock XLSX | `7fb4d666c526a6366d0e76dac0875cf097a3628d2df75a2ffa300dd88d3821cb` |
| Hydrated refund CSV | `5c5b47ba3a7a0d3345d6163712ccebc90e239401a521de8afd70c93046a894b7` |

## 3. Validate Stock Inventory

1. In the sidebar, select **Upload & Manage Data**. In **Current Data Summary**, check that the transaction history spans May 22, 2020 to April 24, 2026.
2. Under **Stock Inventory**, select the XLSX and expand **Stock Verification & Details**. Check the detected as-of date against the source evidence. The historical date is **2026/09/09**.
3. Leave **Maximum acceptable stock age (days)** at its existing configurable default of **90 days**. The historical snapshot can become stale when replayed later. For current decisions, obtain a fresh snapshot and compatible sales history. Keep the original date and configured safeguard for the replay.
4. Check **I confirm the stock snapshot date is accurate** only when supported by the source. Check **I confirm the quantities are sellable stock** only when supported by the client's documentation. If an active snapshot exists, the form may also ask you to confirm replacement.
5. Click **Validate Stock Data**. Look for **Current-stock snapshot validated and saved.** Check **Current Data Summary** for **1,980 rows, Sep 09, 2026**. The snapshot is saved before forecasting or generating decision outputs. Open **Inventory Risk** or **Product Priorities** to prepare any pending outputs. The first decision page may take several minutes.

## 4. Validate Return/Refund Data

1. Select the hydrated CSV under **Return/Refund Data** and open **Return/Refund Validation Details**.
2. Review all six fields. Their values come from the [historical coverage record](../return_refund_coverage_record.md).

| Field | Historical value |
| --- | --- |
| Order-date assessment start | `2020/05/22` |
| Order-date assessment end | `2026/04/24` |
| Request-date coverage start | `2020/05/01` |
| Request-date coverage end | `2026/04/24` |
| Export request dates: first | `2026/10/15` |
| Export request dates: last | `2026/10/16` |

3. Check **I confirm the date coverage is complete and accurate for the selected period** only after verifying the historical client handoff. Coverage applies to the selected file, dates, sales, and stock. If the form resets after a change, verify the values again before confirming. October dates describe when the reports were requested. The assessment still uses the selected request window through April 24.
4. Click **Validate Return/Refund Data**. Look for **Return/refund evidence validated and saved.** You can validate stock or refunds first. Once both are saved, open **Product Priorities** or **Inventory Risk** to prepare any pending connected outputs.
5. In **Current Data Summary**, check **2,839 requests** and **7,451 counted refunded units**. The reference input contains **3,705 evidence lines**. **Needs Review** identifies the **48 unresolved evidence lines** after a successful upload. Those lines remain excluded from counted refunded units until supported by evidence.

## 5. Check the historical outputs and persistence

Start with **Reset** wherever filters are active. To test filters, choose a category shown in the page, select **Apply Filters** where offered, and confirm the table or chart changes. Select **Reset** again before comparing full-scope counts. On pages with CSV export, verify the exported rows against the current filter selection. Keep exported product-level data private.

| Page | What to do and expect |
| --- | --- |
| Dashboard | Leave the full historical dates selected and verify sales history through April 24, 2026. Narrow the date range or select a category, apply it, and confirm the displayed KPIs and charts update. |
| Sales Performance | Select a category and a date range within the active history. Apply the filters, review the cards and trend, then reset to restore the full history. |
| Sales Forecast | Use the default seven-day forecast and full eligible scope. Check April 25 to May 1, 2026, **480 eligible products**, **3,360 daily rows**, and **zero projected units**. Explore a category or product, then reset. Use **Export Report** or **Download forecast eligibility** where shown. |
| Inventory Risk | Clear filters and verify **480 No Forecast Demand** classifications. Try a category or product filter, then use **Download full product details** for the displayed scope. |
| Restock Recommendations | Clear filters and confirm **zero positive restock recommendations**. Use **Export Restock Plan** and check that the unfiltered reference export contains **480 rows**. |
| Product Priorities | Clear filters and confirm **462 MCA rankings**. Apply a category or product filter and check that matching rows retain their original ranks. Use **Download MCA rankings** to verify the rows in scope. |

Return to **Upload & Manage Data**, refresh the browser, and sign in again if prompted. The saved stock date and totals and the refund summary should persist even with empty file selectors. To test across a restart, press **Ctrl+C** in the Streamlit terminal, then launch with the same run label, username, and password.

The forecast uses sales history ending April 24 and covers April 25 to May 1. Zero forecast demand describes model output for that dated horizon. The September 9 stock snapshot represents a later inventory state. These dates support a historical workflow check. For current purchasing, use sales history, forecast dates, and validated stock aligned to the operational decision.

## 6. Keep the historical and synthetic runs separate

The stock/refund checks use original client records. The synthetic demo adds **218 simulated sales lines and 488 units** in a separate isolated runtime. Use the [synthetic demo setup](SYNTHETIC_DEMO_SETUP.md) for its launcher and input requirements. Never put the synthetic ZIP in either Stock Inventory or Return/Refund Data.

## 7. Diagnose errors and check the deployment separately

- For a disabled validation button, check the selected file, required date fields, and confirmations. A changed file or scope can reset a prior confirmation.
- For stale-stock warnings or missing mappings, check the source date and the active sales and product catalog. Resolve mapping issues only with source evidence.
- For a missing refund summary, verify the active sales dataset and whether refund evidence was successfully saved for it. After a rejected upload, compare the summary with the last validated one.
- When reporting an error, record the exact message, commit, step, filename, byte count, and dates. Omit account details and private rows from shared notes.

`127.0.0.1` and `localhost` point to your own laptop. For Streamlit Cloud, independently verify the configured GitHub repository, branch, entrypoint, running commit, and persistence after a refresh or restart. Use the team's approved deployed test environment and authorized inputs. The local run provides no deployment verification.

## Reference verification

The November 25 local run passed **599 tests**, with zero failures and one warning from a deliberate invalid-date input. The browser run checked all nine pages, both confirmation gates, valid uploads and replacement, persisted results, and rollback after invalid inputs. A separate manual local replay confirmed filters, Apply/Reset, CSV exports, and persistence after browser refresh.

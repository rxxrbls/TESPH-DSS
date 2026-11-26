# TESPH-DSS — Automatic baseline initialization correction

**Release:** `TESPH_DSS_Automatic_Baseline_System.zip`  
**Input:** `TESPH_DSS_Final_Complete_System.zip` (601 files). Targeted correction only, not a repeated comprehensive audit. No GitHub writes.

## Changes implemented

- `app.py`, `utils/state.py`: immediately after the authenticated gate, restore the sales authority, initialize documented refund evidence and compatible original stock, and automatically request all three analytical output families before opening the selected protected page. A session-scope guard and process-local initialization lock avoid repeated first-login work. Existing versioned forecast and persisted decision-bundle machinery is reused. No activation button is required. Missing/corrupt baseline stock is reported without replacing saved data.
- `utils/inventory_store.py`: introduced a narrowly scoped historical bootstrap from the hash/size-verified original workbook and verified bundled product dimension, using the documented September 9, 2026 date. The stock is structurally validated, mapped and persisted with `pending_client_confirmation` rather than claiming physical sellability. Existing/previously removed snapshots are protected, including the atomic only-if-absent check. Replacement sales are never combined with original baseline stock automatically. Manual stock saves still reject explicitly unconfirmed quantities; the normal manual update workflow is retained.
- `pages/data_upload.py`: removed the original activation UI, added a concise availability/physical-confirmation distinction and the then-current `Loaded · Needs Review` stock status (superseded by the final status-only correction: Ready for structurally validated active stock, with sellability warning retained). Existing dataset replacement controls and frontend styling are retained.
- `prescriptive_pipeline.py`, `utils/assessment_dates.py`: historical unconfirmed stock decisions carry an explicit sellability provenance field in saved/output rows. Operational candidates are blocked even if dates were otherwise aligned, including decision display/export context. Existing date and refund safeguards, algorithms, weights, thresholds and genuine dataset values are unchanged.
- Added `tests/test_automatic_baseline.py` and `qa/verify_automatic_baseline.py`; updated deployment/README/audit/test documentation to supersede the previous activation instructions. Earlier audit evidence remains historical.

## Actual targeted verification

**12/12 focused tests passed** (1.63 s), including existing inventory persistence, prior safeguards and date tests. New tests use the genuine stock workbook, confirm the pending sellability flag, verify repeat initialization, refuse an unconfirmed manual replacement, simulate a confirmed replacement to check non-overwrite, prevent restoration of intentionally removed snapshots, and prevent operational interpretation even for date-aligned unconfirmed evidence. Simulated confirmations in tests are not owner authorization.

**Genuine clean-runtime connected initialization: passed.** Executed `qa/verify_automatic_baseline.py` with isolated temporary sales/stock/refund databases and an authenticated session-state simulation. The actual production initialization, inventory/refund stores, descriptive, forecasting, prescriptive and bundle persistence functions ran. Streamlit is unavailable in this execution environment; a minimal session-state/cache decorator shim was used, not a browser or real authentication workflow. The actual runtime sales loader was exercised once then injected into the state flow to avoid redundant parsing in the test. The original datasets were not altered.

| Check | Actual |
|---|---:|
| Historical transaction records automatically loaded | 226,203 |
| Stock rows automatically validated and saved | 1,980 |
| Refund requests / counted units | 2,839 / 7,451 |
| Unresolved refund evidence / status | 48 / Needs Review |
| Daily forecast rows | 3,360 (all zero) |
| Risk rows | 480 |
| Restock rows | 480 |
| MCA ranks | 462 |
| Physical sellability | Pending client confirmation |
| Operational decision candidates from unconfirmed stock | 0 |
| Duplicate saved stock snapshots after repeated initialization/new session | 0 |

The test explicitly prohibited a second forecast or prescriptive calculation during repeated initialization and a new session; both paths passed and the same persisted snapshot/bundle was reused. Descriptive analytics re-ran in the new simulated session because the shim does not implement Streamlit's cache; the real cache remains in place but its browser behavior is unverified. All 76 original LFS payloads and the governed stock workbook passed `python baseline_integrity.py --all-lfs`. Packaging verifies every original CSV/XLSX is byte-identical and the final archive is corruption-free.

### Measured timings (isolated Linux backend only)

- Genuine sales load and fingerprint: 15.76 s.
- Connected first-session initialization (including refund and stock bootstrap, descriptive analytics, forecast, risk/MCA/restock and bundle persistence): 81.34 s. Combined measured work: approximately 97.10 s. Cold login is automatic, not instantaneous.
- Repeated same-session initialization plus derived-output check: 0.00265 s.
- New simulated session with saved stock/decision bundle and reused loaded sales authority: 9.27 s (including descriptive re-computation under the shim). Forecast and prescriptive calculation not rerun. These are not browser/Cloud performance guarantees.

## Acceptance and remaining limits

On a clean compatible installation the intended experience is to sign in, wait for the one-time initial processing, and open the analytical pages with no upload or baseline activation. Existing compatible saved data takes precedence. Historical reported stock is not verified current physical or sellable stock; the noncontemporaneous April forecast and September snapshot cannot support current purchasing. Refund evidence remains Needs Review, not zero. Manual uploads and legitimate stock confirmation remain available for future updates; no real confirmation was inferred.

Real Streamlit login, widget/rendering, browser navigation, filtering, browser uploads, and Community Cloud deployment (including the prior HTTP 500 issue) are **not verified** in this environment. Streamlit, Altair and PyArrow remain unavailable. The previous full-audit limits and test-contract discrepancy are not re-audited here. Run `python -m streamlit run app.py`, sign in with your configured credentials, and verify the no-activation flow in a disposable clean runtime before publishing. Keep existing runtime databases and backups; do not delete live user data to perform acceptance testing. Run `python qa/verify_automatic_baseline.py` and the targeted pytest command below for reproducibility.

```sh
python baseline_integrity.py --all-lfs
python -m pytest -q tests/test_automatic_baseline.py tests/test_inventory_store.py tests/test_final_restored_safeguards.py tests/test_acceptance_dates.py --tb=short
python qa/verify_automatic_baseline.py
```

The detailed execution log is in `audit_reports/automatic_baseline_verification.txt`; the updated embedded integrity manifest lists all changes and hash identities. No genuine datasets modified, no methods changed, no GitHub branches modified.

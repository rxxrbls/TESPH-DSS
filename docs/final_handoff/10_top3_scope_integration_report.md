# Approved Top 3 Scope Integration Report

## Scope implemented

The application now has one shared `category_eligibility` contract.

- Descriptive analytics continues to receive the complete validated transaction
  dataset and includes every category.
- SKU forecasting calculates the approved category eligibility result from that
  complete dataset, then filters mapped SKU candidates to selected categories
  before SKU histories, backtests, model selection, or forecasts are computed.
- Category forecasts remain bottom-up aggregates of those scoped SKU forecasts.
- Stock-out risk, product prioritization, and replenishment consume the scoped
  forecasts. `run_prescriptive_pipeline` also rejects an out-of-scope forecast
  defensively when a compatibility caller supplies one.
- Rebuilt default outputs no longer restore packaged historical CSV results as
  though they were current outputs. Persisted authenticated-user bundles already
  use a dependency version; the scope implementation is included in that
  fingerprint so a changed implementation cannot revive an older bundle.

## Verified selection implementation

The existing algorithm was preserved without changing its thresholds or scoring:

- assessment window: latest 24 complete monthly periods;
- minimum history: 24 observed periods;
- minimum completeness: 18/24 observed periods;
- minimum demand consistency: 18/24 positive-demand periods;
- score: 50% eligible-category unit-demand contribution plus 50% eligible-category revenue contribution;
- tie handling: stable `rank(method="first", ascending=False)` against the
  deterministically category-sorted eligibility table;
- outcome: at most three eligible categories, with valid zero, one, two, and
  three-category states.

Missing monthly category observations are represented as zero demand in the
complete time grid; `Observed` stays false, so missing periods do not satisfy
completeness. Zero demand does not satisfy positive-demand consistency.

## Confirmed corrections

1. **Top 3 was presentation-only.** `category_eligibility` was calculated and
   used by the forecast-page selector, but active mapped SKUs from every
   category could still reach model execution. This is now filtered before
   SKU-history construction.
2. **Prescriptive compatibility inputs could bypass the scope.** A raw forecast
   passed directly to the prescriptive pipeline could contain another category.
   The pipeline now uses the forecast contract (or rebuilds the same contract
   for a raw compatibility caller) before risk, MCA, and recommendations.
3. **Historical packaged outputs could appear current.** The default fallback
   loaded stored CSV artifacts without proving their input scope matched the
   active authority. Default outputs now rebuild from active transactions and
   inventory. Durable authenticated-user bundles remain input- and
   implementation-version scoped.

## Verification performed

| Check | Result |
| --- | --- |
| Syntax compilation of changed application modules | Passed |
| New Top 3 regression tests | Passed (3 tests) |
| Focused forecasting/prescriptive regression set | Passed: 62; deselected: 1 environment-blocked temp-path test |
| Real transaction forecasting smoke test | Passed: 226,203 transactions; selected `Kitchenware`, `Toys`, and `Electronics & Accessories`; all 14 forecast SKUs were in that set |
| Real transaction + inventory prescriptive smoke test | Passed: risk and recommendation categories were exactly the selected categories |

The focused regression command was:

```text
py -3.13 -m pytest -q tests/test_top3_category_scope.py tests/test_week2.py tests/test_week2_alignment.py tests/test_week3_prescriptive_pipeline.py -k "not leading_zero_identifiers" -p no:cacheprovider
```

The omitted identifier test and broad-suite runs were blocked by permission
errors on pytest temporary directories created by the managed environment, not
by an application assertion. No generated temporary directory was deleted.

## Remaining manual checks

1. Start `py -3.13 -m streamlit run app.py` with configured local credentials.
2. Confirm Dashboard and Sales & Product Analytics show categories outside the
   selected Top 3 where applicable.
3. Confirm the Forecast, Stock-Out Risk, Product Prioritization, and
   Replenishment pages show the shared scope notice and only selected-category
   results.
4. Upload a valid replacement sales dataset and confirm selection, forecasts,
   and stock-linked outputs rebuild; submit an invalid upload and confirm the
   prior valid dataset remains active.
5. Upload a stale, invalid, unmatched, and review-required stock snapshot and
   confirm unavailable states rather than zero-stock assumptions.
6. Confirm return/refund coverage and unresolved evidence keep MCA rows
   unavailable rather than assigning a zero rate.

## Readiness

**Conditionally ready for comprehensive manual testing.** The mandated scope
is now enforced in backend computation and verified against both controlled and
real data. Full browser/end-to-end verification and a complete suite rerun
remain outstanding because of managed-environment temporary-directory
permissions. This change created no commit, push, merge, or deployment.

Products outside the selected Top 3 categories are excluded from predictive and
prescriptive assessment. This does not imply that those products have no demand,
inventory risk, or replenishment needs.

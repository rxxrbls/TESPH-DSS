# Final system audit and modification report

## Executive summary
The supplied TESPH-DSS archive uses Streamlit/Python, Pandas, NumPy, SQLite, local file ingestion and existing forecasting and prescriptive modules. Targeted corrections were implemented in actual source files rather than replacing the application. Recovered sales history and stock from bundled source workbooks. The result is a corrected integration candidate, not a certified deployed release. The missing original return/refund evidence still prevents a complete evidence-backed MCA on the bundled data until restored.

| ID | Module | Correction implemented | Verification |
|---|---|---|---|
| A01 | Forecast | Complete valid seven-day saved series only; reject inconsistent or corrupted output | Executed regression |
| A02 | Forecast | Actual saved forecast dates, exact SKU, period totals, honest missing demand/price, no filter-triggered training | Pure helper tested; UI static |
| A03 | Sales, forecast, risk, restock, MCA | Exact stable identifier selector after applied category/search; reset paging and dataset/stock scope state | Pure helper tested; UI static |
| A04 | Dashboard | Always use selected descriptive cutoff, including equal row count; avoid stale date results | Static + existing calculation tests |
| A05 | Risk/restock | Use actual stock snapshot date; scoped status and recommendation values | Static + pipeline tests |
| A06 | MCA | Reject missing/invalid ranks; keep saved score/rank for display subsets | Static + rank tests |
| A07 | Forecast | Historical SKU price excludes observations after explicit saved cutoff | Executed regression |
| A08 | Risk/restock | Nonfinite/nonpositive supplied lead time rejected; valid zero stock preserved | Executed regression |
| A09 | Environment | Recorded blocked browser/Cloud tests; setup instructions | Partial verification |
| A10 | Data recovery | Rebuilt prepared history and stock from actual source exports, with strict schema/dates/row-count checks | Executed data recovery |
| A11 | Refund | Invalid/missing evidence cannot establish coverage | Executed regression |
| A12 | Identifier integrity and dimensions | Preserve literal NA identifiers; use active prepared data to reconstruct product/dimensions | Executed regression + static state inspection |

## Final filters
| Page | Display controls | Correct data scope | Verification |
|---|---|---|---|
| Dashboard | Date range, category | All valid history; restricted analytical widgets keep separate scope | Static UI, executed descriptive calculations |
| Sales Performance | Date range, category, exact product key/SKU, search, existing sales status | All valid history | Exact helper and historical calculations tested; UI static |
| Sales Forecast | Saved cutoff, actual forecast-date interval, eligible category, exact SKU, search | Approved Top 3; eligible mapped SKUs only | Series validation and period totals tested; UI static |
| Inventory Risk | Actual stock snapshot date, category, risk group, exact SKU, search | Top 3; assessments or explicitly unavailable rows | Backend tests; UI static |
| Restock | Actual stock snapshot date, category, recommendation group, exact SKU, search | Top 3; eligible replenishment inputs | Backend tests; UI static |
| Product Priorities/MCA | Saved analysis period, category, priority, exact SKU, search | Full eligible population calculated before display filtering | Backend scoring and exact-rank preservation tests; UI static |
| Upload & Manage Data | Sales uploads, modes, stock snapshot date, refund confirmation | Active source datasets | ETL tests and static workflow; UI not executed |
| Settings, Help | Existing nonanalytical controls | Authenticated settings and informational pages | Static inspection only |

The framework executes filters server-side in Python; there is no separate frontend API to patch. An explicit Apply Filters action is retained, so dependent exact options reflect the applied category/search, not unsubmitted draft fields. No fabricated assessment-history snapshots were added. The stock date is observation provenance, not a claimed risk calculation timestamp. MCA period denotes calculation evidence coverage, not a fabricated date.

## Analytical methodology / eligibility
| Module | Eligibility and scope | Preserved contract |
|---|---|---|
| Descriptive | All valid historical rows; descriptive filters may recompute aggregates | Existing completed-sales/status definitions, monetary units, category labels and historical movement logic |
| Top 3 | Complete active history, independent of UI filters; may yield fewer than three eligible categories | Existing 24-complete-month window, minimum history/completeness/consistency, equal demand/revenue contribution and deterministic selection |
| Forecast | Top 3 + client-approved mapping or documented unambiguous fresh stock catalog mapping; sufficient observations and evaluation | Daily MA/ES, parameter tuning, adjusted MAPE then RMSE selection, seven-day horizon; display subperiod does not alter saved output |
| Risk | Governed scoped SKU, valid stock (zero is valid), required demand/forecast and operational inputs | Existing lead-time, risk calculation and classification thresholds; rejected infinite input only |
| Restock | Governed SKU with valid required stock/demand/risk inputs | Existing replenishment formulas and recommendations, no display-triggered recalculation |
| MCA | Complete eligible assessment population with valid velocity, forecasted demand and recorded return/refund quantity rate evidence | Existing equal 1/3 weights, benefit/cost direction, min-max normalization (constant 0.5), deterministic tie/rank rules; unavailable coverage does not produce scores |

No methodology configuration, core MA/ES formulas, category scoring, risk thresholds, replenishment equations or MCA weight formulas were replaced. Existing active-catalog eligibility is retained because the included documentation explicitly describes it. Independent adviser approval of the documentation and source contracts was not available; no claim that all research requirements were independently certified.

## Remaining limitations and decisions
- Streamlit/PyArrow could not be installed here. Browser filter/reset/pagination, rapid interactions, application startup, deployment and hosted database/services were not exercised. Full suite and complete real-data analytical reconciliation were not executed. See test report and run the acceptance checklist.
- Original refund evidence and some historical QA CSVs are Git LFS pointers. No refund data or analytical values were fabricated. Obtain the authenticated original LFS objects or upload actual evidence with confirmed coverage. Rebuilt data need not be byte-identical to original LFS objects; retain original as audit reference.
- Actual current stock dates are historical observations; fresh valid stock is required when existing eligibility rules reject stale stock. Do not relabel old stock as current.
- Existing application is explicitly a local single-operator system. Cross-session concurrent upload/refresh consistency and long-term hosted storage durability were not proven; multi-user changes require separate testing and design decisions.
- No immutable history of analytical snapshots was added; do not present unsupported historical assessments. No production database or user accounts were modified.
- Data contains real seller exports; restrict distribution to authorized project users and avoid pushing private data or credentials to a public repository.

The six reconstructed star-schema CSVs passed unique primary-key and fact-to-dimension reference checks. The full fact table matches the prepared history's 226,203 rows; all 20 historical categories remain represented. This addresses the supplied baseline file blocker, not the absent refund evidence.

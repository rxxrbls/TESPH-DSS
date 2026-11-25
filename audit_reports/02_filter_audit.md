# Page-by-page original filter audit

| Page | Original filters and behavior | Scope | Required fix |
|---|---|---|---|
| Dashboard | Date/category form; partial, stale coverage if row count unchanged | All history | Consistent descriptive cutoff; no predictive recalculation |
| Sales Performance | Date, category, substring search, sales status; partial exact identity; review dialog concern/action | All history | Add exact product identity after category/search; preserve approved movement window and full-population thresholds |
| Sales Forecast | Cutoff date, category, text search; missing saved forecast-period control; separate eligibility/accuracy audit | Selected Top 3 and mapped eligible SKUs | Show actual stored forecast horizon, enforce complete series, exact SKU; no training on display filters |
| Inventory Risk | Stock date, category, search, risk; partial provenance and option scope | Selected Top 3; valid input assessments, explicitly unassessed flags | Use real snapshot date, scoped status options and exact SKU |
| Restock | Stock date, category, search, recommendation group; partial status options | Selected Top 3, stock/demand inputs | Scope recommendation options and exact SKU; preserve quantities |
| Product Priorities | MCA period, category, priority, search; ranks may be synthesized | Complete eligible MCA population | Require saved rank, exact SKU, preserve normalization and ranks |
| Upload & Manage Data | Transaction file(s), append/replace modes, stock date, refund evidence; management controls only | Active dataset | Preserve existing validation, reconciliation, confirmations, non-destructive snapshot mechanism; no analytical controls |
| Settings | Profile, password, 2FA, session timeout, inventory/system tabs | Authenticated account | No analytical filter required; browser verification pending |
| Help/User Guide | Informational navigation | N/A | No analytical filters |

All display filtering is local server-side Streamlit/Pandas, not client-side API query strings. Category changes take effect on Apply Filters (the existing explicit form behavior); exact choices are derived from the applied scope, not draft fields. No arbitrary assessment dates or historical snapshots can be reconstructed.

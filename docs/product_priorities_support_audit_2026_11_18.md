# Product Priorities and support-page audit — November 18, 2026

All five supplied CSV exports reconcile with the saved baseline, readiness audit, and sensitivity comparison. Browser-table exports use display precision and ISO timestamps; their values agree after accounting for those serialization differences. Full-precision downloads agree without display rounding.

## Independently checked calculations

- 14 unique assessed SKUs: 4 High, 7 Medium, 3 Low.
- Sales velocity is source gross-demand units per month over January–March 2026, the latest three complete months. Peeler: 2 / 3; Rubix Cube: 1 / 3; the other 12: zero.
- Forecasted demand and covered recorded return/refund quantity rates are zero for these SKUs.
- Min-max normalization gives the two constant criteria the configured neutral value 0.5. Equal-third weighted scores are 2/3, 1/2, and 1/3 for the remaining twelve SKUs.
- Both the equal-third baseline and the 25%/25%/50% sensitivity case reproduce the supplied ranking. No rank or group changes occur here because only sales velocity varies.
- The approved rule uses rank positions with rounded-up 25% and 75% cutoffs. Tied scores are ordered by SKU and can cross High/Medium/Low boundaries. That is not evidence of different measured performance or stock-out risk.
- The broader independent audit reconciles source sales, forecasts, validation metrics, inventory, replenishment, recorded refund denominators/numerators, and MCA scores.

## Corrections

- Explain constant criteria and rank-based tie handling; show all three group counts.
- Do not describe a neutral constant zero-demand contribution as positive product-specific evidence.
- Distinguish variants by SKU in ranking rows and product selection.
- Keep the business overview first and calculation downloads below it; retain readiness details when no rankings exist.
- Correct the notice implying stock is an MCA scoring criterion or a ranking is a purchase recommendation.
- Replace obsolete Help instructions about method buttons and risk distribution charts with the actual controls, dates, historical replay, and evidence limitations.
- Separate the collapsed header logo and sidebar toggle, and prevent the expanded name from overlapping the toggle.

Numerical baseline, score formulas, approved grouping policy, source files, account credentials, notification preferences, and two-step verification settings were not changed. Settings tabs and all nine Help topics were checked in the browser without changing the user's account settings.

Validation: 531 full regression tests passed, followed by 25 focused tests after the final rendering adjustment. The original and new MCA downloads reconcile. Browser acceptance covers the priority explanation, SKU identity, overview ordering, Settings tabs, all Help topics, and header geometry at 1920 and 1280 pixels.

These findings validate the arithmetic for the supplied historical data. They do not establish current purchasing accuracy, full-catalog coverage, or predictive accuracy during active sales. Twelve equal scores should not be presented as twelve substantively different priorities during a defense.

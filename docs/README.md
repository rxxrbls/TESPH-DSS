# Project documentation

**Member 2 integration candidate: TA historical validation accepted; equal-third weights active. Synthetic staging passed. Member 3 must validate the actual merged build before final system acceptance.**

Latest integrated-build verification: [November 15 backend refinement and local acceptance](backend_refinement_2026_11_15.md). This supersedes earlier regression counts; team/demo acceptance remains a human handoff step.

## Current references

- [Verification status](verification_status.md): completed checks and limitations.
- [Historical-period checks](historical_variance_checks.md): four earlier endpoints, correlations, sensitivity and near-zero warning.
- [Setup](integration_candidate_setup.md): environment and local operation.
- [Prescriptive methodology](prescriptive_methodology.md): current three-criterion rules and legacy compatibility.
- [Three-criterion implementation](three_criterion_implementation_results.md): functions, refresh/audit lifecycle and earlier baseline evidence.
- [Return/refund coverage](return_refund_coverage_record.md): date windows and coverage limitations.
- [SKU mapping investigation](sku_mapping_recovery_report.md): original-source audit and isolated correction results.
- [Candidate integration notes](corrected_candidate_integration_handoff.md): current integration instructions.
- [Forecast accuracy](forecast_accuracy_validation.md): metrics and missing-value behavior.
- [ETL guide](etl_integration_guide.md), [data dictionary](data_dictionary.md), [shared contract](shared_data_contract.md), [database](star_schema_database.md), and [forecast/descriptive definitions](week2_handoff.md).

`integration_qa_results.md` preserves an older dated performance/QA checkpoint; latest integrated-build status is in `backend_refinement_2026_11_15.md`.

TA request drafts, copy-paste messages and superseded batch handoffs are intentionally excluded. A private local backup is under ignored `.artifacts/document_cleanup/`; it is not uploaded.

GitHub contains source and verification evidence. Corrected datasets, runtime state, credentials and private archives are supplied separately. The existing governed files in Git remain unchanged.

- [Synthetic staging results](synthetic_mca_validation.md)
- [Member 3 acceptance checklist](member3_acceptance_checklist.md)

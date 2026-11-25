"""Date-safety regression checks; no synthetic production data is created."""
import pandas as pd
from utils.assessment_dates import assessment_context, current_decision_rows


def test_later_stock_is_diagnostic_even_when_assessment_date_is_stock_date():
    context = assessment_context('2026-09-09','2026-04-25','2026-05-01',assessment_date='2026-09-09',today='2026-09-09')
    assert context['Forecast Origin']=='2026-04-24'
    assert not context['Operational Date Candidate']
    assert 'Historical comparison' in context['Date Alignment']


def test_aligned_dates_still_expire_and_legacy_rows_fail_closed():
    context=assessment_context('2026-09-09','2026-09-10','2026-09-16',today='2026-09-10')
    assert context['Operational Date Candidate']
    frame=pd.DataFrame([context])
    assert len(current_decision_rows(frame,today='2026-09-10'))==1
    assert current_decision_rows(frame,today='2026-09-11').empty
    assert current_decision_rows(pd.DataFrame({'SKU':['001']}),today='2026-09-10').empty
    frame['Date Evidence Consistent']=False
    assert current_decision_rows(frame,today='2026-09-10').empty


def test_unknown_future_or_earlier_stock_dates_cannot_be_current():
    for stock in (None,'2026-09-08','2026-09-10','not a date'):
        context=assessment_context(stock,'2026-09-10','2026-09-16',today='2026-09-09')
        assert not context['Operational Date Candidate']
    assert not assessment_context('2026-09-09','2026-09-10','2026-09-16',today='2026-09-08')['Operational Date Candidate']


def test_connected_pipeline_retains_original_values_but_labels_later_stock():
    from test_backend_refinement import covered_inputs
    from prescriptive_pipeline import run_prescriptive_pipeline
    from three_criterion_mca import REQUIRED
    from utils.assessment_dates import context_for_rows
    tx, analytics, forecast, stock, coverage, _ = covered_inputs()
    result=run_prescriptive_pipeline(tx, analytics, forecast, stock, as_of='2026-09-28',mca_coverage=coverage,mca_return_snapshot=pd.DataFrame(columns=REQUIRED))
    assert len(result['risk_results'])==len(result['recommendation_results'])==len(result['mca_results'])==2
    for name in ('risk_results','recommendation_results','mca_results','mca_audit'):
        frame=result[name]
        assert not frame['Operational Date Candidate'].any()
        assert current_decision_rows(frame,today='2026-09-28').empty
        context=context_for_rows({},frame,today='2026-09-28')
        assert not context['Operational Date Candidate']
        assert 'Historical comparison' in context['Date Alignment']
    assert result['mca_results']['MCA Temporal Interpretation'].str.contains('Retrospective').all()


def test_missing_persisted_provenance_does_not_unlock_exports():
    from utils.assessment_dates import context_for_rows
    dates={'Stock Snapshot Date':'2026-09-09','Forecast Start':'2026-09-10','Forecast End':'2026-09-16'}
    assert not context_for_rows(dates,pd.DataFrame({'SKU':['001']}),today='2026-09-09')['Operational Date Candidate']

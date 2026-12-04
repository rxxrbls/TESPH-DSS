"""Shared assessment controls. Existing page filters remain display-only."""
from datetime import timedelta
import logging
import pandas as pd
import streamlit as st
from utils import state
from utils.display_filters import filter_panel, approved_categories, compact_filter_heading
from utils.historical_assessment_seed import get_prepared_assessment, compatible_periods, input_signature, SavedPeriodUnavailable
from utils.historical_forecast_cache import supported_historical_cutoff_bounds
from utils.forecast_execution import forecast_data_revision
from utils.recommendation_store import dependency_version
from return_refund_store import load_evidence
from mca_refresh import review_path
from utils.assessment_navigation import context_scope, publish, consume
from utils.historical_snapshot_view import snapshot_options,load_archived_comparison,DEMAND_ONLY

LATEST='Latest Assessment'
CUSTOM='Custom Assessment (may require calculation)'
SAVED_PREFIX='Saved · '

@st.cache_data(show_spinner=False,max_entries=2)
def _bounds(revision,categories,_tx):
    return supported_historical_cutoff_bounds(_tx,frozenset(categories))

def runtime_seed_inputs(tx, categories, *, revision=None):
    """Current authorized inputs; shared with the Sales Forecast seed reader."""
    owner=st.session_state.get('authenticated_username'); dataset=st.session_state.get('active_dataset_id')
    if not owner or not dataset or not categories: return None
    metadata=state.get_inventory_snapshot_metadata()
    crosswalk=state.get_inventory_crosswalk() if metadata and metadata.get('validation_status')=='validated' else None
    return dict(dataset_id=dataset,revision=revision or forecast_data_revision(tx),categories=tuple(sorted(categories)),
                crosswalk=crosswalk,metadata=metadata,evidence=load_evidence(review_path()))


def _active_result(key, load):
    """One compact view per session, reused across all three pages."""
    saved=st.session_state.get('_ha_active_result')
    if saved and saved[0]==key: return saved[1]
    st.session_state.pop('_ha_active_result',None)
    result=load()
    st.session_state['_ha_active_result']=(key,result)
    return result


def render_assessment_controls(official_forecasts, *, inventory_risk=False, compact_page=None):
    """Return None for latest; stop on failed historical requests (never stale fallback)."""
    compact_ui = inventory_risk or compact_page in ("rr", "pf")
    tx=state.get_prepared_transactions()
    if not isinstance(tx,pd.DataFrame) or tx.empty:
        st.session_state.pop('_ha_active_result',None)
        return None
    owner=st.session_state.get('authenticated_username'); dataset=st.session_state.get('active_dataset_id')
    if not owner or not dataset:
        st.session_state.pop('_ha_active_result',None)
        return None
    categories=tuple(sorted(approved_categories(official_forecasts)))
    if not categories:
        from category_scope import build_category_eligibility,selected_categories
        categories=tuple(sorted(selected_categories(build_category_eligibility(tx))))
    if not categories:
        st.info('Historical assessment is unavailable: no qualifying forecast categories.')
        return None
    rev_key=(owner,dataset,id(tx))
    saved=st.session_state.get('_ha_tx_revision')
    if not saved or saved[0]!=rev_key:
        saved=(rev_key,forecast_data_revision(tx)); st.session_state['_ha_tx_revision']=saved
    revision=saved[1]
    minimum,maximum=_bounds(revision,categories,tx)
    if minimum is None or maximum is None or minimum>maximum:
        st.info('No supported historical cutoff is available for these sales records.')
        return None
    dependency=dependency_version()
    inputs=runtime_seed_inputs(tx,categories,revision=revision)
    metadata=inputs['metadata']
    options,stock_label=snapshot_options(owner,dataset,metadata)
    saved_dates=tuple(d for d in compatible_periods(**inputs) if minimum<=d<=maximum)
    quick={SAVED_PREFIX+d.isoformat():d for d in saved_dates}
    if not compact_ui:
        st.caption('Choose a saved period for quick retrieval, or Custom Assessment for another supported date. Changes take effect only after Apply Filters. Saved periods use the active recorded stock snapshot.')
        if not quick:
            st.info('No compatible precomputed periods for the current data and runtime. Use Custom Assessment or regenerate saved periods in a separate baseline copy.')
    scope=(owner,dataset,revision,categories,dependency,(metadata or {}).get('snapshot_id'),tuple(quick))
    old_scope=st.session_state.get('_ha_authority_scope')
    if old_scope!=scope:
        st.session_state.pop('_ha_active_result',None)
        st.session_state.pop('_ha_failed_attempt',None)
        if old_scope is not None and st.session_state.get('ha_display_filters',[LATEST])[0]!=LATEST:
            st.info('Assessment inputs changed. Select and apply a compatible period again.')
        st.session_state['_ha_authority_scope']=scope
    st.html('''<style>.st-key-display_panel_ha [data-testid="stFormSubmitButton"] button,.st-key-display_panel_ha [data-testid="stFormSubmitButton"] button *{color:#fff!important;-webkit-text-fill-color:#fff!important;text-shadow:none!important;filter:none!important}.st-key-display_panel_ha [data-testid="stFormSubmitButton"] button{background:linear-gradient(180deg,#eeb23c,#bf7b08)!important;border-color:#d69b2a!important}</style>''')
    # Keep the same internal option keys, scope and form identity on all pages.
    # Compact wording is opt-in; keep the same assessment values and authority checks.
    ui_options = {}
    if compact_ui:
        mode_labels = {LATEST: 'Latest Sales Records', CUSTOM: 'Choose a Date (may take longer)'}
        mode_labels.update({label: f'Saved: {date:%b %d, %Y}' for label, date in quick.items()})
        stock_labels = {}
        for label in options:
            if label == DEMAND_ONLY:
                stock_labels[label] = 'Expected sales only (no stock)'
            elif label == stock_label:
                stock_labels[label] = label.replace(' (active saved snapshot)', ' (latest record)')
            else:
                stock_labels[label] = label.replace('saved comparison', 'older record')
        if inventory_risk:
            def assessment_header():
                st.html('<div class="ir-filter-heading"><span class="ir-filter-symbol">'
                        '<svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" aria-hidden="true"><rect x="3" y="5" width="18" height="16" rx="2"/><path d="M16 3v4M8 3v4M3 10h18"/></svg>'
                        '</span><strong>Assessment Period</strong><span class="ir-filter-description">Choose the sales and stock records to compare.</span></div>')
        else:
            def assessment_header():
                description = ("Choose the sales and stock records for restock suggestions." if compact_page == "rr"
                               else "Choose the sales and stock records used for product rankings.")
                compact_filter_heading("Assessment Period", description, "calendar")
        ui_options = dict(field_labels={1: 'Sales end date (custom only)', 2: 'Stock record date'},
                          option_labels={0: mode_labels, 2: stock_labels}, compact=True)
    else:
        def assessment_header():
            st.markdown('**Assessment period**')
    nav_scope = context_scope(owner,dataset,revision,categories,(metadata or {}).get('snapshot_id'))
    changed, requested = consume(st.session_state, nav_scope, 'ha')
    if changed:
        st.session_state.pop('_ha_pending_sales_date',None)
        if requested is not None and SAVED_PREFIX+requested.isoformat() not in quick:
            st.session_state['_ha_pending_sales_date']=(nav_scope, requested)
    pending = st.session_state.get('_ha_pending_sales_date')
    override = None
    if changed and requested is None:
        override = [LATEST,maximum,stock_label]
    elif changed and SAVED_PREFIX+requested.isoformat() in quick:
        override = [SAVED_PREFIX+requested.isoformat(),maximum,stock_label]
    elif pending and pending[0]==nav_scope:
        requested = pending[1]
        if st.button(f'Apply Sales Forecast date: {requested:%b %d, %Y}', key='ha_apply_sales_date',
                     help='A new comparison may require calculation. No calculation runs until you apply.'):
            override = [CUSTOM,requested,stock_label]
            st.session_state.pop('_ha_pending_sales_date',None)
        else:
            st.info('Sales Forecast uses a different date. Apply it above to calculate or retrieve the matching assessment, or choose another assessment below.')
    apply_before = st.session_state.get('_ha_apply_sequence',0)
    mode,custom_cutoff,chosen_stock=filter_panel('ha',[
        ('Assessment period','select',LATEST,(LATEST,*quick,CUSTOM)),
        ('Custom cutoff (custom only)','date',maximum,(minimum,maximum) if minimum!=maximum else (minimum,)),
        ('Stock snapshot date','select',stock_label,tuple(options)),
    ],scope=scope,render_header=assessment_header,applied_override=override,**ui_options)
    if st.session_state.get('_ha_apply_sequence',0)!=apply_before or override is not None or st.session_state.pop('_ha_explicit_reset',False):
        st.session_state.pop('_ha_pending_sales_date',None)
    if st.session_state.get('_ha_pending_sales_date', (None,))[0]==nav_scope:
        st.stop()  # Never render a stale prior assessment under the requested date.
    if mode==LATEST:
        publish(st.session_state,nav_scope,None,source='ha')
        st.session_state.pop('_ha_active_result',None)
        st.session_state.pop('_ha_failed_attempt',None)
        st.session_state['_ha_display_dependency']=dependency
        return None
    saved_only=mode in quick
    cutoff=quick.get(mode) if saved_only else custom_cutoff
    if saved_only and chosen_stock!=stock_label:
        st.session_state.pop('_ha_active_result',None)
        st.warning('Saved dates use the latest stock record. Select Choose a Date to use another stock record or expected sales only.' if compact_page in ('rr','pf') else 'Saved periods use the active stock snapshot. Choose Custom Assessment to compare a different snapshot or demand only.'); st.stop()
    if cutoff is None and minimum==maximum: cutoff=minimum
    if cutoff is None or not minimum<=cutoff<=maximum:
        st.warning('Choose a sales end date within the available range, then apply filters.' if compact_page in ('rr','pf') else 'Select a supported cutoff date and apply the filters.'); st.stop()
    if not compact_ui:
        st.caption(f'Forecast period: {cutoff+timedelta(days=1):%b %d, %Y} – {cutoff+timedelta(days=7):%b %d, %Y}.')
    attempt=(scope,mode,cutoff,chosen_stock,st.session_state.get('_ha_apply_sequence',0))
    if st.session_state.get('_ha_failed_attempt')==attempt:
        st.warning('The selected assessment was unavailable. Apply Filters to retry, choose another period, or reset.'); st.stop()
    try:
        selected_id=options.get(chosen_stock)
        if chosen_stock==DEMAND_ONLY:
            inputs.update(metadata=None,crosswalk=None)
        elif not metadata or selected_id!=metadata.get('snapshot_id'):
            selected=load_archived_comparison(owner,dataset,selected_id)
            if selected is None: raise ValueError('Selected snapshot is unavailable.')
            inputs.update(metadata=selected['metadata'],crosswalk=selected['crosswalk'])
        signature=input_signature(cutoff=cutoff,**inputs)
        key=(owner,dataset,signature,selected_id,saved_only)
        def load():
            message='Retrieving saved historical assessment…' if saved_only else 'Loading custom assessment; a new calculation may take longer…'
            with st.spinner(message):
                result=get_prepared_assessment(tx,cutoff,owner=owner,saved_only=saved_only,**inputs)
            from utils.product_reference import attach_stock_identifiers
            result['tables']={name:(attach_stock_identifiers(frame,inputs['crosswalk'],result['tables']['sku_mapping']) if name!='sku_mapping' else frame) for name,frame in result['tables'].items()}
            return result
        result=_active_result(key,load)
        if state.forecast_authority_changed() or dependency_version()!=dependency:
            st.session_state.pop('_ha_active_result',None)
            st.rerun(scope='app')
        st.session_state['_ha_display_dependency']=dependency
        st.session_state.pop('_ha_failed_attempt',None)
        publish(st.session_state,nav_scope,cutoff,source='ha')
    except Exception as exc:
        st.session_state.pop('_ha_active_result',None)
        st.session_state['_ha_failed_attempt']=attempt
        logging.getLogger(__name__).exception('Historical prescriptive assessment failed')
        if isinstance(exc,SavedPeriodUnavailable): st.warning(str(exc))
        else: st.error('The selected historical assessment could not be prepared. Apply Filters to retry or reset. No previous results are being shown.')
        st.stop()
    if not compact_ui:
        context=result['context']
        st.warning(context['Date Alignment']+'. Review only — not a current purchase plan. '+context['Stock Sellability Status']+'.')
        st.caption(f"Sales cutoff: {context['Forecast Origin']} · Stock: {context['Stock Snapshot Date']} · Sales velocity: {context['Velocity Window Start']} to {context['Velocity Window End']} · Return evidence: {context['Return Coverage Start']} to {context['Return Coverage End']}.")
        st.caption(context['Category Scope']+'. '+context['Return Evidence Interpretation'])
        risk=result['tables']['risk_results']
        official=official_forecasts.get('forecast_output') if isinstance(official_forecasts,dict) else None
        count=official['SKU'].nunique() if isinstance(official,pd.DataFrame) and 'SKU' in official else None
        latest=f'{count:,}' if count is not None else 'the eligible'
        st.caption(f"Historical: {len(risk):,} sales-derived products, including {int(risk['Current Stock'].isna().sum()):,} without verified stock. Latest: {latest} stock-linked forecast products. Different eligibility does not imply additional stock or zero stock.")
    # Restock already shows applied dates, missing quantities and review-only guidance.
    # Keep detailed cohort/refund metadata in results and exports, not its compact UI.
    if compact_ui and compact_page != 'rr':
        risk = result['tables']['risk_results']
        official = official_forecasts.get('forecast_output') if isinstance(official_forecasts,dict) else None
        latest = official['SKU'].nunique() if isinstance(official,pd.DataFrame) and 'SKU' in official else None
        st.caption(f"Historical: {len(risk):,} sales-derived products; {int(risk['Current Stock'].isna().sum()):,} without verified stock. "
                   + (f"Latest: {latest:,} stock-linked forecast products. " if latest is not None else "")
                   + "Fixed official categories; not a point-in-time backtest.")
        st.caption(result['context']['Return Evidence Interpretation'])
    return result

def check_assessment_authority(historical):
    if state.forecast_authority_changed() or (st.session_state.get('_ha_display_dependency') is not None and st.session_state.get('_ha_display_dependency')!=dependency_version()):
        st.session_state.pop('_ha_active_result',None)
        st.rerun(scope='app')

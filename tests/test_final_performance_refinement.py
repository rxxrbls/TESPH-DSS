from datetime import date
import pandas as pd
from utils.assessment_navigation import context_scope, publish, consume
from utils.restock_explain import display_quantity,recommendation_group,calculation_evidence
from utils.display_export import cached_public_csv
from utils.release_presentation import public_export
from utils.filter_identity import product_choices


def test_navigation_is_scoped_and_distinguishes_latest_from_same_date():
    session={}; scope=context_scope('owner','d','v',['B','A'],'stock')
    cutoff=date(2026,4,24)
    publish(session,scope,cutoff,source='ha')
    assert consume(session,scope,'sf')==(True,cutoff)
    assert consume(session,scope,'sf')==(False,None)
    assert consume(session,scope,'ha')==(False,cutoff)
    assert consume(session,context_scope('other','d','v',['A','B'],'stock'),'sf')==(False,None)
    publish(session,scope,None,source='sf')
    assert consume(session,scope,'ha')==(True,None)
    assert consume(session,scope,'ha')==(False,None)


def test_small_demand_missing_stock_and_groups():
    base={'Current Stock':0,'Forecast Demand':0.0001,'Recommended Quantity':2,'Stock-Out Risk':'Critical','Recommendation Priority':'Immediate'}
    assert display_quantity(.0001)!='0' and display_quantity(float('nan'))=='Unavailable'
    assert recommendation_group(base)=='Restock Soon'
    assert recommendation_group(base|{'Current Stock':None})=='Review Needed'
    assert recommendation_group(base|{'Recommended Quantity':None})=='Review Needed'
    assert recommendation_group(base|{'Forecast Demand':0,'Recommended Quantity':0,'Stock-Out Risk':'No Forecast Demand'})=='Keep Monitoring'
    assert recommendation_group(base|{'Current Stock':100,'Recommended Quantity':0,'Stock-Out Risk':'Low','Recommendation Priority':'None'})=='Stock is Enough'
    fields,source,note,formulas=calculation_evidence(base|{'Current Stock':None,'Recommended Quantity':None})
    assert dict((n,v) for n,v,_ in fields)['Recommended replenishment'] is None
    assert 'not zero' in note and len(formulas)==4


def test_export_cache_exact_and_bounded():
    session={'authenticated_username':'owner','active_dataset_id':'d'}
    data=pd.DataFrame({'SKU':['INTERNAL::x','001'],'Product Reference':['TESPH-A','TESPH-B'],'Forecast Demand':[.001,0.]})
    expected=public_export(data).to_csv(index=False).encode('utf-8-sig')
    assert cached_public_csv(session,'rr',data)==expected
    assert cached_public_csv(session,'rr',data) is cached_public_csv(session,'rr',data)
    changed=data.copy(); changed.loc[0,'Forecast Demand']=.002
    assert cached_public_csv(session,'rr',changed)!=expected
    for i in range(10):cached_public_csv(session,str(i),data)
    assert len(session['_display_export_cache'])==4
    session['authenticated_username']='other';assert cached_public_csv(session,'rr',data)==expected
    assert len(session['_display_export_cache'])==1


def test_product_choices_cache_checks_actual_mapping_flags():
    data=pd.DataFrame({'SKU':['001'],'Product':['A'],'Mapping Review Required':[False]})
    first=product_choices(data,'SKU','Product','SKU')
    data.loc[0,'Mapping Review Required']=True
    second=product_choices(data,'SKU','Product','SKU')
    assert first!=second


def test_shared_prescriptive_request_never_computes_custom_on_navigation(monkeypatch):
    """Simulated UI controller: an explicit Sales Forecast date is not a custom prescriptive apply."""
    from contextlib import nullcontext
    from types import SimpleNamespace
    import pytest
    from utils import historical_assessment_ui as ui
    from test_historical_assessment import fixture
    tx,fc,stock,meta=fixture()
    cutoff=date(2026,6,30); earlier=date(2026,6,29)
    scope=context_scope('owner','fixture','revision',['A','B'],meta['snapshot_id'])
    session={'authenticated_username':'owner','active_dataset_id':'fixture'}
    class Stop(BaseException): pass
    def stop():raise Stop()
    clicks=[];loads=[]
    fake=SimpleNamespace(session_state=session,caption=lambda *_:None,info=lambda *_:None,warning=lambda *_:None,error=lambda *_:None,html=lambda *_:None,spinner=lambda *_:nullcontext(),stop=stop,button=lambda *a,**k:bool(clicks),rerun=lambda **_:pytest.fail('unexpected rerun'))
    monkeypatch.setattr(ui,'st',fake);monkeypatch.setattr(ui.state,'get_prepared_transactions',lambda:tx)
    monkeypatch.setattr(ui.state,'forecast_authority_changed',lambda:False)
    monkeypatch.setattr(ui,'approved_categories',lambda _:['A','B'])
    monkeypatch.setattr(ui,'_bounds',lambda *_:(earlier,cutoff))
    monkeypatch.setattr(ui,'forecast_data_revision',lambda _:'revision')
    monkeypatch.setattr(ui,'runtime_seed_inputs',lambda *a,**k:dict(dataset_id='fixture',revision='revision',categories=('A','B'),crosswalk=stock,metadata=meta,evidence=None))
    monkeypatch.setattr(ui,'dependency_version',lambda:'dep')
    monkeypatch.setattr(ui,'snapshot_options',lambda *a:({meta['stock_as_of']:meta['snapshot_id']},meta['stock_as_of']))
    monkeypatch.setattr(ui,'compatible_periods',lambda **kw:(cutoff,))
    def panel(page,fields,**kw):
        if kw['applied_override'] is not None:session['applied']=kw['applied_override']
        return session.get('applied',[ui.LATEST,cutoff,meta['stock_as_of']])
    monkeypatch.setattr(ui,'filter_panel',panel)
    def load(*a,**kw):
        loads.append((a[1],kw['saved_only']));raise ValueError('intentional unavailable calculation')
    monkeypatch.setattr(ui,'get_prepared_assessment',load)
    publish(session,scope,earlier,source='sf')
    for _ in range(2):
        with pytest.raises(Stop):ui.render_assessment_controls(fc,compact_page='rr')
    assert not loads
    clicks.append(True)
    with pytest.raises(Stop):ui.render_assessment_controls(fc,compact_page='rr')
    assert loads==[(earlier,False)]
    clicks.clear();publish(session,scope,cutoff,source='sf')
    with pytest.raises(Stop):ui.render_assessment_controls(fc,compact_page='rr')
    assert loads[-1]==(cutoff,True)

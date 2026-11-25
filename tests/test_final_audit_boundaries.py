import pytest
import pandas as pd
from prescriptive_calculations import calculate_safety_stock, calculate_target_stock_level

@pytest.mark.parametrize('bad',[True,0,-1,1.5,float('inf'),float('nan')])
@pytest.mark.parametrize('function',[calculate_safety_stock,calculate_target_stock_level])
def test_replenishment_rejects_invalid_horizon(function,bad):
    with pytest.raises(ValueError): function(70,forecast_horizon_days=bad)

@pytest.mark.parametrize('bad',[True,-1,.5,float('inf'),float('nan')])
def test_safety_buffer_requires_whole_nonnegative_days(bad):
    with pytest.raises(ValueError): calculate_safety_stock(70,forecast_horizon_days=7,safety_stock_days=bad)
from utils.search_suggestions import filter_product_search

def test_selected_sku_excludes_prefix_collisions():
    frame=pd.DataFrame({'SKU':['3d','3dh','3dsss'], 'Product':['Light','Light','Light']})
    assert filter_product_search(frame,'3d',{'sku':'3d'}).SKU.tolist()==['3d']
    assert filter_product_search(frame,'3d').SKU.tolist()==['3d','3dh','3dsss']

def test_selected_missing_sku_does_not_fall_back_to_other_product():
    frame=pd.DataFrame({'SKU':['A2'], 'Product':['A1']})
    assert filter_product_search(frame,'A1',{'sku':'A1'}).empty

def test_free_text_search_is_literal_and_case_insensitive():
    frame=pd.DataFrame({'SKU':['A','B'], 'Product':['Cover (Large)','Other']})
    assert filter_product_search(frame,'cover (').SKU.tolist()==['A']

"""Client-side product suggestions with debounced draft synchronization."""
from pathlib import Path
import streamlit.components.v1 as components
import streamlit as st

_component = components.declare_component('tesph_product_search', path=str(Path(__file__).parent / 'frontend'))

def product_search(options, reset=0, *, key='forecast_product_search'):
    st.html('''<style>
    [data-testid="stElementContainer"]:has(iframe[title="components.product_search.tesph_product_search"]) {
      position:relative; height:52px !important; min-height:52px !important; overflow:visible !important; z-index:100;
    }
    iframe[title="components.product_search.tesph_product_search"] {
      position:absolute !important; top:0; left:0; width:100%; z-index:100;
    }
    </style>''')
    return _component(options=options, reset=reset, default={'query': '', 'key': None}, key=f'{key}_{reset}')

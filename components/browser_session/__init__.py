"""Same-origin browser storage bridge; never stores passwords."""
from pathlib import Path
import streamlit.components.v1 as components
_component = components.declare_component("tesph_browser_session", path=str(Path(__file__).parent / "frontend"))

def browser_session(command=None):
    return _component(command=command, default=None, key="browser_session_bridge")

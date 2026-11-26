"""Shared operational storage location, independent of Streamlit."""
from pathlib import Path

RUNTIME_DIR = Path('runtime_data')
OPERATIONAL_DB_PATH = RUNTIME_DIR / 'app_account.db'

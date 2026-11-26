"""Expose input dates, identity, and unassessed stock without inventing risk."""
from contextlib import closing
from datetime import date
from pathlib import Path
import pandas as pd
import streamlit as st
from utils import state
from utils.runtime_paths import OPERATIONAL_DB_PATH
from utils.release_presentation import item_code_label, public_export
from utils.product_history_forecast import search_catalog


def validated_snapshot_options(
    active_date: date | None,
    *,
    db_path: Path | str = OPERATIONAL_DB_PATH,
) -> tuple[dict[str, tuple[date, str | None]], str]:
    """Return compatible validated snapshot date options ``{label: (date, snapshot_id)}``.

    Queries persisted validated snapshots that also have ready analytical bundles for
    the active dataset and dependency version, ensuring ``active_date`` is represented
    even for in-memory/synthetic runs. Never fabricates or hardcodes dates.
    """
    owner = st.session_state.get("authenticated_username")
    dataset_id = st.session_state.get("active_dataset_id")
    active_snapshot_id = st.session_state.get("inventory_snapshot_id")

    by_date: dict[date, str | None] = {}
    db = Path(db_path)
    if owner and dataset_id and db.is_file():
        try:
            from utils.inventory_store import _connect
            from utils.recommendation_store import dependency_version

            dep_ver = dependency_version()
            with closing(_connect(db)) as conn:
                rows = conn.execute(
                    "SELECT s.snapshot_id, s.stock_as_of, s.is_active "
                    "FROM inventory_snapshots s "
                    "INNER JOIN recommendation_bundles b "
                    "  ON b.owner_username = s.owner_username "
                    " AND b.dataset_id = s.dataset_id "
                    " AND b.snapshot_id = s.snapshot_id "
                    "WHERE s.owner_username = ? AND s.dataset_id = ? "
                    "  AND s.is_active = 1 AND s.validation_status = 'validated' "
                    "  AND b.dependency_version = ? AND b.status = 'complete' "
                    "ORDER BY s.stock_as_of DESC, s.is_active DESC, s.validated_at DESC",
                    (str(owner), str(dataset_id), str(dep_ver)),
                ).fetchall()
            for row in rows:
                try:
                    snap_date = date.fromisoformat(str(row["stock_as_of"]))
                except ValueError:
                    continue
                if snap_date not in by_date or row["snapshot_id"] == active_snapshot_id:
                    by_date[snap_date] = str(row["snapshot_id"])
        except Exception:
            pass

    if isinstance(active_date, date):
        by_date.setdefault(active_date, active_snapshot_id)

    if not by_date:
        return {}, "Unavailable"

    labels: dict[str, tuple[date, str | None]] = {}
    for d_val in sorted(by_date.keys()):
        labels[f"{d_val:%B %d, %Y}"] = (d_val, by_date[d_val])
    default_label = (
        f"{active_date:%B %d, %Y}"
        if isinstance(active_date, date) and f"{active_date:%B %d, %Y}" in labels
        else next(reversed(labels))
    )
    return labels, default_label

def inventory_options(forecasts, fallback):
    tx = state.get_prepared_transactions()
    required = {'product_key', 'final_base_product_name', 'final_category'}
    if not isinstance(tx, pd.DataFrame) or not required.issubset(tx):
        from utils.search_suggestions import frame_options
        return frame_options(fallback)
    options = search_catalog(tx, forecasts.get('eligibility', pd.DataFrame()))
    mapping = forecasts.get('sku_mapping', pd.DataFrame())
    codes = mapping.dropna(subset=['SKU']).set_index('product_key').SKU.to_dict() if {'SKU', 'product_key'}.issubset(mapping) else {}
    for record in options:
        record['term'] = str(codes.get(record['key'], record['product']))
        record['assessed_sku'] = codes.get(record['key'])
        if record['key'] in codes and str(codes[record['key']]) != record['sku']:
            record['label'] += " / " + item_code_label(codes[record['key']])
    return options

def input_dates(forecasts):
    output = forecasts.get('forecast_output', pd.DataFrame())
    dates = pd.to_datetime(output.get('Time', pd.Series(dtype='datetime64[ns]')), errors='coerce').dropna()
    metadata = state.get_inventory_snapshot_metadata() or {}
    return {'Stock Snapshot Date': metadata.get('stock_as_of', 'Unavailable'),
            'Forecast Start': dates.min().strftime('%Y-%m-%d') if len(dates) else 'Unavailable',
            'Forecast End': dates.max().strftime('%Y-%m-%d') if len(dates) else 'Unavailable'}

def show_input_context(dates):
    from utils.assessment_dates import context_from_dates
    context = context_from_dates(dates)
    st.caption(f"Forecast origin: {context['Forecast Origin']} · Forecast: {context['Forecast Start']} to {context['Forecast End']} · Stock: {context['Stock Snapshot Date']} · Assessment as of: {context['Assessment As Of']}")
    if not context['Operational Date Candidate']:
        st.warning(context['Date Alignment'] + ". Historical values are for research review only, not current stock-out risk or purchasing decisions. Upload complete sales through the stock snapshot date and confirm a current stock balance before acting.")
    return context

def show_unassessed_product(record, forecasts):
    if not record: return
    st.info(f"{record['label']}: {record.get('reason', 'No matching assessed result')}. Missing risk evidence is not zero demand or low risk.")
    review = forecasts.get('inventory_review', pd.DataFrame())
    if 'product_key' in review:
        matched = review.loc[review.product_key.eq(record['key'])]
        if not matched.empty:
            st.caption('Matching uploaded stock rows (unresolved rows are not merged into a stock pool).')
            st.dataframe(public_export(matched), hide_index=True, width='stretch')
        else:
            st.caption('No exact stock-review match is available for this variation.')
    st.page_link('pages/demand_forecast.py', label='Inspect sales history in Sales Forecast')

"""Upload Shopee exports and hand in-memory ETL outputs to presentation pages."""

from __future__ import annotations

import hashlib
from inspect import signature
import io
import re
import tempfile
from datetime import date, datetime, timezone
from pathlib import Path

import pandas as pd
import streamlit as st
from utils.release_presentation import public_export
from utils.dataset_readiness import stock_dataset_ready, dataset_status, refund_dataset_status

from etl_config import InventoryConfig
from etl_inventory import _without_view_metadata, build_inventory_crosswalk, load_current_inventory, validate_current_inventory
from etl_streamlit import run_etl_from_upload
from methodology_config import REPLENISHMENT_CONFIG
import importlib
import mca_refresh

# Streamlit Cloud can briefly retain an already-imported module during a
# deployment. Refresh it once if the newly added UI entry point is absent.
if not hasattr(mca_refresh, "save_return_evidence"):
    importlib.reload(mca_refresh)
save_return_evidence = getattr(mca_refresh, "save_return_evidence", None)

from utils.components import (
    card_header,
    guard_protected_page,
    info_message,
    primary_button,
    persistence_error_state,
    page_eyebrow,
    render_page_shell,
    validation_error_state,
)
from utils.state import (
    DataStatus,
    clear_stock_derived_results,
    clear_stock_dependent_results,
    get_active_dataset_id,
    get_data_status,
    get_etl_validation_report,
    get_forecast_results,
    get_active_dim_product,
    get_inventory_crosswalk,
    get_inventory_validation,
    get_inventory_snapshot_metadata,
    get_stock_upload_feedback,
    get_prepared_transactions,
    get_processed_sales,
    get_reconciliation_summary,
    get_star_schema,
    register_selected_upload,
    set_analytics_results,
    set_forecast_results,
    set_data_status,
    set_etl_active_step,
    set_etl_failure,
    set_etl_results,
    set_inventory_results,
    set_stock_upload_feedback,
)
from utils.stock_diagnostics import stock_stage
from utils.stock_validation import validate_stock_as_of
from utils.icons import icon_svg
from utils import inventory_store


def _transaction_upload_signature(files):
    return tuple((file.name, file.size, hashlib.sha256(file.getvalue()).hexdigest()) for file in (files or []))


def _should_process_transactions(
    uploaded_files,
    has_other_upload: bool,
    previously_processed_signature,
    replace_active: bool,
) -> bool:
    """Avoid rerunning stale transaction selections when another dataset is requested."""
    signature = _transaction_upload_signature(uploaded_files)
    is_new_selection = bool(uploaded_files and signature != previously_processed_signature)
    return bool(
        uploaded_files
        and (not has_other_upload or is_new_selection or replace_active)
    )


def _parse_explicit_snapshot_date(value):
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    if not isinstance(value, str):
        return None
    value = value.strip()
    for date_format in (
        "%Y-%m-%d", "%Y%m%d", "%Y/%m/%d", "%Y_%m_%d",
        "%Y-%m-%d %H:%M:%S", "%Y-%m-%dT%H:%M:%S",
        "%B %d, %Y", "%b %d, %Y",
    ):
        try:
            return datetime.strptime(value, date_format).date()
        except ValueError:
            continue
    return None


def _snapshot_date_from_filename(filename: str):
    matches = re.findall(r"(?<!\d)(\d{4}-\d{2}-\d{2}|\d{4}_\d{2}_\d{2}|\d{8})(?!\d)", filename)
    dates = set()
    for match in matches:
        parsed = _parse_explicit_snapshot_date(match.replace("_", "-"))
        if parsed is None and len(match) == 8:
            parsed = _parse_explicit_snapshot_date(f"{match[:4]}-{match[4:6]}-{match[6:]}")
        if parsed is not None:
            dates.add(parsed)
    if len(dates) == 1:
        return next(iter(dates)), False
    return None, len(dates) > 1


def _detect_stock_snapshot_date(upload):
    """Inspect explicit workbook date fields first, then an unambiguous filename date."""
    from openpyxl import load_workbook

    workbook_dates = set()
    workbook = None
    try:
        source = io.BytesIO(upload.getvalue())
        with _without_view_metadata(source) as sanitized:
            workbook = load_workbook(sanitized, read_only=True, data_only=True)
            explicit_headers = {
                "snapshotdate", "stocksnapshotdate", "snapshotasofdate",
                "stocksnapshotasofdate", "asofdate", "stockasofdate",
            }
            for sheet in workbook.worksheets:
                sheet.reset_dimensions()
                date_columns = set()
                for row in sheet.iter_rows(values_only=True):
                    cells = tuple(row)
                    for index, value in enumerate(cells):
                        if not isinstance(value, str):
                            continue
                        normalized = re.sub(r"[^a-z0-9]", "", value.casefold())
                        if normalized not in explicit_headers:
                            continue
                        date_columns.add(index)
                        for nearby in cells[index + 1:index + 4]:
                            parsed = _parse_explicit_snapshot_date(nearby)
                            if parsed is not None:
                                workbook_dates.add(parsed)
                    for index in date_columns:
                        if index < len(cells):
                            parsed = _parse_explicit_snapshot_date(cells[index])
                            if parsed is not None:
                                workbook_dates.add(parsed)
    except Exception:
        # An unreadable metadata workbook falls back to the filename; inventory
        # validation itself remains responsible for reporting workbook errors.
        workbook_dates = set()
    finally:
        if workbook is not None:
            workbook.close()

    filename_date, filename_conflict = _snapshot_date_from_filename(upload.name)
    if len(workbook_dates) > 1:
        return None, "conflict"
    workbook_date = next(iter(workbook_dates), None)
    if workbook_date is not None and filename_date is not None and workbook_date != filename_date:
        return None, "conflict"
    if filename_conflict:
        return None, "conflict"
    if workbook_date is not None:
        return workbook_date, "workbook"
    if filename_date is not None:
        return filename_date, "filename"
    return None, "missing"


def _stock_upload_identity(upload):
    if upload is None:
        return None
    file_id = getattr(upload, "file_id", None)
    if file_id:
        return upload.name, upload.size, str(file_id)
    return upload.name, upload.size, hashlib.sha256(upload.getvalue()).hexdigest()


def _stock_mapping_dependencies_ready() -> bool:
    transactions = get_prepared_transactions()
    products = get_active_dim_product()
    return bool(
        get_data_status() is DataStatus.DATA_READY
        and isinstance(transactions, pd.DataFrame)
        and not transactions.empty
        and isinstance(products, pd.DataFrame)
        and not products.empty
    )


def render_return_refund_upload(upload, process_requested: bool = False):
    """Explicitly activate the conditionally approved three-criterion workflow."""
    from datetime import date
    import io
    import zipfile
    from three_criterion_mca import Coverage

    def read_refund_csv(stream):
        first_line = stream.readline(256).rstrip(b"\r\n").removeprefix(b"\xef\xbb\xbf")
        if first_line == b"version https://git-lfs.github.com/spec/v1":
            raise ValueError(
                "The refund CSV is a Git LFS pointer. Run 'git lfs pull' in the checkout, "
                "then upload the resolved prepared_return_refund_backend.csv or a ZIP containing it. "
                "Confirmed coverage dates without a valid evidence file cannot establish a zero return rate."
            )
        stream.seek(0)
        return pd.read_csv(stream, dtype=str, keep_default_na=False)

    if save_return_evidence is None:
        st.error("Refund validation is temporarily unavailable because the deployed files are out of sync. Reboot the app after deploying the complete TESPH_DSS branch. Your saved data has not been changed.")
        return
    if message := st.session_state.pop("_return_upload_success", None):
        st.success(message)
    if message := st.session_state.pop("_return_refresh_pending", None):
        st.info(message)
    with st.expander(
        "Return/Refund Validation Details",
        key="return_validation_details",
        on_change="rerun",
    ):
        from mca_refresh import review_path
        from return_refund_store import load_request_review, load_upload_summary
        saved_summary = load_upload_summary(review_path())
        if saved_summary:
            st.caption(f"Persisted evidence: {saved_summary['requests']:,} distinct return/refund requests.")
            if saved_summary['unresolved_lines']:
                st.warning(f"{saved_summary['unresolved_lines']:,} request lines have unresolved source statuses or disputes. They are excluded from counted refunded units; update the source evidence when resolved and validate it again.")
            saved_review = load_request_review(review_path())
            if not saved_review.empty:
                if saved_summary['counted_units'] is None:
                    st.caption("The saved review is historical; validate evidence against the active data before using its totals.")
                st.download_button("Download return/refund request review", public_export(saved_review).to_csv(index=False),
                    file_name="return_refund_request_review.csv", mime="text/csv", on_click="ignore")
        _tx_exist = get_prepared_transactions()
        _def_start = date.today()
        _def_end = _def_start
        _tx_start, _tx_end = _transaction_date_bounds(_tx_exist)
        if _tx_start is not None and _tx_end is not None:
            _def_start, _def_end = _tx_start, _tx_end
        _return_dependencies_ready = _tx_exist is not None and not _tx_exist.empty
        if not _return_dependencies_ready:
            st.info("Process sales transaction data before validating return/refund evidence.")
        else:
            st.caption("Refund evidence can be validated and saved without stock or forecasts. Product priorities refresh when their required inputs are available.")
        with st.container(key="return_coverage", border=False):
            st.markdown(
                '<span class="return-coverage-form-anchor"></span>',
                unsafe_allow_html=True,
            )
            def saved_date(field, fallback):
                try:
                    return date.fromisoformat(saved_summary["coverage"][field]) if saved_summary else fallback
                except (KeyError, TypeError, ValueError):
                    return fallback
            a, b, c = st.columns(3)
            start = a.date_input("Order-date assessment start", saved_date("order_start", _def_start), key="return_order_start")
            end = b.date_input("Order-date assessment end", saved_date("order_end", _def_end), key="return_order_end")
            request_start = c.date_input("Request-date coverage start", saved_date("request_start", _def_start), key="return_request_start")
            request_end = a.date_input("Request-date coverage end", saved_date("request_end", _def_end), key="return_request_end")
            export_start = b.date_input("Export request dates: first", saved_date("export_start", _def_start), key="return_export_start")
            export_end = c.date_input("Export request dates: last", saved_date("export_end", _def_end), key="return_export_end")
            # Confirm the exact file and coverage shown, rather than a previous
            # upload. This runs before the checkbox is instantiated on each rerun.
            file_identity = (
                (upload.name, hashlib.sha256(upload.getvalue()).hexdigest())
                if upload is not None else None
            )
            confirmation_scope = (
                file_identity, start, end, request_start, request_end,
                export_start, export_end,
                st.session_state.get("active_dataset_id"),
                st.session_state.get("inventory_snapshot_id"),
            )
            if st.session_state.get("_return_confirmation_scope") != confirmation_scope:
                st.session_state["return_coverage_confirmed"] = False
                st.session_state["_return_confirmation_scope"] = confirmation_scope
            file_selected = bool(
                upload is not None
                and upload.name.lower().endswith((".csv", ".zip"))
                and upload.size > 0
            )
            coverage_valid = True
            try:
                Coverage(*(str(value) for value in (
                    start, end, request_start, request_end, export_start, export_end
                )), established=True).validate()
            except ValueError:
                coverage_valid = False
            established = st.checkbox(
                "I confirm the date coverage is complete and accurate for the selected period.",
                key="return_coverage_confirmed",
                help="Include empty monthly files in coverage. Requests after the selected period are excluded.",
            )
            can_validate = bool(
                file_selected and established and coverage_valid and _return_dependencies_ready
            )
            submitted = st.button(
                "Validate Return/Refund Data",
                key="validate_return_refund",
                type="primary",
                disabled=not can_validate,
                width="stretch",
            )
        if can_validate and (submitted or (process_requested and upload is not None)):
            # A hot reload can replace this page while retaining an older
            # utils.state module. Check the bound helper before changing data.
            if "preserve_forecast" not in signature(clear_stock_derived_results).parameters:
                st.error(
                    "Refund validation is paused because the running app modules are out of sync. "
                    "Ask the deployment maintainer to check the revision and restart the app. "
                    "This attempt did not change saved refund evidence."
                )
                return
            try:
                if upload is None:
                    raise ValueError("Select the cleaned return/refund CSV or ZIP.")
                tx = get_prepared_transactions()
                if not established:
                    raise ValueError("Confirm that coverage is complete, including empty monthly files and later requests outside this assessment.")
                with stock_stage("parse_refund_evidence", upload_bytes=upload.size):
                    if upload.name.lower().endswith(".zip"):
                        with zipfile.ZipFile(io.BytesIO(upload.getvalue())) as archive:
                            matches = [n for n in archive.namelist() if n.endswith("prepared_return_refund_backend.csv")]
                            if len(matches) != 1:
                                raise ValueError("ZIP must contain exactly one prepared_return_refund_backend.csv.")
                            if archive.getinfo(matches[0]).file_size > 100 * 1024 * 1024:
                                raise ValueError("Return/refund CSV exceeds the 100 MB limit.")
                            with archive.open(matches[0]) as stream:
                                data = read_refund_csv(stream)
                    else:
                        data = read_refund_csv(io.BytesIO(upload.getvalue()))
                coverage = Coverage(*(str(x) for x in (start, end, request_start, request_end, export_start, export_end)),
                                    established=established)
                with stock_stage("save_refund_evidence", transaction_rows=len(tx), refund_rows=len(data)):
                    save_return_evidence(tx, data, coverage)
            except Exception as exc:
                st.error(f"Return/refund evidence was not saved: {exc}")
                return

            try:
                with stock_stage("publish_refund_session"):
                    clear_stock_derived_results(preserve_forecast=True)
                    pending = (
                        "Open Product Priorities or Inventory Risk to prepare any pending stock-linked outputs."
                        if get_inventory_snapshot_metadata()
                        else "Validate stock inventory before generating stock-linked forecasts and product priorities."
                    )
                    st.session_state["three_criterion_active"] = True
                    st.session_state["last_return_refund_upload_at"] = datetime.now(timezone.utc).isoformat()
                    st.session_state["return_refund_processed_file"] = f"{upload.name}:{hashlib.sha256(upload.getvalue()).hexdigest()}"
                    st.session_state["_return_upload_success"] = "Return/refund evidence validated and saved."
                    st.session_state["_return_refresh_pending"] = pending
            except Exception:
                st.warning(
                    "Return/refund evidence was saved, but this session could not refresh. "
                    "Refresh the page to verify the saved evidence before submitting again."
                )
                return
            st.rerun()



def _latest_transaction_date(transactions: pd.DataFrame | None):
    """Return the latest ETL transaction date for the TA-approved stock-date fallback."""
    return _transaction_date_bounds(transactions)[1]


def _transaction_date_bounds(transactions: pd.DataFrame | None):
    """Cache the active transaction date range for upload-panel defaults."""
    if transactions is None or transactions.empty or "order_date" not in transactions.columns:
        return None, None
    cache_key = (get_active_dataset_id(), id(transactions))
    cached = st.session_state.get("_data_upload_transaction_date_bounds")
    if cached and cached.get("key") == cache_key:
        return cached["start"], cached["end"]
    dates = pd.to_datetime(transactions["order_date"], errors="coerce").dropna()
    bounds = (dates.min().date(), dates.max().date()) if not dates.empty else (None, None)
    st.session_state["_data_upload_transaction_date_bounds"] = {
        "key": cache_key,
        "start": bounds[0],
        "end": bounds[1],
    }
    return bounds



def process_stock_upload(file_bytes: bytes, filename: str, stock_as_of, dim_product, *, stock_definition_confirmed=False):
    """Process a stock export using the existing inventory ETL functions."""
    suffix = Path(filename).suffix
    with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp:
        tmp.write(file_bytes)
        temp_path = Path(tmp.name)
    try:
        config = InventoryConfig(
            source_path=temp_path,
            stock_as_of=stock_as_of,
            stock_definition_confirmed=stock_definition_confirmed,
        )
        with stock_stage("parse_and_validate_xlsx", workbook_bytes=len(file_bytes)) as stage:
            inventory = load_current_inventory(config)
            validation = validate_current_inventory(inventory, config)
            stage["stock_shape"] = inventory.shape
        if not validation.get("valid", False):
            return inventory, None, validation
        with stock_stage("inventory_crosswalk", stock_rows=len(inventory), catalog_rows=len(dim_product)) as stage:
            crosswalk = build_inventory_crosswalk(inventory, dim_product, config)
            stage["crosswalk_rows"] = len(crosswalk)
        return inventory, crosswalk, validation
    finally:
        try:
            temp_path.unlink()
        except OSError:
            pass


def _validation_issues(report, fallback: str | None = None) -> list[str]:
    """Translate structured ETL detail into clear, non-technical user actions."""
    issues = list(report.errors)
    for step in report.step_results:
        if not step.success:
            invalid_values = step.details.get("invalid_values") if step.details else None
            if invalid_values:
                for item in invalid_values[:5]:
                    issues.append(
                        f"Row {item.get('row', '?')}: {item.get('column', 'field')} "
                        f"must be a valid {item.get('expected_type', 'value')}."
                    )
            else:
                issues.append(step.message.split("\n\n**Technical detail:")[0])
    if fallback:
        match = re.search(r"Missing required column:\s*([^\n]+)", fallback)
        if match:
            issues.append(f"Missing required column: {match.group(1)}")
    return list(dict.fromkeys(issue for issue in issues if issue))


def _render_inventory_mapping_diagnostics() -> None:
    """Render an expandable breakdown of inventory crosswalk and SKU eligibility."""
    crosswalk = get_inventory_crosswalk()
    if crosswalk is None or getattr(crosswalk, "empty", True) or "match_status" not in crosswalk.columns:
        return
    total_rows = len(crosswalk)
    candidate_rows = int(crosswalk["match_status"].eq("candidate").sum())
    unmatched_rows = int(crosswalk["match_status"].eq("unmatched").sum())
    conflict_rows = int(crosswalk["match_status"].eq("review_required").sum())

    forecasts = get_forecast_results() or {}
    sku_mapping = forecasts.get("sku_mapping")
    inv_review = forecasts.get("inventory_review")
    eligibility = forecasts.get("eligibility")
    active_skus = (
        int(sku_mapping["active"].eq(True).sum())
        if isinstance(sku_mapping, pd.DataFrame) and "active" in sku_mapping.columns
        else 0
    )
    forecast_output = forecasts.get("forecast_output")
    forecasted_skus = (
        int(forecast_output["SKU"].nunique())
        if isinstance(forecast_output, pd.DataFrame) and "SKU" in forecast_output.columns
        else 0
    )

    with st.expander("Inventory Mapping & Forecast Eligibility Breakdown", expanded=False):
        st.caption(
            "Detailed audit of how the uploaded stock snapshot maps to the active sales catalog "
            "and why specific rows are admitted or excluded from product-level forecasting."
        )
        c1, c2, c3, c4 = st.columns(4)
        c1.metric("Mapped Products", f"{candidate_rows:,} / {total_rows:,}")
        c2.metric("No historical match", f"{unmatched_rows:,}")
        c3.metric("Mapping Conflicts", f"{conflict_rows:,}")
        forecast_prepared = isinstance(sku_mapping, pd.DataFrame)
        c4.metric("Mapped / Forecasted Products",
                  f"{active_skus:,} / {forecasted_skus:,}" if forecast_prepared else "Pending")

        lines = [
            f"- **Safely Mapped Product Rows (`candidate`)**: **{candidate_rows:,}** row(s) uniquely matched a historical product in `dim_product` without conflicts.",
            f"- **Unmatched Catalog Rows (`unmatched`)**: **{unmatched_rows:,}** row(s) exist in the Shopee stock sheet but could not be linked to a historical product variation.",
            f"- **Conflict Rows Requiring Review (`review_required`)**: **{conflict_rows:,}** row(s) have ambiguous mappings (e.g. duplicate product/variation names, reused seller item codes across variations, or multiple historical candidates).",
        ]
        if forecast_prepared:
            lines.append(
                f"- **Analysis identities**: {active_skus:,} products have accepted stock mappings. "
                "Products with blank seller item codes may have verified internal analysis identities; these are not seller item codes."
            )
        if isinstance(eligibility, pd.DataFrame) and "Reason" in eligibility.columns:
            short_hist = int(eligibility["Reason"].eq("Insufficient history for training and holdout horizon").sum())
            if short_hist > 0:
                lines.append(
                    f"- **Forecast Horizon History Requirement (>= 44 days)**: Out of {active_skus:,} active mapped products, **{forecasted_skus:,}** product(s) met the minimum 37-day training + 7-day holdout span, while **{short_hist:,}** product(s) were excluded due to insufficient historical span."
                )
        st.markdown("\n".join(lines))


def _render_stock_feedback() -> None:
    """Render the persisted outcome after the stock workflow's publication rerun."""
    feedback = get_stock_upload_feedback()
    if not feedback:
        return
    message = feedback["message"]
    details = feedback.get("details", ())
    if feedback["level"] == "success":
        st.success(message)
    elif feedback["level"] == "warning":
        st.warning(message)
    else:
        st.error(message)
    for detail in details:
        if detail.startswith("**") and "inventory rows need review**" in detail:
            st.warning(detail)
        else:
            st.caption(detail)

def _render_validation_results(report) -> None:
    """Render the complete ETL validation report supplied by the orchestrator."""

    # Summary metrics
    cols = st.columns(4)

    for column, label, value in zip(
        cols,
        ("Rows processed", "Duplicates found", "Missing values", "Type issues"),
        (
            report.row_count,
            report.duplicate_count,
            report.missing_value_count,
            report.data_type_issues,
        ),
        strict=True,
    ):
        with column:
            st.metric(label, f"{value:,}")

    # Validation checks
    st.markdown(
        '<div class="validation-cards-start"></div>',
        unsafe_allow_html=True,
    )

    step_columns = st.columns(len(report.step_results))

    for column, step in zip(
        step_columns,
        report.step_results,
        strict=True,
    ):
        with column:
            status_text = "Passed" if step.success else "Needs attention"

            message = step.message.split(
                "\n\n**Technical detail:"
            )[0]

            card_html = (
                '<div class="validation-card">'
                '<div class="validation-card-header">'
                f'<div class="validation-card-title">{step.step_name}</div>'
                f'<div class="validation-card-status">{status_text}</div>'
                '</div>'
                f'<div class="validation-card-info">{message}</div>'
                '</div>'
            )

            st.markdown(
                card_html,
                unsafe_allow_html=True,
            )

    # Warnings
    if report.warnings:
        with st.expander(
            f"{len(report.warnings)} validation warning(s)",
            expanded=False,
        ):
            for warning in report.warnings:
                info_message(warning)


def _render_etl_pipeline(message: str | None = None) -> None:
    status = get_data_status()
    steps = (
        ("Upload Data", "Add your files"),
        ("Process & Validate", "Check and prepare data"),
        ("Data Ready", "Use the data for insights"),
    )
    active = (
        len(steps)
        if status is DataStatus.DATA_READY
        else 1
        if status is DataStatus.PROCESSING
        else 0
    )
    nodes = []
    for index, (title, subtitle) in enumerate(steps):
        state = "complete" if index < active else "current" if index == active else "upcoming"
        number = icon_svg("check_circle", size=17, color="#FFFFFF") if index < active else str(index + 1)
        nodes.append(
            f'<div class="business-progress-step {state}">'
            f'<span class="business-progress-number">{number}</span>'
            f'<span class="business-progress-copy"><b>{title}</b><small>{subtitle}</small></span>'
            '</div>'
        )
        if index < len(steps) - 1:
            line_state = " complete" if index < active else ""
            nodes.append(
                f'<span class="business-progress-line{line_state}"></span>'
            )
    st.markdown(
        '<div class="business-progress-card"><div class="business-progress-steps">'
        + "".join(nodes)
        + '</div>'
        + (f'<div class="business-progress-message">{message}</div>' if message and status is DataStatus.PROCESSING else "")
        + '</div>',
        unsafe_allow_html=True,
    )


guard_protected_page()
inventory_snapshot_metadata = get_inventory_snapshot_metadata()
render_page_shell("Upload & Manage Data", "Data Management")

st.markdown(
    """
    <style>
    .st-key-processed_sales_panel { margin-top: 1rem !important; }
    .data-prep-card { border:1px solid #E4DDD2; border-radius:8px; background:#fff; padding:1rem; margin-bottom:.75rem; }
    .data-prep-card h3.data-prep-card-title { margin:0 0 .75rem !important; color:#22201D !important; font-size:.9rem !important; font-weight:700 !important; line-height:1.25 !important; }
    .data-prep-status { display:flex; align-items:center; justify-content:space-between; gap:.5rem; padding:.55rem 0; border-bottom:1px solid #F0ECE6; font-size:.8rem; }
    .data-prep-status > span { flex:1 1 auto; min-width:0; text-align:left; overflow-wrap:break-word; }
    .data-prep-status > b { min-width:0; max-width:65%; text-align:right; overflow-wrap:break-word; }
    .data-prep-status > b[class^="dataset-status-"] { flex:0 0 auto; max-width:100%; white-space:nowrap; }
    .data-prep-status:last-child { border:0; }
    .data-prep-status .dataset-status-ready { display:inline-flex; align-items:center; gap:.3rem; padding:.16rem .55rem; border:1px solid #C7E4CE; border-radius:999px; background:#EAF6ED; color:#277342; font-size:.72rem; font-weight:700; line-height:1.1; }
    .data-prep-status .dataset-status-not-uploaded { display:inline-flex; align-items:center; gap:.3rem; padding:.16rem .55rem; border:1px solid #DDD9D2; border-radius:999px; background:#F3F2F0; color:#77736D; font-size:.72rem; font-weight:700; line-height:1.1; }
    .data-prep-status .dataset-status-needs-review { display:inline-flex; align-items:center; gap:.3rem; padding:.16rem .55rem; border:1px solid #C5DDF2; border-radius:999px; background:#EDF6FD; color:#28679A; font-size:.72rem; font-weight:700; line-height:1.1; }
    .st-key-validate_stock button:disabled,
    .st-key-validate_stock button:disabled:hover,
    .st-key-process_dataset button:disabled,
    .st-key-process_dataset button:disabled:hover,
    .st-key-clear_transaction_files button:disabled,
    .st-key-clear_transaction_files button:disabled:hover,
    .st-key-validate_return_refund button:disabled,
    .st-key-validate_return_refund button:disabled:hover { border-color:#D1D5DB !important; background:#fcfcfc !important; color:#858B94 !important; box-shadow:none !important; cursor:not-allowed !important; }
    [data-testid="stElementContainer"]:has(.return-coverage-form-anchor) { display:none !important; }
    .st-key-return_coverage,
    .st-key-return_coverage [data-testid="stForm"],
    [data-testid="stForm"].st-key-return_coverage,
    [data-testid="stForm"]:has(.return-coverage-form-anchor),
    [data-testid="stForm"]:has(.return-coverage-form-anchor) > div,
    [data-testid="stForm"]:has(.return-coverage-form-anchor) [data-testid="stVerticalBlockBorderWrapper"] {
        background:transparent !important;
        border:0 !important;
        box-shadow:none !important;
    }
    .st-key-return_coverage [data-testid="stForm"],
    [data-testid="stForm"]:has(.return-coverage-form-anchor) > div,
    [data-testid="stForm"]:has(.return-coverage-form-anchor) [data-testid="stVerticalBlockBorderWrapper"] {
        padding:0 !important;
    }
    .st-key-return_coverage .st-key-validate_return_refund button { width:100% !important; min-height:2.65rem !important; margin-top:.35rem !important; }
    .data-prep-note { border:1px solid #F1D99A; border-radius:8px; background:#FFF5D6; padding:.85rem; color:#625C54; font-size:.8rem; line-height:1.5; }
    .upload-row-content { display:flex; flex-direction:column; transform:translateY(-.95rem); }
    .upload-row-label { display:flex; align-items:center; gap:.65rem; margin-left:.45rem; }
    .upload-row-icon { display:inline-grid; place-items:center; width:2.8rem; height:2.8rem; flex:0 0 2.8rem; border-radius:8px; background:#FFF1C9; color:#B77908; transform:translateY(1rem); }
    .upload-row-title { color:#22201D; font-size:.88rem; font-weight:800; }
    p.upload-row-copy { margin:0 0 0 3.9rem !important; color:#625C54 !important; font-size:.72rem !important; line-height:1.35 !important; }
    .business-progress-card { border:1px solid #E4DDD2; border-radius:10px; background:#fff; padding:1rem 1.25rem; margin:.75rem 0 1.1rem; }
    .card-header.upload-card-header .card-title { font-size:1.2rem !important; }
    .card-header.upload-card-header .section-description { margin:.16rem 0 0 !important; }
    .business-progress-steps { display:flex; align-items:center; width:100%; max-width:none; margin:0 auto; }
    .business-progress-step { display:flex; align-items:center; justify-content:flex-start; flex:0 0 auto; min-width:0; }
    .business-progress-number { display:grid; place-items:center; width:2.15rem; height:2.15rem; flex:0 0 2.15rem; border:1.5px solid #BFC9C0; border-radius:50%; color:#53625A; background:#fff; font-size:.88rem; font-weight:750; }
    .business-progress-copy { display:flex; flex-direction:column; margin-left:.65rem; white-space:nowrap; }
    .business-progress-copy b { color:#22201D; font-size:.82rem; }
    .business-progress-copy small { color:#81786D; font-size:.72rem; margin-top:.1rem; }
    .business-progress-step.current .business-progress-number,
    .business-progress-step.complete .business-progress-number { border-color:#37845B; background:#37845B; color:#fff; }
    .business-progress-step.current .business-progress-copy b,
    .business-progress-step.complete .business-progress-copy b { color:#286744; }
    .business-progress-line { height:2px; flex:1 1 auto; min-width:1rem; margin:0 1rem; background:#DCE5DE; }
    .business-progress-line.complete { background:#37845B; }
    .business-progress-message { margin:.7rem 0 0; color:#53625A; font-size:.75rem; text-align:center; }
    @media (max-width:700px) { .business-progress-card { padding:.8rem .55rem; } .business-progress-copy { margin-left:.35rem; white-space:normal; } .business-progress-copy b { font-size:.68rem; } .business-progress-copy small { font-size:.62rem; } .business-progress-line { margin:0 .35rem; min-width:.4rem; } .business-progress-number { width:1.8rem; height:1.8rem; flex-basis:1.8rem; } }
    div[data-testid="stFileUploader"] { margin:0 !important; padding:.25rem !important; border-radius:7px; }
    div[data-testid="stFileUploader"] section { padding:0 !important; }
    div[data-testid="stFileUploaderDropzone"] { min-height:3rem !important; padding:.4rem .55rem !important; }
    /* Upload & Manage Data — reference-aligned, presentation-only */
    .du-hero{display:flex;align-items:center;gap:18px;margin:0 0 18px;padding:4px 0 2px}
    .du-hero-icon{width:67px;height:67px;flex:0 0 67px;border-radius:15px;background:linear-gradient(145deg,#f9d57d,#edac2e);color:white;display:grid;place-items:center}
    .du-hero-copy{display:flex;flex-direction:column;justify-content:center;gap:5px;min-width:0}
    .du-hero h1{font-size:30px!important;font-weight:800!important;line-height:1.17!important;margin:0!important;padding:0!important;color:#101b32!important}
    .du-hero p{font-size:13px!important;line-height:1.4!important;margin:0!important;padding:0!important;color:#33425b!important}
    .business-progress-card{border:1px solid #eee7dd!important;border-radius:16px!important;padding:22px 28px!important;margin:0 0 19px!important;box-shadow:0 3px 11px #644b2310!important}
    .business-progress-step{align-items:center!important;gap:12px!important}
    .business-progress-number{width:38px!important;height:38px!important;flex-basis:38px!important;border:0!important;background:#e9f5eb!important;color:#23773c!important}
    .business-progress-step.complete .business-progress-number{background:#1e9a43!important;color:white!important}
    .business-progress-copy{margin-left:0!important;gap:4px}
    .business-progress-copy b{font-size:14px!important;line-height:1.2!important;color:#101b32!important}
    .business-progress-copy small{font-size:12px!important;line-height:1.3!important;color:#33425b!important;margin-top:0!important}
    .business-progress-line{background:#e4e7e4!important;margin:0 28px!important}
    .business-progress-line.complete{background:#159d3b!important}
    .du-section-head{display:flex;align-items:center;gap:15px;margin:0 0 13px}
    .du-section-icon{flex:0 0 47px;width:47px;height:47px;display:flex;align-items:center;justify-content:center;color:#c58300}
    .du-section-copy{display:flex;flex-direction:column;justify-content:center;gap:5px;min-width:0}
    .du-section-copy h3{font-size:19px!important;font-weight:800!important;line-height:1.2!important;color:#101b32!important;margin:0!important}
    .du-section-copy p{font-size:12px!important;line-height:1.4!important;color:#34435b!important;margin:0!important}
    .st-key-du_upload_panel{border:1px solid #eee7de;border-radius:17px;background:#fff;padding:15px 13px!important;box-shadow:0 4px 12px #6046200b}
    .st-key-du_upload_panel [data-testid="stVerticalBlock"]{gap:10px!important}
    .st-key-du_transaction_card,.st-key-du_stock_card,.st-key-du_return_card{border:1px solid #eee7df!important;border-radius:15px!important;padding:14px 14px 10px!important;background:#fff!important;box-shadow:0 3px 9px #55391409}
    .upload-row-content{transform:none!important;justify-content:center;min-height:65px}
    .upload-row-label{gap:14px!important;margin-left:0!important;align-items:center!important}
    .upload-row-icon{transform:none!important;width:55px!important;height:55px!important;flex-basis:55px!important;border-radius:13px!important;background:linear-gradient(145deg,#fff7e8,#fff0d4)!important}
    .upload-row-title{font-size:15px!important;color:#101b32!important;line-height:1.2!important}
    p.upload-row-copy{margin:-13px 0 0 69px!important;max-width:220px;color:#46516a!important;font-size:12px!important;line-height:1.5!important}
    .st-key-du_transaction_card [data-testid="stFileUploaderDropzone"],.st-key-du_stock_card [data-testid="stFileUploaderDropzone"],.st-key-du_return_card [data-testid="stFileUploaderDropzone"]{min-height:85px!important;border:1px dashed #cbbdb1!important;border-radius:11px!important;background:#fffdfb!important}
    .data-prep-card{border:1px solid #eee5da!important;border-radius:16px!important;padding:15px 17px!important;margin:0 0 17px!important;box-shadow:0 3px 10px #5e421c0b!important}
    .data-prep-card h3.data-prep-card-title{font-size:18px!important;line-height:1.2!important;margin:0!important;color:#101b32!important}
    .du-side-heading{display:flex;align-items:center;gap:12px;margin-bottom:13px}
    .du-side-heading-icon{width:43px;flex:0 0 43px;display:grid;place-items:center;color:#c88a09}
    .du-side-heading-copy{display:flex;flex-direction:column;justify-content:center;gap:4px;min-width:0}
    .du-side-heading-copy p{font-size:11px!important;line-height:1.35!important;color:#43506a!important;margin:0!important}
    .data-prep-status{padding:10px 0!important;font-size:12px!important;gap:8px!important}
    .data-prep-status b{font-size:12px!important}
    .data-prep-status .dataset-status-ready{color:#157b32!important;background:#eaf7eb!important;border-color:#d2ecd4!important}
    .data-prep-note{border:1px solid #f2d79c!important;border-radius:15px!important;background:linear-gradient(120deg,#fff9eb,#fff4df)!important;padding:17px 19px!important;font-size:12px!important;line-height:1.55!important;color:#152039!important}
    .du-note-heading{display:flex;align-items:center;gap:11px;margin-bottom:7px;font-size:17px;color:#59370a;font-weight:800}
    .du-note-heading svg{color:#bc7c00;flex-shrink:0}
    .du-note-copy{padding-left:36px}
    /* Consistent icon/title/subtitle geometry for all upload page sections. */
    .du-section-head,.du-side-heading{display:flex!important;align-items:center!important;gap:14px!important}
    .du-section-icon,.du-side-heading-icon{display:flex!important;align-items:center!important;justify-content:center!important;align-self:center!important;flex-shrink:0!important}
    .du-section-icon{width:47px!important;flex-basis:47px!important}
    .du-side-heading-icon{width:43px!important;flex-basis:43px!important}
    .du-section-icon svg,.du-side-heading-icon svg{display:block!important;flex-shrink:0!important}
    .du-section-copy,.du-side-heading-copy{display:flex!important;flex-direction:column!important;justify-content:center!important;gap:5px!important;min-width:0!important}
    .du-section-copy h3,.du-side-heading-copy h3{margin:0!important;line-height:1.2!important}
    .du-section-copy p,.du-side-heading-copy p{margin:0!important;line-height:1.45!important}
    .upload-row-content{display:flex!important;align-items:center!important;justify-content:center!important;min-height:65px!important;transform:none!important}
    .upload-row-label{display:flex!important;align-items:center!important;gap:14px!important;margin:0!important;width:100%!important}
    .upload-row-icon{display:flex!important;align-items:center!important;justify-content:center!important;align-self:center!important;flex:0 0 55px!important;width:55px!important;height:55px!important;transform:none!important}
    .upload-row-icon svg{display:block!important;flex-shrink:0!important}
    .upload-row-text{display:flex!important;flex-direction:column!important;justify-content:center!important;gap:6px!important;min-width:0!important;flex:1!important}
    .upload-row-title{display:block!important;margin:0!important;line-height:1.25!important}
    p.upload-row-copy{margin:0!important;padding:0!important;max-width:none!important;line-height:1.45!important}
    .du-note-heading{display:flex!important;align-items:center!important;gap:11px!important;line-height:1.25!important;margin:0 0 7px!important}
    .du-note-heading svg{display:block!important;flex:0 0 24px!important;width:24px!important;height:24px!important}
    .du-note-copy{padding-left:35px!important;margin:0!important;line-height:1.5!important}
    @media(max-width:850px){.du-section-head,.du-side-heading{gap:10px!important}.upload-row-label{gap:10px!important}.upload-row-icon{width:45px!important;height:45px!important;flex-basis:45px!important}}
    @media(max-width:850px){.business-progress-card{padding:14px!important}.business-progress-line{margin:0 8px!important}.du-hero h1{font-size:25px!important}.du-hero-icon{width:55px;height:55px;flex-basis:55px}.du-section-icon{flex-basis:37px;width:37px}.du-side-heading-icon{flex-basis:35px;width:35px}}
    /* FINAL UPLOAD ALIGNMENT: identical centered label/upload columns in all three cards. */
    .st-key-du_transaction_card [data-testid="stHorizontalBlock"],
    .st-key-du_stock_card [data-testid="stHorizontalBlock"],
    .st-key-du_return_card [data-testid="stHorizontalBlock"]{
      align-items:center!important;
    }
    .st-key-du_transaction_card [data-testid="stHorizontalBlock"] > [data-testid="stColumn"],
    .st-key-du_stock_card [data-testid="stHorizontalBlock"] > [data-testid="stColumn"],
    .st-key-du_return_card [data-testid="stHorizontalBlock"] > [data-testid="stColumn"]{
      align-self:center!important;
      justify-content:center!important;
      min-height:100px!important;
    }
    .st-key-du_transaction_card .upload-row-content,
    .st-key-du_stock_card .upload-row-content,
    .st-key-du_return_card .upload-row-content{
      display:flex!important;
      align-items:center!important;
      justify-content:flex-start!important;
      min-height:100px!important;
      height:100%!important;
      padding:0!important;
      margin:0!important;
    }
    .st-key-du_transaction_card .upload-row-label,
    .st-key-du_stock_card .upload-row-label,
    .st-key-du_return_card .upload-row-label{
      display:flex!important;
      align-items:center!important;
      gap:16px!important;
      width:100%!important;
    }
    .st-key-du_transaction_card .upload-row-text,
    .st-key-du_stock_card .upload-row-text,
    .st-key-du_return_card .upload-row-text{
      display:flex!important;
      flex-direction:column!important;
      justify-content:center!important;
      gap:7px!important;
      margin:0!important;
      padding:0!important;
    }
    .st-key-du_transaction_card .upload-row-title,
    .st-key-du_stock_card .upload-row-title,
    .st-key-du_return_card .upload-row-title{
      display:block!important;
      font-weight:750!important;
      line-height:1.25!important;
      margin:0!important;
    }
    .st-key-du_transaction_card .upload-row-copy,
    .st-key-du_stock_card .upload-row-copy,
    .st-key-du_return_card .upload-row-copy{
      display:block!important;
      line-height:1.45!important;
      margin:0!important;
      padding:0!important;
    }
    .st-key-du_transaction_card [data-testid="stFileUploader"],
    .st-key-du_stock_card [data-testid="stFileUploader"],
    .st-key-du_return_card [data-testid="stFileUploader"]{
      width:100%!important;
      margin:0!important;
      align-self:center!important;
    }
    .st-key-du_transaction_card [data-testid="stFileUploaderDropzone"],
    .st-key-du_stock_card [data-testid="stFileUploaderDropzone"],
    .st-key-du_return_card [data-testid="stFileUploaderDropzone"]{
      display:flex!important;
      align-items:center!important;
      justify-content:center!important;
      min-height:100px!important;
      margin:0!important;
    }
    /* Common header grid: icon and both text lines share one centered axis. */
    .du-section-head,.du-side-heading{
      display:flex!important;
      align-items:center!important;
      gap:14px!important;
    }
    .du-section-copy,.du-side-heading-copy{
      display:flex!important;
      flex-direction:column!important;
      justify-content:center!important;
      gap:5px!important;
    }
    .du-section-copy h3,.du-side-heading-copy h3,
    .du-section-copy p,.du-side-heading-copy p{margin:0!important}
    .du-note-heading{display:flex!important;align-items:center!important;gap:11px!important}
    .du-note-copy{margin:0!important;padding-left:35px!important}
    @media(max-width:720px){
      .st-key-du_transaction_card [data-testid="stHorizontalBlock"] > [data-testid="stColumn"],
      .st-key-du_stock_card [data-testid="stHorizontalBlock"] > [data-testid="stColumn"],
      .st-key-du_return_card [data-testid="stHorizontalBlock"] > [data-testid="stColumn"]{
        min-height:unset!important;
      }
      .st-key-du_transaction_card .upload-row-content,
      .st-key-du_stock_card .upload-row-content,
      .st-key-du_return_card .upload-row-content{min-height:65px!important}
    }
    </style>
    <div class="du-hero"><div class="du-hero-icon"><svg width="43" height="43" viewBox="0 0 24 24" fill="none" stroke="white" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"><path d="M7 18a5 5 0 0 1-.5-9.9A7 7 0 0 1 20 10a4 4 0 0 1-1 8"/><path d="M12 21V11m-4 4 4-4 4 4"/></svg></div><div class="du-hero-copy">__page_eyebrow__<h1>Upload &amp; Manage Data</h1><p>Upload your Shopee sales and inventory files and keep your store data accurate, complete, and ready for analysis.</p></div></div>
    """.replace("__page_eyebrow__", page_eyebrow(__file__)),
    unsafe_allow_html=True,
)

# Stock validation and its connected analytical refresh complete on a rerun.
# Render the persisted outcome before the controls so it stays adjacent to the
# inventory workflow and is never mistaken for a transaction-upload outcome.
_render_stock_feedback()

etl_pipeline_slot = st.empty()
with etl_pipeline_slot.container():
    _render_etl_pipeline()

_main_column, _side_column = st.columns((2.55, 1), gap="medium", vertical_alignment="top")

st.session_state.setdefault("_transaction_upload_generation", 0)
_transaction_upload_generation = st.session_state[
    "_transaction_upload_generation"
]

process_requested = False
process_stock_requested = bool(st.session_state.pop("_pending_process_stock", False))
process_return_requested = bool(st.session_state.pop("_pending_process_return", False))
upload_payload: list[tuple[bytes, str]] = []
upload_bytes: bytes | None = None
upload_name: str | None = None

with _main_column:
  with st.container(key="du_upload_panel", border=False):
    st.markdown(
        '<div class="du-section-head"><span class="du-section-icon">'
        + icon_svg("database", size=36, color="#C58300")
        + '</span><div class="du-section-copy"><h3>Upload Datasets</h3>'
        '<p>Upload the required files from Shopee to update your sales, inventory, and return records.</p>'
        '</div></div>', unsafe_allow_html=True,
    )
    with st.container(key="du_transaction_card", border=True):
        row_label, row_input = st.columns((1.1, 1.8), gap="medium", vertical_alignment="center")
        with row_label:
            st.markdown(
                '<div class="upload-row-content">'
                '<div class="upload-row-label">'
                f'<span class="upload-row-icon">{icon_svg("file_text", size=22, color="#B77908")}</span>'
                '<span class="upload-row-text"><span class="upload-row-title">Transaction Data</span>'
                '<p class="upload-row-copy">Sales, orders, and product performance data.</p></span></div>'
                '</div>',
                unsafe_allow_html=True,
            )
        with row_input:
            uploaded_files = st.file_uploader("Transaction data files", type=["csv", "xlsx"], accept_multiple_files=True, key=f"transaction_uploader_{_transaction_upload_generation}", help="Select one or more Shopee Seller Centre transaction exports. Multiple files will be merged seamlessly.", label_visibility="collapsed")
        transaction_panel_slot = st.empty()
    with st.container(key="du_stock_card", border=True):
        row_label, row_input = st.columns((1.1, 1.8), gap="medium", vertical_alignment="center")
        with row_label:
            st.markdown(
                '<div class="upload-row-content">'
                '<div class="upload-row-label">'
                f'<span class="upload-row-icon">{icon_svg("database", size=22, color="#B77908")}</span>'
                '<span class="upload-row-text"><span class="upload-row-title">Stock Inventory</span>'
                '<p class="upload-row-copy">Current inventory and product stock levels.</p></span></div>'
                '</div>',
                unsafe_allow_html=True,
            )
        with row_input:
            stock_file = st.file_uploader("Stock inventory file", type=["xlsx"], key="stock_uploader", label_visibility="collapsed")
        stock_panel_slot = st.container(key="stock_upload_details")
        stock_file_identity = _stock_upload_identity(stock_file)
        previous_stock_identity = st.session_state.get("_stock_snapshot_file_identity", object())
        if stock_file_identity != previous_stock_identity:
            if stock_file_identity is None:
                detected_stock_date, detected_stock_date_source = None, "missing"
                st.session_state["_stock_uploaded_at"] = None
            else:
                detection_cache = st.session_state.setdefault("_stock_date_detection_cache", {})
                detection = detection_cache.get(stock_file_identity)
                if detection is None:
                    detection = _detect_stock_snapshot_date(stock_file)
                    detection_cache[stock_file_identity] = detection
                detected_stock_date, detected_stock_date_source = detection
                st.session_state["_stock_uploaded_at"] = datetime.now(timezone.utc).isoformat()
            st.session_state["stock_as_of"] = detected_stock_date
            st.session_state["confirm_stock_as_of"] = False
            st.session_state["confirm_stock_definition"] = False
            st.session_state["confirm_stock_replacement"] = False
            st.session_state["_stock_snapshot_date_source"] = detected_stock_date_source
            st.session_state["_stock_snapshot_file_identity"] = stock_file_identity
    with st.container(key="du_return_card", border=True):
        row_label, row_input = st.columns((1.1, 1.8), gap="medium", vertical_alignment="center")
        with row_label:
            st.markdown(
                '<div class="upload-row-content">'
                '<div class="upload-row-label">'
                f'<span class="upload-row-icon">{icon_svg("refresh_cw", size=22, color="#B77908")}</span>'
                '<span class="upload-row-text"><span class="upload-row-title">Return/Refund Data</span>'
                '<p class="upload-row-copy">Refunded orders and return evidence.</p></span></div>'
                '</div>',
                unsafe_allow_html=True,
            )
        with row_input:
            return_upload = st.file_uploader("Return and refund data file", type=["csv", "zip"], key="return_evidence", label_visibility="collapsed")
        return_panel_slot = st.container(key="return_upload_details")

    if uploaded_files:
        file_names = [f.name for f in uploaded_files]
        register_selected_upload(file_names)
        selection_summary = ", ".join(file_names[:3]) + (f" +{len(file_names) - 3} more" if len(file_names) > 3 else "")
        st.caption(f"{len(file_names)} file(s) selected: {selection_summary}")
        for f in uploaded_files:
            if f.size > 100 * 1024 * 1024:
                st.warning(f"'{f.name}' exceeds 100 MB. Processing is in memory and may take longer than usual.")
    else:
        register_selected_upload(None)

    st.markdown(
        """
        <style>
        .upload-settings-heading { display:flex; align-items:center; gap:.4rem; margin:0 0 .55rem; color:#22201D; font-size:.88rem; font-weight:750; }
        .upload-settings-info { display:inline-flex; align-items:center; color:#81786D; }
        .st-key-transaction_ingestion_mode { margin-bottom:0 !important; }
        .upload-settings-actions { border-top:1px solid #E4DDD2; margin-top:-1rem; padding-top:.8rem; }
        [data-testid="stElementContainer"]:has(.upload-settings-actions) + [data-testid="stHorizontalBlock"] div[data-testid="stButton"] > button { min-height:2.35rem; border-radius:7px; font-size:.78rem; font-weight:700; }
        [data-testid="stElementContainer"]:has(.upload-settings-actions) + [data-testid="stHorizontalBlock"] .st-key-clear_transaction_files button { border-color:#D3C8BA !important; background:#FCFAF6 !important; color:#403A30 !important; }
        [data-testid="stElementContainer"]:has(.upload-settings-actions) + [data-testid="stHorizontalBlock"] .st-key-clear_transaction_files button:hover { border-color:#BFB3A3 !important; background:#F4F0E8 !important; }
        [data-testid="stElementContainer"]:has(.upload-settings-actions) + [data-testid="stHorizontalBlock"] div[data-testid="stButton"] > button[kind="primary"] { background:#D9980F !important; border-color:#D9980F !important; color:#fff !important; }
        [data-testid="stElementContainer"]:has(.upload-settings-actions) + [data-testid="stHorizontalBlock"] div[data-testid="stButton"] > button[kind="primary"]:hover { background:#B77908 !important; border-color:#B77908 !important; }
        .st-key-transaction_ingestion_mode [data-testid="stRadio"] { width:100% !important; }
        .st-key-transaction_ingestion_mode [role="radiogroup"] { display:flex !important; width:100% !important; flex-direction:row !important; justify-content:center !important; gap:1.2rem !important; }
        div[data-testid="stRadio"] label { align-items:flex-start !important; gap:.4rem !important; }
        </style>
        """,
        unsafe_allow_html=True,
    )
    with transaction_panel_slot.container():
      with st.expander("Transaction Data Details", expanded=False):
        st.markdown(
            f'<div class="upload-settings-heading">Upload Mode <span class="upload-settings-info" title="Choose how transaction files update the active dataset.">{icon_svg("info", size=14, color="#81786D")}</span></div>',
            unsafe_allow_html=True,
        )
        ingestion_mode = st.radio(
            "Upload mode", options=["Add to Existing Data", "Replace Existing Data"],
            horizontal=True, label_visibility="collapsed", key="transaction_ingestion_mode",
            help="Append adds new rows to the current dataset without duplicating; Replace clears prior transactions and loads only the uploaded files.",
        )
        replace_active_mode = ingestion_mode == "Replace Existing Data"

        st.markdown('<div class="upload-settings-actions"></div>', unsafe_allow_html=True)
        clear_button_column, action_spacer, action_button = st.columns(
            (.55, 1.35, .6),
            gap="small",
            vertical_alignment="center",
        )
        with clear_button_column:
            if st.button(
                "Clear Files",
                key="clear_transaction_files",
                type="secondary",
                disabled=not uploaded_files,
                help="Clear the selected transaction files without changing active data.",
                icon=":material/refresh:",
            ):
                st.session_state["_transaction_upload_generation"] += 1
                st.rerun()
        with action_button:
            has_transaction_files = bool(uploaded_files and len(uploaded_files) > 0)
            has_stock_file = stock_file is not None
            has_return_file = return_upload is not None
            any_dataset_selected = (
                has_transaction_files or has_stock_file or has_return_file
            )
            process_clicked = st.button(
                "Process Dataset",
                key="process_dataset",
                type="primary",
                disabled=not any_dataset_selected,
                width="stretch",
                help="Process selected datasets in dependency order. Required confirmations and dependencies still apply.",
                icon=":material/database:",
            )

            if process_clicked:
                previously_processed_signature = st.session_state.get(
                    "_processed_transaction_upload_signature"
                )
                # A selected transaction file remains in Streamlit's uploader
                # after ETL. Do not re-run that old selection when the user has
                # since selected stock or return data; process new transactions
                # first, or honor an explicit Replace choice.
                should_process_transactions = _should_process_transactions(
                    uploaded_files,
                    has_stock_file or has_return_file,
                    previously_processed_signature,
                    replace_active_mode,
                )

                if should_process_transactions:
                    # Match the original working flow: pass the current uploader
                    # objects directly into ETL during this button-triggered run.
                    process_requested = True
                    upload_payload = [
                        (file.getvalue(), file.name)
                        for file in uploaded_files
                    ]
                    st.session_state["_pending_process_stock"] = has_stock_file
                    st.session_state["_pending_process_return"] = has_return_file
                else:
                    process_stock_requested = has_stock_file
                    process_return_requested = has_return_file
                    if not has_stock_file and not has_return_file and has_transaction_files:
                        # Re-processing transaction-only uploads remains allowed.
                        process_requested = True
                        upload_payload = [
                            (file.getvalue(), file.name)
                            for file in uploaded_files
                        ]

            if process_stock_requested:
                if not _stock_mapping_dependencies_ready():
                    process_stock_requested = False
                    st.warning(
                        "Stock inventory needs processed sales transactions and product "
                        "information for item-code mapping. Process transaction data first; "
                        "your selected stock file is retained."
                    )
with _side_column:
    _prepared = get_prepared_transactions()
    _inventory_metadata = inventory_snapshot_metadata
    _stock_feedback = get_stock_upload_feedback()
    _txn_ready = isinstance(_prepared, pd.DataFrame) and not _prepared.empty
    _stock_ready = stock_dataset_ready(_inventory_metadata)
    _stock_needs_review = bool(
        not _stock_ready
        and (
            stock_file is not None
            or _stock_feedback is not None
        )
    )
    from mca_refresh import review_path
    from return_refund_store import load_upload_summary
    _return_summary = load_upload_summary(review_path())
    _returns_ready = bool(_return_summary and _return_summary["status"] == "Ready")
    _txn_status = dataset_status(_txn_ready, bool(uploaded_files))
    _stock_status = dataset_status(_stock_ready, _stock_needs_review)
    _return_status = refund_dataset_status(_return_summary, return_upload is not None)
    def _render_dataset_status(status: str) -> str:
        if status == "Ready":
            return '<b class="dataset-status-ready">✓ Ready</b>'
        if status == "Not Uploaded":
            return '<b class="dataset-status-not-uploaded">Not Uploaded</b>'
        if status == "Needs Review":
            return '<b class="dataset-status-needs-review">Needs Review</b>'
        return f"<b>{status}</b>"

    st.markdown(
        '<div class="data-prep-card"><div class="du-side-heading"><span class="du-side-heading-icon">' + icon_svg('bar_chart_3', size=32, color='#C58300') + '</span><div class="du-side-heading-copy"><h3 class="data-prep-card-title">Dataset Status</h3><p>See which datasets are ready for analysis, not whether they are ready for purchasing.</p></div></div>'
        f'<div class="data-prep-status"><span>Transaction Data</span>{_render_dataset_status(_txn_status)}</div>'
        f'<div class="data-prep-status"><span>Current Stock Inventory</span>{_render_dataset_status(_stock_status)}</div>'
        f'<div class="data-prep-status"><span>Return/Refund Data</span>{_render_dataset_status(_return_status)}</div></div>',
        unsafe_allow_html=True,
    )
    _product_dim = get_active_dim_product() if stock_file is not None else (get_star_schema() or {}).get("dim_product")
    _summary_key = ("summary-ui-v3", get_active_dataset_id(), id(_prepared), id(_product_dim), repr(_return_summary))
    _summary_cache = st.session_state.get("_data_upload_summary_cache")
    if not _summary_cache or _summary_cache.get("key") != _summary_key:
        _date_label = "Unavailable"
        _transaction_count = "Unavailable"
        if _txn_ready:
            _transaction_count = (
                f"{_prepared['Order ID'].nunique(dropna=True):,} orders"
                if "Order ID" in _prepared
                else "Unavailable"
            )
            if "order_date" in _prepared:
                _dates = pd.to_datetime(_prepared["order_date"], errors="coerce").dropna()
                if not _dates.empty:
                    _date_label = f"{_dates.min():%b %d, %Y} - {_dates.max():%b %d, %Y}"
        _product_count = (
            f"{len(_product_dim):,}"
            if isinstance(_product_dim, pd.DataFrame) and not _product_dim.empty
            else (
                f"{_prepared['product_key'].nunique(dropna=True):,}"
                if _txn_ready and "product_key" in _prepared
                else "Unavailable"
            )
        )
        _return_count = f"{_return_summary['requests']:,} requests" if _return_summary else "Unavailable"
        _summary_cache = {
            "key": _summary_key,
            "date_label": _date_label,
            "transaction_count": _transaction_count,
            "product_count": _product_count,
            "return_count": _return_count,
        }
        st.session_state["_data_upload_summary_cache"] = _summary_cache
    _date_label = _summary_cache["date_label"]
    _transaction_count = _summary_cache["transaction_count"]
    _product_count = _summary_cache["product_count"]
    _return_count = _summary_cache["return_count"]
    _counted_units = _return_summary.get("counted_units") if _return_summary else None
    _units_label = f"{_counted_units:,.0f} units" if _counted_units is not None else "Unavailable"
    _stock_label = "Unavailable"
    if _stock_ready:
        _snapshot_date = pd.to_datetime(_inventory_metadata.get("stock_as_of"), errors="coerce")
        _snapshot_rows = _inventory_metadata.get("inventory_rows")
        if pd.notna(_snapshot_date) and _snapshot_rows is not None:
            _row_label = "row" if _snapshot_rows == 1 else "rows"
            _stock_label = f"{_snapshot_rows:,} {_row_label}, {_snapshot_date:%b %d, %Y}"

    st.markdown(
        '<div class="data-prep-card"><div class="du-side-heading"><span class="du-side-heading-icon">' + icon_svg('clipboard_list', size=32, color='#C58300') + '</span><div class="du-side-heading-copy"><h3 class="data-prep-card-title">Current Data Summary</h3><p>Overview of your uploaded and validated data.</p></div></div>'
        f'<div class="data-prep-status"><span>Data Range</span><b>{_date_label}</b></div>'
        f'<div class="data-prep-status"><span>Distinct Orders (All Statuses)</span><b>{_transaction_count}</b></div>'
        f'<div class="data-prep-status"><span>Product/Variation Records</span><b>{_product_count}</b></div>'
        f'<div class="data-prep-status"><span>Validated Stock Snapshot</span><b>{_stock_label}</b></div>'
        f'<div class="data-prep-status"><span>Uploaded Return/Refund Requests</span><b>{_return_count}</b></div>'
        f'<div class="data-prep-status"><span>Counted Refunded Units (Assessment)</span><b>{_units_label}</b></div></div>'
        '<div class="data-prep-note"><div class="du-note-heading">' + icon_svg('info', size=24, color='#BC7C00') + '<span>Note</span></div><div class="du-note-copy">Use Shopee Seller Centre exports to keep your store records accurate and up to date. Review your files before processing.</div></div>',
        unsafe_allow_html=True,
    )

if process_requested and upload_payload:
    had_active_dataset = get_prepared_transactions() is not None
    set_data_status(DataStatus.PROCESSING)
    set_etl_active_step(0)

    def update_etl_progress(message: str | None = None) -> None:
        with etl_pipeline_slot.container():
            _render_etl_pipeline(message)

    update_etl_progress("Starting ETL pipeline...")

    def on_step(index: int, _name: str, message: str) -> None:
        set_etl_active_step(index)
        update_etl_progress(message)

    result = run_etl_from_upload(
        upload_payload,
        on_step=on_step,
        replace_active=replace_active_mode,
    )
    if result.success:
        st.session_state["_processed_transaction_upload_signature"] = (
            _transaction_upload_signature(uploaded_files)
        )
        # A new active runtime snapshot invalidates prior stock,
        # forecast, risk, MCA, and recommendation outputs. Do this
        # only after a successful reconciliation so a failed
        # staging upload cannot discard valid session data. When the
        # business authority is unchanged, reuse the existing runtime
        # outputs instead of rerunning the whole downstream pipeline.
        if not result.reused_existing_outputs:
            clear_stock_dependent_results()
        set_etl_results(
            {"dim_product": result.star_schema["dim_product"]}
            if result.star_schema and "dim_product" in result.star_schema else None,
            result.prepared_transactions,
            result.validation_report,
            reconciliation_summary=result.reconciliation_summary,
            dataset_id=result.dataset_id,
        )
        set_etl_active_step(4)
        if not result.reused_existing_outputs:
            # Publish the validated transaction dataset first. Derived
            # analytics and nested SKU forecasts are built on demand by the
            # existing shared-state loaders when their pages are opened.
            set_analytics_results(None)
            set_forecast_results(None)
        set_data_status(DataStatus.DATA_READY)
        update_etl_progress()
    else:
        st.session_state.pop("_pending_process_stock", None)
        st.session_state.pop("_pending_process_return", None)
        set_etl_failure(result.validation_report, result.error_message or "Upload could not be processed.")
        # The active authority is durable and remains available
        # after a failed upload/reconciliation attempt.
        set_data_status(DataStatus.DATA_READY if had_active_dataset else DataStatus.NO_DATA)
        update_etl_progress(result.error_message or "Upload could not be processed.")
    st.rerun()

report = get_etl_validation_report()
error_message = st.session_state.get("etl_error_message")
if error_message and report is not None:
    db_persistence_errors = [error for error in report.errors if error.startswith("Database persistence failed:")]
    if db_persistence_errors:
        persistence_error_state(detail=db_persistence_errors[0])
    else:
        validation_error_state(_validation_issues(report, error_message))

if get_data_status() is DataStatus.DATA_READY:
    sales_panel = st.expander("Processed Actual Sales", key="processed_sales_panel", on_change="rerun")
    if sales_panel.open:
        with sales_panel:
            processed_sales = get_processed_sales(cache=False)
            if not isinstance(processed_sales, pd.DataFrame):
                st.caption("Processed actual sales are unavailable for this dataset.")
            else:
                missing_sku = processed_sales["SKU Reference No."].astype("string").fillna("").str.strip().eq("")
                quantity_series = pd.to_numeric(processed_sales.get("Actual Sales Quantity"), errors="coerce")
                st.caption(
                    f"Completed and exact Order Received source lines with positive recorded quantity and valid order dates: "
                    f"{len(processed_sales):,} lines, {quantity_series.sum():,.0f} units. "
                    f"{int(missing_sku.sum()):,} lines have no seller item code in the source. "
                    "Inventory matching can still use a verified product and variation identity."
                )
                st.caption("Provisional two-status rule for review. Technical Adviser confirmation is pending.")
                if not error_message and report is not None:
                    decisions = next((step.details.get("sales_line_decisions")
                                      for step in report.step_results if step.step_name == "Load"), None)
                    if decisions:
                        st.dataframe(
                            pd.DataFrame(decisions.items(), columns=["Sales processing decision", "Lines"]),
                            hide_index=True, width="stretch",
                        )
                if not processed_sales.empty:
                    st.dataframe(public_export(processed_sales.head(100)), hide_index=True, width="stretch")
                    st.download_button(
                        "Download processed sales table",
                        lambda sales=processed_sales: public_export(sales).to_csv(index=False).encode("utf-8-sig"),
                        file_name="processed_sales.csv", mime="text/csv",
                        key="download_processed_sales",
                        on_click="ignore",
                    )

with stock_panel_slot:
  with st.expander("Stock Verification & Details", key="stock_verification_details", on_change="rerun"):
    stock_mapping_ready = bool(stock_file is not None and _stock_mapping_dependencies_ready())
    active_snapshot = inventory_snapshot_metadata
    if active_snapshot and active_snapshot.get("validation_status") == "validated":
        st.markdown("**Active Stock Inventory**")
    else:
        st.caption("No validated stock snapshot is currently active.")
    if stock_file is not None:
        date_source = st.session_state.get("_stock_snapshot_date_source", "missing")
        if date_source == "workbook":
            st.caption(f"Detected stock snapshot date: {st.session_state['stock_as_of']:%B %d, %Y}.")
        elif date_source == "filename":
            st.caption(f"Detected stock snapshot date from the filename: {st.session_state['stock_as_of']:%B %d, %Y}.")
        elif date_source == "conflict":
            st.warning("Conflicting snapshot dates were found. Select the correct date and confirm it manually.")
        else:
            st.caption("No reliable snapshot date was found. Select the correct date and confirm it manually.")
    replace_stock_confirmed = True
    if stock_file is not None and active_snapshot and active_snapshot.get("validation_status") == "validated":
        active_snapshot_date = pd.to_datetime(active_snapshot.get("stock_as_of"), errors="coerce")
        active_date_text = (
            active_snapshot_date.strftime("%B %d, %Y")
            if not pd.isna(active_snapshot_date)
            else "Not Available"
        )
        st.info(
            f"You already have a validated stock snapshot dated {active_date_text}. "
            "Replacing it will make the newly validated stock file the active inventory dataset."
        )
        replace_stock_confirmed = st.checkbox(
            "I understand that this will replace the active stock snapshot.",
            key="confirm_stock_replacement",
        )
    left, right = st.columns(2)
    with left:
        stock_as_of = st.date_input(
            "Stock snapshot as-of date",
            key="stock_as_of",
        )
        stock_date_confirmed = st.checkbox(
            "I confirm the stock snapshot date is accurate.",
            key="confirm_stock_as_of",
        )
    with right:
        threshold_days = st.number_input(
            "Maximum acceptable stock age (days)",
            min_value=1,
            value=REPLENISHMENT_CONFIG.max_stock_age_days,
        )
        stock_definition_confirmed = st.checkbox(
            "I confirm the quantities are sellable stock.",
            key="confirm_stock_definition",
        )
    date_check = validate_stock_as_of(stock_as_of, threshold_days=threshold_days)
    if stock_as_of is None:
        st.caption("Select a stock snapshot date to enable validation.")
    elif not date_check["valid"]:
        st.error(" ".join(date_check["issues"]))
    elif date_check["is_stale"]:
        st.warning(" ".join(date_check["issues"]))
    validate_stock_clicked = False
    stock_confirmations_complete = stock_date_confirmed and stock_definition_confirmed
    validate_stock_button = st.button(
        "Validate Stock Data",
        key="validate_stock",
        disabled=not (
            stock_file is not None
            and date_check["valid"]
            and stock_confirmations_complete
            and replace_stock_confirmed
            and stock_mapping_ready
        ),
        type="primary",
        width="stretch",
    )
    validate_stock_clicked = validate_stock_button or (
        process_stock_requested
        and stock_file is not None
        and date_check["valid"]
        and stock_confirmations_complete
        and replace_stock_confirmed
        and stock_mapping_ready
    )

    if process_stock_requested and not (stock_confirmations_complete and replace_stock_confirmed):
        st.info(
            "Confirm the snapshot date, sellable stock quantities, and replacement "
            "of the active stock snapshot before processing. Your file is retained."
        )

    if validate_stock_clicked:
        set_stock_upload_feedback(None)
        had_active_stock = get_inventory_snapshot_metadata() is not None
        metadata = None
        with st.spinner("Processing current-stock data..."):
            try:
                dim_product = get_active_dim_product()
                inventory, crosswalk, validation = process_stock_upload(
                    stock_file.getvalue(), stock_file.name, stock_as_of, dim_product,
                    stock_definition_confirmed=stock_definition_confirmed,
                )
                if not validation["valid"]:
                    checks = validation["row_checks"]
                    valid_rows = int(checks["valid"].sum())
                    retained = " The previously validated stock snapshot remains active." if had_active_stock else ""
                    set_stock_upload_feedback(
                        "error",
                        "Current-stock validation failed. Correct the invalid rows and validate the same snapshot again." + retained,
                        (f"Valid rows: {valid_rows:,} of {len(checks):,}; invalid rows: {len(checks) - valid_rows:,}.",),
                    )
                    st.rerun()

                validated_at = datetime.now(timezone.utc).isoformat()
                uploaded_at = st.session_state.get("_stock_uploaded_at") or validated_at
                with stock_stage("save_snapshot", stock_rows=len(inventory), crosswalk_rows=len(crosswalk)):
                    metadata = inventory_store.save_active_inventory_snapshot(
                        owner_username=str(st.session_state.get("authenticated_username") or ""),
                        dataset_id=str(get_active_dataset_id() or ""),
                        filename=stock_file.name,
                        stock_as_of=stock_as_of,
                        uploaded_at=uploaded_at,
                        validated_at=validated_at,
                        inventory=inventory,
                        crosswalk=crosswalk,
                        validation=validation,
                        max_stock_age_days=int(threshold_days),
                    )
                with stock_stage("publish_snapshot_session"):
                    validation = dict(validation, snapshot_id=metadata["snapshot_id"], validated_at=validated_at)
                    set_inventory_results(inventory, crosswalk, validation, snapshot_metadata=metadata)
                    st.session_state["last_inventory_upload_at"] = uploaded_at
                    set_stock_upload_feedback(
                        "success",
                        "Current-stock snapshot validated and saved.",
                        ("Open Inventory Risk or Product Priorities to generate the pending connected outputs.",),
                    )
                    if process_return_requested and return_upload:
                        st.session_state["_pending_process_return"] = True
            except Exception as exc:
                import logging
                logging.getLogger(__name__).exception("Manual stock processing failed")
                if metadata is not None:
                    clear_stock_dependent_results()
                    set_stock_upload_feedback(
                        "warning", "Current-stock snapshot was saved. Reload this page to restore the saved inventory.",
                    )
                else:
                    retained = " The previously validated stock snapshot remains active." if had_active_stock else ""
                    set_stock_upload_feedback(
                        "error", "Current-stock processing did not complete." + retained,
                        (f"Reason: {type(exc).__name__}. Review the workbook and application logs.",),
                    )
            st.rerun()

if get_data_status() is DataStatus.NO_DATA and report is None:
    info_message("No data is available yet. Upload and process a Shopee transaction file to begin analysis.")

with return_panel_slot:
    processed_return_file = st.session_state.get("return_refund_processed_file")
    if (
        return_upload is not None
        and processed_return_file
        and processed_return_file != f"{return_upload.name}:{hashlib.sha256(return_upload.getvalue()).hexdigest()}"
    ):
        st.caption("The previously validated return/refund evidence remains active until this selected file passes validation.")
    render_return_refund_upload(
        return_upload,
        process_requested=(
            process_return_requested
            and return_upload is not None
            and (not stock_file or (_stock_ready and not process_stock_requested))
        ),
    )

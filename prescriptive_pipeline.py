"""Join the shared analytics, SKU forecast, and current-stock outputs."""

from __future__ import annotations

import numpy as np
import pandas as pd

from active_inventory import build_active_mapping, resolve_product_identities
from analytics_calculations import prepare_transactions
from category_scope import build_category_eligibility, selected_categories
from methodology_config import (
    FORECAST_HORIZON,
    REPLENISHMENT_CONFIG,
    STOCK_RISK_THRESHOLDS,
)
from prescriptive_calculations import (
    calculate_replenishment_quantity,
    calculate_safety_stock,
    calculate_stock_out_risk,
    calculate_target_stock_level,
    classify_recommendation_priority,
    recommendation_action,
)


def build_sku_mapping_from_stock_upload(
    transactions: pd.DataFrame,
    inventory_crosswalk: pd.DataFrame,
    *,
    stock_as_of: str | pd.Timestamp,
    as_of: str | pd.Timestamp | None = None,
    max_stock_age_days: int = REPLENISHMENT_CONFIG.max_stock_age_days,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Apply the existing fresh, exact, unique catalog rule to an uploaded snapshot."""

    inventory_crosswalk = resolve_product_identities(inventory_crosswalk)
    required = {"product_key", "SKU", "Stock"}
    missing = sorted(required - set(inventory_crosswalk.columns))
    if missing:
        raise ValueError("Current-stock crosswalk is missing: " + ", ".join(missing))
    source_columns = ["product_key", "SKU", "Stock"]
    if "Supplier Lead Time" in inventory_crosswalk.columns:
        source_columns.append("Supplier Lead Time")
    if "Supplier Lead Time Source" in inventory_crosswalk.columns:
        source_columns.append("Supplier Lead Time Source")
    source = inventory_crosswalk[source_columns].copy()
    if {
        "match_status",
        "mapping_review_required",
    }.issubset(inventory_crosswalk.columns):
        review_required = (
            inventory_crosswalk["mapping_review_required"]
            .astype("boolean")
            .fillna(True)
        )
        approved_match = (
            inventory_crosswalk["match_status"].eq("candidate")
            & review_required.eq(False)
        )
        product_key_source = (
            inventory_crosswalk["crosswalk_product_key"]
            if "crosswalk_product_key" in inventory_crosswalk.columns
            else inventory_crosswalk["product_key"]
        )
        source["product_key"] = product_key_source.where(approved_match)
    source["Current Stock"] = pd.to_numeric(source.pop("Stock"), errors="coerce")
    source["Stock As-Of Date"] = pd.Timestamp(stock_as_of)
    mapping, review = build_active_mapping(
        transactions,
        inventory=source,
        as_of=as_of,
        max_age_days=max_stock_age_days,
    )
    internal = mapping["SKU"].astype("string").str.startswith("INTERNAL::", na=False)
    mapping["Seller SKU"] = mapping["SKU"].where(~internal)
    mapping["Identity Basis"] = np.where(internal, "Internal product identity", "Seller SKU")
    mapping.loc[internal, "Eligibility Basis"] = "Unique product/variation stock match with internal identity"
    return mapping, review


def _forecast_by_sku(forecast: pd.DataFrame, horizon_days: int) -> pd.DataFrame:
    if forecast.empty:
        raise ValueError("No eligible SKU forecast is available")
    required = {"SKU", "Product", "Category", "Time", "Forecast"}
    missing = sorted(required - set(forecast.columns))
    if missing:
        raise ValueError("SKU forecast is missing: " + ", ".join(missing))
    result = forecast.copy()
    result["Time"] = pd.to_datetime(result["Time"], errors="coerce")
    result["Forecast"] = pd.to_numeric(result["Forecast"], errors="coerce")
    if result[["SKU", "Product", "Category", "Time", "Forecast"]].isna().any().any():
        raise ValueError("SKU forecast contains missing identifiers, dates, or demand")
    values = result["Forecast"].to_numpy(dtype=float)
    if not np.isfinite(values).all() or (values < 0).any():
        raise ValueError("SKU forecast demand must be finite and non-negative")
    if result.duplicated(["SKU", "Time"]).any():
        raise ValueError("SKU forecast must contain one row per SKU and forecast date")

    for sku, group in result.groupby("SKU", sort=True):
        dates = pd.DatetimeIndex(group["Time"].sort_values())
        if len(dates) != horizon_days or not (dates[1:] - dates[:-1] == pd.Timedelta(days=1)).all():
            raise ValueError(
                f"SKU {sku} must have exactly {horizon_days} consecutive daily forecast periods"
            )
        if group["Product"].nunique() != 1 or group["Category"].nunique() != 1:
            raise ValueError(f"SKU {sku} has conflicting forecast product metadata")

    return (
        result.groupby("SKU", as_index=False, sort=True)
        .agg(
            Product=("Product", "first"),
            Category=("Category", "first"),
            Forecast=("Forecast", "sum"),
        )
    )


def _safe_inventory(
    inventory_crosswalk: pd.DataFrame,
    *,
    as_of: str | pd.Timestamp | None,
    max_stock_age_days: int,
) -> pd.DataFrame:
    required = {
        "product_key", "SKU", "Stock", "stock_as_of", "match_status",
        "mapping_review_required", "stock_valid",
    }
    missing = sorted(required - set(inventory_crosswalk.columns))
    if missing:
        raise ValueError("Current-stock crosswalk is missing: " + ", ".join(missing))
    stock = resolve_product_identities(inventory_crosswalk)
    stock["stock_as_of"] = pd.to_datetime(stock["stock_as_of"], errors="coerce")
    stock["Stock"] = pd.to_numeric(stock["Stock"], errors="coerce")
    if "Supplier Lead Time" in stock.columns:
        original_lead_time = stock["Supplier Lead Time"]
        parsed_lead_time = pd.to_numeric(original_lead_time, errors="coerce")
        invalid_lead_time = original_lead_time.notna() & (
            parsed_lead_time.isna() | ~np.isfinite(parsed_lead_time) | parsed_lead_time.le(0)
        )
        if invalid_lead_time.any():
            raise ValueError("Supplier Lead Time must be a positive number of days")
        stock["Supplier Lead Time"] = parsed_lead_time
    stock["mapping_review_required"] = stock["mapping_review_required"].astype("boolean").fillna(True)
    stock["stock_valid"] = stock["stock_valid"].astype("boolean").fillna(False)
    if "crosswalk_product_key" in stock:
        approved_match = (
            stock["match_status"].eq("candidate")
            & stock["mapping_review_required"].eq(False)
        )
        stock["product_key"] = stock["crosswalk_product_key"].where(
            approved_match
        )
    eligible = (
        stock["match_status"].eq("candidate")
        & stock["mapping_review_required"].eq(False)
        & stock["stock_valid"].eq(True)
        & stock["product_key"].notna()
        & stock["SKU"].notna()
        & stock["stock_as_of"].notna()
        & np.isfinite(stock["Stock"].fillna(0).to_numpy(dtype=float))
        & stock["Stock"].ge(0)
    )
    today = pd.Timestamp(as_of).normalize() if as_of is not None else pd.Timestamp.today().normalize()
    age = (today - stock["stock_as_of"].dt.normalize()).dt.days
    eligible &= age.between(0, max_stock_age_days)
    safe_columns = ["product_key", "SKU", "Stock"]
    if "Supplier Lead Time" in stock.columns:
        safe_columns.append("Supplier Lead Time")
    if "Supplier Lead Time Source" in stock.columns:
        safe_columns.append("Supplier Lead Time Source")
    safe = stock.loc[eligible, safe_columns].copy()
    if safe["product_key"].duplicated().any() or safe["SKU"].duplicated().any():
        raise ValueError("Current-stock matches must be unique by product key and SKU")
    safe["Stock"] = safe["Stock"].astype(float)
    return safe


def run_prescriptive_pipeline(
    transactions: pd.DataFrame,
    analytics_results: dict[str, pd.DataFrame],
    forecast_results: dict[str, pd.DataFrame],
    inventory_crosswalk: pd.DataFrame,
    *,
    as_of: str | pd.Timestamp | None = None,
    forecast_horizon_days: int = FORECAST_HORIZON,
    max_stock_age_days: int = REPLENISHMENT_CONFIG.max_stock_age_days,
    mca_financial_lines: pd.DataFrame | None = None,
    mca_stock_history: pd.DataFrame | None = None,
    mca_period_start: str | pd.Timestamp | None = None,
    mca_period_end: str | pd.Timestamp | None = None,
    mca_use_lead_time_fallback: bool = False,
    mca_return_snapshot: pd.DataFrame | None = None,
    mca_coverage=None,
    mca_weight_scenario: str = "equal_thirds",
) -> dict[str, pd.DataFrame]:
    """Produce risk, approved three-criterion MCA, and replenishment outputs.

    mca_stock_history is retained for caller compatibility but is not used.
    Historical stock frequency is no longer an MCA criterion.
    """

    if mca_weight_scenario != "equal_thirds":
        raise ValueError("Only equal_thirds may publish baseline outputs; sensitivity is returned separately")
    if mca_coverage is not None:
        mca_coverage.validate()
        for supplied, configured in ((mca_period_start, mca_coverage.order_start),
                                     (mca_period_end, mca_coverage.order_end)):
            if supplied is not None and pd.Timestamp(supplied).normalize() != pd.Timestamp(configured).normalize():
                raise ValueError("MCA measurement dates must match the return/refund coverage configuration")
        mca_period_start, mca_period_end = mca_coverage.order_start, mca_coverage.order_end
    if not isinstance(forecast_horizon_days, int) or isinstance(forecast_horizon_days, bool) or forecast_horizon_days < 1:
        raise ValueError("forecast_horizon_days must be a positive integer")
    # Reuse the Top 3 contract generated by forecasting. Compatibility callers
    # that provide only a forecast fixture rebuild that same shared contract.
    # In either case, out-of-scope forecasts cannot enter risk, MCA, or
    # replenishment calculations.
    category_eligibility = forecast_results.get("category_eligibility")
    if not isinstance(category_eligibility, pd.DataFrame):
        category_eligibility = build_category_eligibility(transactions)
    selected_category_ids = selected_categories(category_eligibility)
    scoped_forecast = forecast_results.get("forecast_output", pd.DataFrame()).copy()
    if not scoped_forecast.empty and "Category" not in scoped_forecast.columns:
        raise ValueError("SKU forecast is missing Category required for selected-category scope")
    if "Category" in scoped_forecast.columns:
        scoped_forecast = scoped_forecast.loc[
            scoped_forecast["Category"].astype("string").isin(selected_category_ids)
        ].copy()
    forecast = _forecast_by_sku(scoped_forecast, forecast_horizon_days)
    if isinstance(max_stock_age_days, bool) or not isinstance(max_stock_age_days, int) or max_stock_age_days < 1:
        raise ValueError("max_stock_age_days must be a positive integer")
    safe_stock = _safe_inventory(
        inventory_crosswalk, as_of=as_of, max_stock_age_days=max_stock_age_days
    )
    stock_for_risk = safe_stock.rename(columns={"Stock": "Current Stock"})
    risk_inventory_columns = ["SKU", "Current Stock"]
    if "Supplier Lead Time" in stock_for_risk.columns:
        risk_inventory_columns.append("Supplier Lead Time")
    if "Supplier Lead Time Source" in stock_for_risk.columns:
        risk_inventory_columns.append("Supplier Lead Time Source")
    risk = calculate_stock_out_risk(
        forecast[["SKU", "Forecast"]],
        stock_for_risk[risk_inventory_columns],
        item_columns=["SKU"],
        forecast_horizon_days=forecast_horizon_days,
        thresholds=STOCK_RISK_THRESHOLDS,
    )
    risk = forecast[["SKU", "Product", "Category"]].merge(
        risk, on="SKU", how="left", validate="one_to_one"
    )

    prepared = prepare_transactions(transactions)
    mapped = safe_stock[["product_key", "SKU"]]
    sales = analytics_results.get("sales_velocity", pd.DataFrame()).copy()
    if not {"Product Key", "Sales Velocity"}.issubset(sales.columns):
        raise ValueError("Analytics output is missing product-level sales velocity")

    sales = sales[["Product Key", "Sales Velocity"]].merge(
        mapped, left_on="Product Key", right_on="product_key", how="inner", validate="many_to_one"
    )
    sales_by_sku = sales.groupby("SKU", as_index=False, sort=True)["Sales Velocity"].sum(
        min_count=1
    )
    from three_criterion_mca import CRITERIA, REQUIRED, RATE, evaluate_requests, rank_scenarios
    criteria = risk.merge(sales_by_sku, on="SKU", how="left", validate="one_to_one").rename(
        columns={"Forecast Demand": "Forecasted Demand"})
    request_review = pd.DataFrame()
    if mca_coverage is not None:
        assessment_end = pd.Timestamp(mca_coverage.order_end).normalize()
        if prepared["Time"].dt.normalize().max() > assessment_end:
            raise ValueError("Three-criterion historical assessment requires sales/analytics/forecasts restricted to its order-date endpoint")
        # All downstream outputs must use the same supplied forecast. Never regenerate
        # one after risk/criteria have already been computed from another forecast.
        starts = pd.to_datetime(scoped_forecast["Time"]).groupby(scoped_forecast["SKU"]).min().dt.normalize()
        if not starts.eq(assessment_end + pd.Timedelta(days=1)).all():
            raise ValueError("Forecast horizon must start the day after the MCA assessment endpoint")
        # Coverage metadata alone is not evidence of an empty export. Only an
        # explicitly supplied, schema-valid empty snapshot may establish zero.
        if mca_return_snapshot is None:
            from dataclasses import replace
            review_coverage = replace(mca_coverage, established=False)
            snapshot = pd.DataFrame(columns=REQUIRED)
        else:
            review_coverage = mca_coverage
            snapshot = mca_return_snapshot
        return_audit, request_review = evaluate_requests(transactions, snapshot, mapped, review_coverage)
        criteria = criteria.merge(return_audit.drop(columns="product_key"), on="SKU", how="left", validate="one_to_one")
        criteria["MCA Period Start"] = pd.Timestamp(mca_coverage.order_start)
        criteria["MCA Period End"] = assessment_end
    else:
        # Neither historical audit files nor sales Returned quantity establish
        # recorded refund coverage for the active dataset.
        criteria[RATE] = np.nan
        criteria["Eligible Ordered Units"] = np.nan
        criteria["Recorded Refunded Units"] = np.nan
        criteria["Return Review Status"] = "Unavailable: upload return/refund evidence and confirm coverage"
        criteria["MCA Period Start"] = pd.NaT
        criteria["MCA Period End"] = pd.NaT
    valid = criteria[list(CRITERIA)].apply(pd.to_numeric, errors="coerce").apply(np.isfinite)
    criteria["MCA Eligible"] = valid.all(axis=1)
    criteria["MCA Status"] = [
        "Ready" if complete else "Unavailable: " + ", ".join(valid.columns[~row])
        for complete, (_, row) in zip(criteria["MCA Eligible"], valid.iterrows())
    ]
    scenarios, sensitivity, _ = rank_scenarios(criteria)
    mca = scenarios["equal_thirds"]
    mca_audit = criteria[["SKU", "Product", "Category", *CRITERIA,
        "MCA Period Start", "MCA Period End", "MCA Eligible", "MCA Status",
        "Eligible Ordered Units", "Recorded Refunded Units", "Return Review Status"]].copy()
    mca_audit["Approval Status"] = "TA-approved equal-weight baseline; historical validation accepted"

    recommendation = risk.loc[risk["Current Stock"].notna()].merge(
        mca.drop(columns=["Supplier Lead Time"], errors="ignore"),
        on="SKU", how="left", validate="one_to_one"
    )
    recommendation["Safety Stock"] = recommendation["Forecast Demand"].map(
        lambda demand: calculate_safety_stock(
            demand, forecast_horizon_days=forecast_horizon_days,
            safety_stock_days=REPLENISHMENT_CONFIG.safety_stock_days,
        )
    )
    recommendation["Target Stock Level"] = [
        calculate_target_stock_level(
            demand,
            forecast_horizon_days=forecast_horizon_days,
            lead_time_days=int(lead_time),
            review_period_days=REPLENISHMENT_CONFIG.review_period_days,
            safety_stock_days=REPLENISHMENT_CONFIG.safety_stock_days,
        )
        for demand, lead_time in zip(
            recommendation["Forecast Demand"], recommendation["Supplier Lead Time"]
        )
    ]
    recommendation["Recommended Quantity"] = [
        calculate_replenishment_quantity(target, stock)
        for target, stock in zip(recommendation["Target Stock Level"], recommendation["Current Stock"])
    ]
    recommendation["Recommendation"] = [
        recommendation_action(quantity, risk_level, mca_level)
        for quantity, risk_level, mca_level in zip(
            recommendation["Recommended Quantity"], recommendation["Stock-Out Risk"],
            recommendation["Priority Level"],
        )
    ]
    recommendation["Recommendation Priority"] = [
        classify_recommendation_priority(quantity, risk_level, mca_level)
        for quantity, risk_level, mca_level in zip(
            recommendation["Recommended Quantity"], recommendation["Stock-Out Risk"],
            recommendation["Priority Level"],
        )
    ]
    if recommendation.empty:
        recommendation["Recommendation Explanation"] = pd.Series(dtype="string")
    else:
        recommendation["Recommendation Explanation"] = recommendation.apply(
            lambda row: (
            f"{row['Recommendation']}: {int(row['Recommended Quantity'])} units; "
            f"current stock {row['Current Stock']:g}, target {int(row['Target Stock Level'])} "
                f"({forecast_horizon_days}-day forecast rate extended across "
                f"{row['Supplier Lead Time']:g} lead + "
                f"{REPLENISHMENT_CONFIG.review_period_days} review days, plus "
                f"{REPLENISHMENT_CONFIG.safety_stock_days} "
                f"safety-stock day(s), or {int(row['Safety Stock'])} units). "
            f"Risk {row['Stock-Out Risk']} ("
            + (
                f"DOI {row['Days of Inventory']:.1f} days"
                if pd.notna(row["Days of Inventory"])
                else "DOI not applicable"
            )
            + f", Risk Index {row['Risk Index']:.3f}); "
            + (
                f"MCA {row['Priority Level']} rank {int(row['Priority Rank'])}, "
                f"score {row['SKU Priority Score']:.3f}."
                if pd.notna(row.get("Priority Level"))
                else "MCA unavailable because one or more criteria are unsupported for this SKU."
            )
            ),
            axis=1,
        )
    # Preserve the historical research comparison, but attach the actual dates
    # to every persisted/exported decision row. No stock or forecast is rebased.
    from utils.assessment_dates import assessment_context
    stock_dates = pd.to_datetime(inventory_crosswalk["stock_as_of"], errors="coerce").dropna().dt.normalize().unique()
    forecast_dates = pd.to_datetime(scoped_forecast["Time"], errors="coerce").dropna()
    context = assessment_context(
        stock_dates[0] if len(stock_dates) == 1 else None,
        forecast_dates.min(), forecast_dates.max(),
        assessment_date=as_of if as_of is not None else pd.Timestamp.today().normalize(),
    )
    # Date provenance must agree with the actual historical training boundary.
    # A supplied result without a trustworthy common origin remains diagnostic.
    status = forecast_results.get("selection_status")
    coverage_dates = (pd.to_datetime(status["History Coverage End"], errors="coerce").dropna().dt.normalize().unique()
                      if isinstance(status, pd.DataFrame) and "History Coverage End" in status.columns else [])
    if len(coverage_dates) == 1:
        origin = pd.Timestamp(coverage_dates[0]).normalize()
    else:
        origin = prepared["Time"].max().normalize()
    actual_origin = pd.to_datetime(context["Forecast Origin"], errors="coerce")
    if pd.isna(actual_origin) or pd.isna(origin) or actual_origin != origin or prepared["Time"].max().normalize() > origin:
        context["Date Alignment"] = "Forecast origin/source coverage inconsistent — diagnostic only"
        context["Operational Date Candidate"] = False
        context["Date Evidence Consistent"] = False
    # Different SKU horizons are not a single assessment window.
    sku_bounds = scoped_forecast.groupby("SKU")["Time"].agg(["min", "max"])
    if len(sku_bounds) and (sku_bounds["min"].nunique() != 1 or sku_bounds["max"].nunique() != 1):
        context["Date Alignment"] = "Mixed forecast horizons — diagnostic only"
        context["Operational Date Candidate"] = False
        context["Date Evidence Consistent"] = False
    # A structurally validated historical workbook is not proof of sellable stock.
    if "stock_definition_status" in inventory_crosswalk and inventory_crosswalk["stock_definition_status"].eq("pending_client_confirmation").any():
        context["Stock Sellability Status"] = "Unconfirmed — historical evidence only"
        context["Operational Date Candidate"] = False
    for frame in (risk, recommendation, mca_audit, mca):
        for field, value in context.items():
            frame[field] = value
    if mca_coverage is not None:
        for frame in (mca, mca_audit):
            for field, value in {
                "MCA Request Coverage Start": mca_coverage.request_start,
                "MCA Request Coverage End": mca_coverage.request_end,
                "MCA Evidence Export Start": mca_coverage.export_start,
                "MCA Evidence Export End": mca_coverage.export_end,
            }.items():
                frame[field] = value
            frame["MCA Temporal Interpretation"] = "Retrospective export-observed evidence; not a point-in-time backtest"
    return {
        "category_eligibility": category_eligibility,
        "risk_results": risk,
        "mca_results": mca,
        "mca_audit": mca_audit,
        "recommendation_results": recommendation,
        "return_request_review": request_review,
        "mca_sensitivity": sensitivity,
    }

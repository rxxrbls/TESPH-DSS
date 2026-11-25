"""Optional, display-only view for a locally prepared retrospective evaluation."""
from pathlib import Path

import pandas as pd
import streamlit as st

_EVALUATION = Path(__file__).resolve().parents[1] / (
    ".artifacts/historical_forecast/viewer-v1/pseudonymized_daily.csv"
)
_COLUMNS = ["cohort", "cutoff", "category", "evaluation_product", "forecast_date",
            "model", "actual", "prediction", "selected_method", "ma_window", "es_alpha"]
_SELECTED = "Selected by prior validation"
_BENCHMARK = "Zero-demand benchmark"
_MAPPED = "mapped-480"
_FILTERS = ("hist_eval_cohort", "hist_eval_cutoff", "hist_eval_category", "hist_eval_product", "hist_eval_model")


@st.cache_data(show_spinner=False, max_entries=1)
def _read_bundle(path: Path, version: int) -> pd.DataFrame:
    return pd.read_csv(path, usecols=_COLUMNS)


def _reset_filters():
    for key in _FILTERS:
        st.session_state.pop(key, None)


def _choose(label, choices, key, format_func=str):
    if st.session_state.get(key) not in choices:
        st.session_state.pop(key, None)
    return st.selectbox(label, choices, key=key, format_func=format_func)


@st.cache_data(show_spinner=False, max_entries=1)
def _mapped_overview(data: pd.DataFrame) -> pd.DataFrame:
    mapped = data.loc[data.cohort.eq(_MAPPED)]
    return mapped.groupby(["cutoff", "category", "evaluation_product", "model"], as_index=False)[
        ["actual", "prediction"]
    ].sum()


def _examples(weeks: pd.DataFrame) -> tuple:
    positive_weeks = weeks.loc[weeks.actual.gt(0)]
    if positive_weeks.empty:
        return None, None
    cutoff = positive_weeks.cutoff.min()
    same_week = weeks.loc[weeks.cutoff.eq(cutoff)]
    active = same_week.sort_values(["actual", "evaluation_product"], ascending=[False, True]).iloc[0]
    zero_weeks = same_week.loc[same_week.actual.eq(0)].sort_values("evaluation_product")
    return active, None if zero_weeks.empty else zero_weeks.iloc[0]


def _apply_example(cutoff: str, category: str, product: str) -> None:
    for key, value in zip(_FILTERS, (_MAPPED, cutoff, category, product, _SELECTED)):
        st.session_state[key] = value


def _render_examples(selected: pd.DataFrame) -> None:
    if selected.empty:
        return
    st.markdown("**Defense examples**")
    st.caption("Both examples use the earliest evaluated cutoff with recorded demand in the inventory-mapped group. "
               "The positive example takes the highest recorded total and breaks ties by product label. "
               "The zero example takes the first product label with a recorded zero in that week. "
               "Predictions and errors are excluded from this selection.")
    buttons = st.columns(2)
    for slot, label, key, example in zip(
        buttons, ("Show positive-demand example", "Show zero-actual example"),
        ("hist_eval_example_positive", "hist_eval_example_zero"), _examples(selected),
    ):
        args = () if example is None else (example.cutoff, example.category, example.evaluation_product)
        slot.button(label, key=key, disabled=example is None,
                    on_click=_apply_example if example is not None else None, args=args)


def _render_overview(weeks: pd.DataFrame, selected: pd.DataFrame) -> None:
    if selected.empty:
        return
    positive = selected.loc[selected.actual.gt(0)]
    st.markdown("**Wider evaluation · inventory-mapped products**")
    hit_count = positive.prediction.gt(0).sum()
    under_count = positive.prediction.lt(positive.actual).sum()
    st.caption(f"{selected.cutoff.nunique()} evaluated cutoffs and {len(selected):,} product-weeks. "
               f"{len(positive):,} had positive recorded demand and "
               f"{selected.actual.eq(0).sum():,} had recorded zero. "
               f"The prior-validation selector predicted positive demand in {hit_count:,} of the "
               f"{len(positive):,} positive weeks and underpredicted {under_count:,}.")
    weekly_scores = _score_rows(weeks, observation="product-week")
    overall = weekly_scores.loc[weekly_scores["Actual segment"].eq("All observations")].set_index("Model")
    positive_scores = weekly_scores.loc[weekly_scores["Actual segment"].eq("Positive actual")].set_index("Model")
    comparison = overall[["MAE", "RMSE", "Adjusted MAPE (%)"]].rename(
        columns=lambda name: f"All weeks {name}"
    )
    comparison["Positive weeks MAE"] = positive_scores["MAE"]
    st.dataframe(comparison.round(3).reset_index(), hide_index=True)
    st.caption("Each row uses identical product-weeks. Weekly error compares each product's seven-day sums. "
               "Lower errors are better. Adjusted MAPE uses a one-unit denominator floor.")


def _score_rows(rows: pd.DataFrame, observation: str = "day") -> pd.DataFrame:
    summaries = []
    for model, group in rows.groupby("model", sort=False):
        for segment, subset in (
            ("All observations", group), ("Positive actual", group.loc[group.actual.gt(0)]),
            ("Zero actual", group.loc[group.actual.eq(0)]),
        ):
            error = subset.prediction - subset.actual
            raw_defined = len(subset) and not subset.actual.eq(0).any()
            summaries.append({
                "Model": model, "Actual segment": segment, f"{observation.capitalize()} observations": len(subset),
                "MAE": error.abs().mean(), "RMSE": error.pow(2).mean() ** .5,
                "Adjusted MAPE (%)": 100 * (error.abs() / subset.actual.clip(lower=1)).mean(),
                "Raw MAPE (%)": 100 * (error.abs() / subset.actual).mean() if raw_defined else None,
                "Raw MAPE status": "No observations" if subset.empty else "Defined" if raw_defined else "Undefined: zero actual",
                "Bias": error.mean(),
            })
    return pd.DataFrame(summaries)


def _compare_period(group: pd.DataFrame) -> pd.DataFrame:
    totals = group.groupby("model")[["actual", "prediction"]].sum()
    totals["error"] = totals.prediction - totals.actual
    return totals.rename(columns={"actual": "Recorded units", "prediction": "Forecast units",
                                  "error": "Forecast minus actual"}).round(3).rename_axis("Model").reset_index()


@st.fragment
def render_historical_forecast_evaluation(path: Path = _EVALUATION) -> None:
    with st.expander("Historical forecast evaluation · exploratory"):
        st.caption("REAL CLIENT DATA — recorded historical sales")
        st.caption("Compare past forecasts with the sales recorded in their following seven days. "
                   "The operational forecast above uses its own cutoff and results.")
        if not path.is_file():
            st.info("The optional historical evaluation is not loaded in this installation.")
            return
        if not st.checkbox("Show historical results", key="hist_eval_show"):
            return
        try:
            data = _read_bundle(path, path.stat().st_mtime_ns)
        except (OSError, ValueError):
            st.info("The local historical evaluation is unavailable. Regenerate the review bundle.")
            return
        if data.empty:
            st.info("No historical evaluation periods are available.")
            return

        st.warning("Retrospective comparison using export-observed statuses. Complete daily export coverage "
                   "and stock or listing availability at earlier dates are unverified.")
        weeks = _mapped_overview(data)
        selected_weeks = weeks.loc[weeks.model.eq(_SELECTED)]
        _render_examples(selected_weeks)
        st.button("Reset Historical Filters", key="hist_eval_reset", on_click=_reset_filters)
        cols = st.columns(2)
        with cols[0]:
            cohort = _choose(
                "Evaluation population", sorted(data.cohort.unique()), _FILTERS[0],
                format_func=lambda value: {
                    _MAPPED: "Inventory-mapped products",
                    "stock-independent-sample": "Historical products sampled without stock matching",
                }.get(value, value),
            )
            group = data.loc[data.cohort.eq(cohort)]
            cutoff = _choose("Training cutoff", sorted(group.cutoff.unique()), _FILTERS[1])
            group = group.loc[group.cutoff.eq(cutoff)]
        with cols[1]:
            category = _choose("Historical category", ["All categories", *sorted(group.category.unique())], _FILTERS[2])
            if category != "All categories":
                group = group.loc[group.category.eq(category)]
            product = _choose("Historical product", ["All products", *sorted(group.evaluation_product.unique())], _FILTERS[3])
            if product != "All products":
                group = group.loc[group.evaluation_product.eq(product)]
        model = _choose("Comparison model", [_SELECTED, *sorted(set(group.model) - {_SELECTED})], _FILTERS[4])
        selected = group.loc[group.model.eq(model)]
        series = selected.groupby("forecast_date")[["actual", "prediction"]].sum()
        if series.empty:
            st.info("No evaluated observations match these selections.")
            return
        st.caption(f"Evaluation period: {series.index.min()} through {series.index.max()}. "
                   "Product labels are anonymized. The seven-day total sums the daily forecasts.")
        metrics = st.columns(2)
        metrics[0].metric("Recorded seven-day units", f"{series.actual.sum():,.2f}")
        metrics[1].metric("Predicted seven-day units", f"{series.prediction.sum():,.2f}")
        series = series.rename(columns={"actual": "Recorded actual", "prediction": "Forecast"})
        st.line_chart(series, x_label="Historical date", y_label="Units")
        st.dataframe(series.rename_axis("Date").reset_index(), hide_index=True)
        st.markdown("**Seven-day model comparison**")
        st.dataframe(_compare_period(group), hide_index=True)
        st.markdown("**Daily validation errors for this selection**")
        st.caption("Errors below use product-day observations. Bias is forecast minus actual. "
                   "The zero-demand benchmark is diagnostic. Model selection used prior data only.")
        st.dataframe(_score_rows(group), hide_index=True)
        if product != "All products":
            tuning = group.loc[group.model.eq(_SELECTED), ["selected_method", "ma_window", "es_alpha"]].drop_duplicates()
            st.caption("Method and parameters selected before the evaluation week")
            st.dataframe(tuning.rename(columns={"selected_method": "Selected method",
                                                "ma_window": "Moving-average days",
                                                "es_alpha": "Exponential smoothing α"}), hide_index=True)
        _render_overview(weeks, selected_weeks)
        st.markdown("**Why the operational April forecast was zero**")
        st.caption("In the audited April 24, 2026 baseline, none of the 480 eligible products recorded qualifying "
                   "sales in the final 30 days and all selected validation observations had zero actual demand. "
                   "The selected models produced zero for April 25–May 1. The source export ended April 24, "
                   "so target-week actuals are unavailable. Earlier historical examples use different training cutoffs.")


@st.fragment
def render_local_scenario_holdout(path: Path) -> None:
    """Read the saved holdout as aggregate evidence for the isolated scenario."""
    with st.expander("Synthetic holdout · September 3–9"):
        st.caption("SYNTHETIC DATA — TA-Directed Demonstration. Models were fit through September 2. "
                   "The target values were generated, and September 9 stock was excluded from these fits.")
        try:
            rows = pd.read_csv(path, usecols=["model", "forecast_date", "actual", "prediction"])
        except (OSError, ValueError):
            st.info("The saved synthetic holdout is unavailable.")
            return
        models = sorted(set(rows.model) - {_SELECTED})
        model = _choose("Synthetic comparison model", [_SELECTED, *models], "local_synthetic_model")
        daily = rows.loc[rows.model.eq(model)].groupby("forecast_date")[["actual", "prediction"]].sum()
        daily = daily.rename(columns={"actual": "Generated outcome", "prediction": "Predicted demand"})
        st.line_chart(daily, x_label="Simulated date", y_label="Units")
        st.dataframe(daily, hide_index=False)

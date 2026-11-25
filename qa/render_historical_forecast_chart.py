"""Render publication charts from aggregate historical forecast metrics."""
from __future__ import annotations

import argparse
from pathlib import Path

import altair as alt
import pandas as pd

MODELS = ["Moving Average", "Exponential Smoothing", "Linear Regression",
          "Selected by prior validation", "Zero-demand benchmark"]
LABELS = {"Selected by prior validation": "Prior validation winner",
          "Zero-demand benchmark": "Zero benchmark"}


def render_charts(aggregates, output):
    """Write standalone SVGs using only model-level summaries."""
    import vl_convert

    data = pd.read_csv(aggregates / "aggregate_weekly_metrics.csv")
    data = data.loc[data.cohort.eq("mapped-480")].copy()
    data["model"] = data.model.replace(LABELS)
    order = [LABELS.get(model, model) for model in MODELS]
    subsets = data.loc[data.actual_segment.isin(["all", "positive"])].copy()
    subsets["sample"] = subsets.actual_segment.map({"all": "All product-weeks", "positive": "Positive actual only"})
    errors = alt.Chart(subsets).mark_bar().encode(
        x=alt.X("mae:Q", title="Absolute seven-day error (units per product-week)"),
        y=alt.Y("model:N", sort=order, title=None),
        color=alt.Color("sample:N", title=None, scale=alt.Scale(range=["#4679a8", "#be5728"],
                                                                 domain=["All product-weeks", "Positive actual only"])),
        yOffset="sample:N",
        tooltip=[alt.Tooltip("mae:Q", format=".3f"), "model:N", "sample:N"],
    ).properties(width=480, height=220, title="Retrospective seven-day forecast error")
    bias_rows = data.loc[data.actual_segment.eq("positive")]
    bias = alt.Chart(bias_rows).mark_bar(color="#4679a8").encode(
        x=alt.X("bias:Q", title="Predicted minus recorded demand (units per product-week)"),
        y=alt.Y("model:N", sort=order, title=None),
        tooltip=[alt.Tooltip("bias:Q", format=".3f"), "model:N"],
    ).properties(width=480, height=200, title="Forecast bias during positive-demand weeks")
    output.mkdir(parents=True, exist_ok=True)
    for chart, name in ((errors, "historical_forecast_error"), (bias, "historical_forecast_bias")):
        svg = vl_convert.vegalite_to_svg(chart.configure_view(stroke=None).to_dict())
        (output / (name + ".svg")).write_text(svg, encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("aggregates", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    render_charts(args.aggregates, args.output)

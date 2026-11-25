import pandas as pd
from utils.history_chart import history_chart

def test_export_chart_uses_calendar_dates_zero_domain_and_preserves_forecast_series():
    history = pd.DataFrame({'Time': pd.date_range('2025-12-05', periods=28), 'Demand': 0.0})
    forecast = pd.DataFrame({'Time': pd.date_range('2026-01-02', periods=7), 'Forecast': 0.0})
    chart = history_chart(history, forecast, title='Product / fork', cutoff='2026-01-01').to_dict()
    assert chart['encoding']['x']['axis']['format'] == '%b %d, %Y'
    assert chart['encoding']['x']['scale']['type'] == 'utc'
    assert chart['encoding']['y']['scale']['domain'] == [0, 1]
    rows = next(iter(chart['datasets'].values()))
    assert len(rows) == 35
    assert sum(row['Series'] == 'Forecast units' for row in rows) == 7
    assert '2026-01-01' in chart['title']['subtitle']
    assert chart['title']['text'] == 'Product / fork'

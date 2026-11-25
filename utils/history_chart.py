"""Explicit calendar labels and provenance for on-screen and exported charts."""
import altair as alt
import pandas as pd


def history_chart(history, forecast=None, *, title, cutoff):
    actual = history[['Time', 'Demand']].rename(columns={'Demand': 'Units'}).assign(Series='Actual gross-demand units')
    parts = [actual]
    if forecast is not None and not forecast.empty:
        parts.append(forecast[['Time', 'Forecast']].rename(columns={'Forecast': 'Units'}).assign(Series='Forecast units'))
    data = pd.concat(parts, ignore_index=True)
    data['Time'] = pd.to_datetime(data.Time)
    scale = alt.Scale(domain=[0, 1]) if data.Units.eq(0).all() else alt.Scale(zero=True)
    return alt.Chart(data).mark_line(point=True).encode(
        x=alt.X('Time:T', title='Calendar date', scale=alt.Scale(type='utc'),
                axis=alt.Axis(format='%b %d, %Y', tickCount=8, labelAngle=-30)),
        y=alt.Y('Units:Q', title='Units', scale=scale, axis=alt.Axis(format='~g')),
        color=alt.Color('Series:N', title=None,
            scale=alt.Scale(domain=['Actual gross-demand units', 'Forecast units'], range=['#607d8b', '#d99612']),
            legend=alt.Legend(orient='bottom')),
        tooltip=[alt.Tooltip('Time:T', title='Date', format='%Y-%m-%d'),
                 alt.Tooltip('Series:N'), alt.Tooltip('Units:Q', format=',.4f')],
    ).properties(height=320, title=alt.TitleParams(text=title,
        subtitle=f'Historical data through {pd.Timestamp(cutoff):%Y-%m-%d}; not a current forecast', anchor='start'))

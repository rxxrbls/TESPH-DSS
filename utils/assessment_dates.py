"""Date provenance for decision support; never change calculated demand or ranks."""
import pandas as pd


def _day(value):
    try:
        day = pd.Timestamp(value)
        return day.tz_localize(None).normalize() if pd.notna(day) else pd.NaT
    except (ValueError, TypeError):
        return pd.NaT


def assessment_context(stock_date, forecast_start, forecast_end, *, assessment_date=None, today=None):
    """Classify date alignment conservatively, independently of analytical formulas.

    A same-calendar-day stock snapshot and training cutoff are the minimum
    date evidence for an operational candidate. Date equality is not proof
    of intraday ordering or physical stock validity. Never treat an old or
    undated comparison as a current purchasing plan.
    """
    stock, start, end = map(_day, (stock_date, forecast_start, forecast_end))
    cutoff = start - pd.Timedelta(days=1) if pd.notna(start) else pd.NaT
    assessed = _day(assessment_date) if assessment_date is not None else stock
    now = _day(today) if today is not None else pd.Timestamp.today().normalize()
    dates_known = all(pd.notna(x) for x in (stock, cutoff, end, assessed, now)) and end >= start
    aligned = bool(dates_known and stock == cutoff and assessed == cutoff)
    current = bool(aligned and cutoff <= now <= start)
    if not dates_known:
        status = 'Date evidence unavailable — diagnostic only'
    elif not aligned:
        status = 'Historical comparison — stock/assessment date differs from forecast cutoff'
    elif not current:
        status = 'Dated historical or future assessment — not current'
    else:
        status = 'Date-aligned candidate — confirm stock and evidence before action'
    def fmt(value):
        return value.strftime('%Y-%m-%d') if pd.notna(value) else 'Unavailable'
    return {'Stock Snapshot Date':fmt(stock), 'Forecast Origin':fmt(cutoff),
            'Forecast Start':fmt(start), 'Forecast End':fmt(end),
            'Assessment As Of':fmt(assessed), 'Date Alignment':status,
            'Date Evidence Consistent':dates_known, 'Operational Date Candidate':current}


def context_from_dates(dates, *, today=None):
    context = assessment_context(dates.get('Stock Snapshot Date'), dates.get('Forecast Start'),
                                 dates.get('Forecast End'), assessment_date=dates.get('Assessment As Of'), today=today)
    if dates.get('Date Evidence Consistent', True) is False:
        context.update({'Date Evidence Consistent':False, 'Operational Date Candidate':False,
                        'Date Alignment':dates.get('Date Alignment', 'Inconsistent decision dates — diagnostic only')})
    if dates.get('Stock Sellability Status') == 'Unconfirmed — historical evidence only':
        context['Stock Sellability Status'] = dates['Stock Sellability Status']
        context['Operational Date Candidate'] = False
    return context


def context_for_rows(dates, frame, *, today=None):
    """Use persisted decision provenance rather than inferring it from a widget."""
    fields = ['Stock Snapshot Date','Forecast Start','Forecast End','Assessment As Of','Date Evidence Consistent','Date Alignment']
    if isinstance(frame, pd.DataFrame) and not frame.empty and set(fields).issubset(frame.columns):
        unique = frame[fields + (['Stock Sellability Status'] if 'Stock Sellability Status' in frame else [])].drop_duplicates()
        if len(unique) == 1:
            return context_from_dates(unique.iloc[0].to_dict(), today=today)
    return context_from_dates({**dates, 'Date Evidence Consistent':False,
                               'Date Alignment':'Decision date provenance unavailable or mixed — diagnostic only'}, today=today)


def current_decision_rows(frame, *, today=None):
    """Recheck stored dates at display time; cached readiness cannot stay current."""
    columns = {'Stock Snapshot Date','Forecast Start','Forecast End','Assessment As Of'}
    if not isinstance(frame, pd.DataFrame):
        return pd.DataFrame()
    if not columns.issubset(frame.columns):
        return frame.iloc[0:0].copy()
    if 'Date Evidence Consistent' not in frame.columns:
        return frame.iloc[0:0].copy()
    ready = [row.get('Date Evidence Consistent') == True and context_from_dates(row, today=today)['Operational Date Candidate'] for row in frame[list(sorted(columns | {'Date Evidence Consistent'}))].fillna(False).to_dict('records')]
    if 'Stock Sellability Status' in frame:
        ready = [flag and status != 'Unconfirmed — historical evidence only' for flag, status in zip(ready, frame['Stock Sellability Status'].fillna(''))]
    return frame.loc[ready].copy()

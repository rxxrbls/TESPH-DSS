"""Session-local bridge for explicitly applied sales and decision assessment dates.

The official and retrospective populations remain distinct even on the same date.
No computation or data is stored here, and a different authority cannot reuse it.
"""


def context_scope(owner, dataset, revision, categories, snapshot):
    return (owner, dataset, revision, tuple(sorted(categories)), snapshot)


def publish(session, scope, cutoff, *, source):
    previous = session.get('_shared_assessment_period')
    if previous and previous[:2] == (scope, cutoff):
        return
    serial = previous[2] + 1 if previous else 1
    session['_shared_assessment_period'] = (scope, cutoff, serial, source)


def consume(session, scope, page):
    """Return (changed, cutoff). None cutoff represents the official baseline."""
    event = session.get('_shared_assessment_period')
    if not event or event[0] != scope:
        return False, None
    marker = '_shared_assessment_seen_' + page
    if session.get(marker) == event[:3]:
        return False, None
    session[marker] = event[:3]
    return event[3] != page, event[1]

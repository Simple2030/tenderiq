"""Language-model readers turn text into dated facts. They never choose a trade and never compute a number.

Two rules make a reader's output usable as research evidence:
1. Availability. A fact is knowable at its acceptance time when the source gives one with a timezone,
   otherwise at the next session open after its publication date. Ingestion later than that wins.
2. Memory. A model has read the outcomes of everything before its training cutoff. A fact about text
   published on or before the cutoff plus a margin is "open book": it may be displayed and used to
   train, and it is never counted as out-of-sample evidence for that model.
"""

from datetime import date, datetime, time, timedelta

from .feeds import ET
from .market_calendar import CLOSED

MARGIN_DAYS = 92  # cutoffs are approximate and reporting lags them; one quarter of slack
FIELDS = ("source", "published", "ingested_at", "model", "model_cutoff", "value")


def next_open(day):
    d = day + timedelta(days=1)
    while d.weekday() >= 5 or str(d) in CLOSED:
        d += timedelta(days=1)
    return datetime.combine(d, time(9, 30), ET)


def available_at(published, ingested_at, accepted_at=None):
    """Earliest moment a decision may use the fact. Naive timestamps are rejected, not guessed."""
    if ingested_at.tzinfo is None:
        raise ValueError("ingestion time needs a timezone")
    if accepted_at is not None:
        if accepted_at.tzinfo is None:
            raise ValueError("acceptance time needs a timezone")
        known = accepted_at
    else:
        known = next_open(published)
    return max(known, ingested_at)


def fact(source, published, ingested_at, model, model_cutoff, value, accepted_at=None):
    """A reader's output. `value` is the structured reading: bounded numbers and short labels only."""
    if not source or not model:
        raise ValueError("source and model are required")
    if not isinstance(value, dict) or not value:
        raise ValueError("empty reading")
    for k, v in value.items():
        if isinstance(v, bool) or not isinstance(v, (int, float, str)):
            raise ValueError(f"{k}: unsupported type")
        if isinstance(v, (int, float)) and not -1e6 < v < 1e6:
            raise ValueError(f"{k}: out of bounds")
        if isinstance(v, str) and len(v) > 80:
            raise ValueError(f"{k}: a label, not prose")
    at = available_at(published, ingested_at, accepted_at)
    return {
        "source": source,
        "published": str(published),
        "accepted_at": accepted_at.isoformat() if accepted_at else None,
        "ingested_at": ingested_at.isoformat(),
        "available_at": at.isoformat(),
        "model": model,
        "model_cutoff": str(model_cutoff),
        "value": dict(value),
        "evidence": evidence(published, model_cutoff),
    }


def evidence(published, model_cutoff):
    """'forward' counts toward a verdict. 'open_book' never does."""
    if not isinstance(model_cutoff, date):
        return "open_book"  # an unknown cutoff is treated as the worst case
    return "forward" if published > model_cutoff + timedelta(days=MARGIN_DAYS) else "open_book"


def forward_only(facts):
    return [f for f in facts if f["evidence"] == "forward"]

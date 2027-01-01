"""Market intelligence from the RMI history: who wins, where, how often, at what price, and where the
market is going. Everything here is counted from the tender file; nothing is estimated.

Players. RMI names the winner of each lot (ShemZoche), often a group of people and companies. Names
are normalised (quotes, "בע״מ" spellings, list markers) and split on commas, so a company that wins
alone and in partnerships is one player. A player's *appetite* is how much it has won lately: a
developer that took three projects in the region last year is the bidder to price against.

Outcomes. A lot with no winner carries RMI's reason: no bids, invalid bids, bids out of range, or the
bidder won another lot. The share of lots that do not sell is the plainest sign of a cooling market.
"""

from __future__ import annotations

import re
from collections import defaultdict
from datetime import date, timedelta
from statistics import median

from .rmi import Lot

NO_SALE = {
    "אין הצעות למתחם זה": "אין הצעות",
    "הצעות לא תקינות": "הצעות לא תקינות",
    "הצעות לא בטווח": "הצעות מתחת למחיר המינימום",
    "המציע זכה במתחם אחר": "הזוכה לקח מגרש אחר",
}
_NOISE = re.compile(r"רשימת מציעים|\(?\s*מציע מוביל\s*\)?", re.U)


def normalise(name: str) -> str:
    s = name.replace("״", '"').replace("''''", '"').replace("''", '"').replace("“", '"').replace("”", '"')
    s = re.sub(r'בע\s*"?\s*מ\b|בעמ\b', 'בע"מ', s)
    s = _NOISE.sub("", s)
    return re.sub(r"\s+", " ", s).strip(" ,.-")


def players_of(lot: Lot) -> list[str]:
    """The people and companies that won this lot, or [] if it did not sell."""
    if not lot.winning_bid or not lot.winner or lot.winner.strip() in NO_SALE:
        return []
    return [p for p in (normalise(x) for x in lot.winner.split(",")) if len(p) > 1]


def is_company(name: str) -> bool:
    return any(k in name for k in ('בע"מ', "שותפות", "ltd", "Ltd", "LTD", "חברה", "השקעות", "נדל\"ן", "יזמות", "בניה", "בנייה"))


def outcome(lot: Lot) -> str:
    if lot.winning_bid:
        return "נמכר"
    return NO_SALE.get(lot.winner.strip(), "לא נמכר")


def _ago(on: str, days: int) -> str:
    return (date.fromisoformat(on) - timedelta(days=days)).isoformat()


def _per_unit(lot: Lot) -> float | None:
    if lot.winning_bid and lot.units:
        return (lot.winning_bid + (lot.dev_costs or 0)) / lot.units
    return None


def player_table(lots: list[Lot], on: str, recent_days: int = 365) -> list[dict]:
    """One row per player: what it won, where, when, how hard it bids, and how much it won lately."""
    acc: dict[str, dict] = defaultdict(lambda: {"lots": 0, "tenders": set(), "units": 0, "paid": 0.0, "ratios": [],
                                                 "regions": set(), "settlements": set(), "dates": [], "recent_lots": 0,
                                                 "recent_units": 0, "partners": set()})
    since = _ago(on, recent_days)
    for lot in lots:
        if not lot.decided or lot.decided >= on:
            continue
        ps = players_of(lot)
        for p in ps:
            a = acc[p]
            a["lots"] += 1
            a["tenders"].add(lot.tender_id)
            a["units"] += lot.units or 0
            a["paid"] += lot.winning_bid / len(ps)
            if lot.win_ratio:
                a["ratios"].append(lot.win_ratio)
            a["regions"].add(lot.region)
            a["settlements"].add(lot.settlement)
            a["dates"].append(lot.decided)
            a["partners"] |= set(ps) - {p}
            if lot.decided >= since:
                a["recent_lots"] += 1
                a["recent_units"] += lot.units or 0
    rows = []
    for p, a in acc.items():
        rows.append({
            "player": p, "company": is_company(p), "lots": a["lots"], "tenders": len(a["tenders"]), "units": a["units"],
            "paid": a["paid"], "median_ratio": median(a["ratios"]) if a["ratios"] else None,
            "regions": sorted(x for x in a["regions"] if x is not None),
            "settlements": sorted(x for x in a["settlements"] if x is not None),
            "first": min(a["dates"]), "last": max(a["dates"]),
            "recent_lots": a["recent_lots"], "recent_units": a["recent_units"], "partners": sorted(a["partners"])[:6],
        })
    rows.sort(key=lambda r: (-r["units"], -r["lots"], -r["paid"]))
    return rows


def dominant(lots: list[Lot], on: str, settlement: int | None = None, region: int | None = None, k: int = 8) -> dict:
    """Who has been winning here, by units, and how much each has won lately."""
    here = [lot for lot in lots if (settlement is None or lot.settlement == settlement) and (region is None or lot.region == region)]
    table = player_table(here, on)
    total_units = sum(r["units"] for r in table) or 0
    top = table[:k]
    for r in top:
        r["unit_share"] = r["units"] / total_units if total_units else None
    sold = [lot for lot in here if lot.decided and lot.decided < on and lot.winning_bid]
    distinct = len({tuple(players_of(lot)) for lot in sold})
    shares = [r["units"] / total_units for r in table] if total_units else []
    return {
        "scope": {"settlement": settlement, "region": region},
        "lots_sold": len(sold), "distinct_winners": distinct, "units": total_units,
        "hhi": sum(s * s for s in shares) if shares else None,  # concentration: 1 = one player, ~0 = fragmented
        "top": top,
    }


def history(lots: list[Lot], on: str, settlement: int) -> list[dict]:
    """Every lot RMI has decided in the settlement, oldest first."""
    rows = []
    for lot in sorted((x for x in lots if x.settlement == settlement and x.decided and x.decided < on), key=lambda x: x.decided):
        rows.append({
            "decided": lot.decided, "tender": lot.tender, "neighbourhood": lot.neighbourhood, "units": lot.units,
            "appraisal": lot.appraisal, "winning_bid": lot.winning_bid, "ratio": lot.win_ratio,
            "bidders": len(lot.bids) if lot.single_lot and lot.bids else None,
            "per_unit": _per_unit(lot), "winner": ", ".join(players_of(lot)) or None, "outcome": outcome(lot),
        })
    return rows


def _period(d: str, months: int) -> str:
    y, m = int(d[:4]), int(d[5:7])
    if months == 12:
        return f"{y}"
    if months == 6:
        return f"{y}-H{1 if m <= 6 else 2}"
    return f"{y}-Q{(m - 1) // 3 + 1}"


def trends(lots: list[Lot], on: str, months: int = 6, region: int | None = None) -> list[dict]:
    """By period: lots offered, share sold, median ratio to appraisal, median bidders, units sold, price per unit."""
    groups: dict[str, list[Lot]] = defaultdict(list)
    for lot in lots:
        if lot.decided and lot.decided < on and (region is None or lot.region == region) and lot.appraisal:
            groups[_period(lot.decided, months)].append(lot)
    rows = []
    for p in sorted(groups):
        g = groups[p]
        sold = [x for x in g if x.winning_bid]
        ratios = [x.win_ratio for x in sold if x.win_ratio]
        bidders = [len(x.bids) for x in sold if x.single_lot and x.bids]
        per_unit = [v for v in (_per_unit(x) for x in sold) if v]
        rows.append({
            "period": p, "lots": len(g), "sold_share": len(sold) / len(g),
            "median_ratio": median(ratios) if ratios else None, "median_bidders": median(bidders) if bidders else None,
            "units_sold": sum(x.units or 0 for x in sold), "median_per_unit": median(per_unit) if per_unit else None,
            "tenders": len({x.tender_id for x in g}),
        })
    return rows


def supply(lots: list[Lot], on: str, settlement: int, years: int = 3) -> dict:
    """Units RMI sold in the settlement in recent years: homes that will reach the market alongside ours."""
    since = _ago(on, 365 * years)
    sold = [x for x in lots if x.settlement == settlement and x.winning_bid and x.decided and since <= x.decided < on]
    by_year: dict[str, int] = defaultdict(int)
    for x in sold:
        by_year[x.decided[:4]] += x.units or 0
    return {"since": since, "units": sum(x.units or 0 for x in sold), "lots": len(sold),
            "by_year": dict(sorted(by_year.items())), "units_unknown": sum(1 for x in sold if not x.units)}


def outcomes(lots: list[Lot], on: str, region: int | None = None, since_days: int = 730) -> dict:
    since = _ago(on, since_days)
    g = [x for x in lots if x.decided and since <= x.decided < on and (region is None or x.region == region) and x.appraisal]
    counts: dict[str, int] = defaultdict(int)
    for x in g:
        counts[outcome(x)] += 1
    return {"since": since, "lots": len(g), "counts": dict(sorted(counts.items(), key=lambda kv: -kv[1]))}

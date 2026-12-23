"""
build_data.py
=============
Turn output/rmi_raw.json.gz (Israel Land Authority tender payload) into the data
the dashboard renders. Only values present in the source are used; nothing is
estimated or imputed.

Per lot (Tik) we keep: tender, committee date, city, neighbourhood, category,
winner, winning bid, reserve price, development costs, lot area, gush/helka,
and every bid placed on the lot.

Derived metrics, each computed only when its inputs exist in the source:
  bidders            number of valid bids on the lot (mpHatzaaotMitcham,
                     excluding bids marked disqualified)
  disqualified       number of bids marked disqualified
  vs_appraisal_pct   winning bid / land appraisal - 1       (needs mechirShuma)
  premium_pct        winning bid / reserve price - 1        (needs MechirSaf).
                     The reserve is published well below the appraisal and
                     varies widely between tenders, so this ratio says how low
                     the reserve was, not how hard bidders competed.
  win_rank           position of the winning bid among all bids, 1 = highest
  runner_up          the next bid below the winning bid; a second bid equal
                     to the winning bid counts, giving a 0% gap
  gap_pct            winning bid / runner_up - 1            (needs 2+ bids)
  top_not_winner     a valid bid higher than the winning bid exists on the lot.
                     The source marks each bid (HatzaaDescription, table 291):
                     1 winning, 2 second, 3 disqualified. Disqualified bids
                     are kept for display and left out of runner_up, win_rank
                     and this flag. max_to_win records the tender's cap on
                     lots per bidder, when published.
  land_ppsqm         winning bid / lot area (Shetach), land only; left empty
                     for lots over 50,000 sqm (quarries, regional plots)

Category: from the tender type and land use in the authority's code tables
(see segment()). Region, tender type and land use are named from the same
tables. Housing units are published per tender; see units_attributed.

Lots are kept when the source gives a positive winning amount. Lots without one
are housing-lottery allocations (no price, no bids) or have no winner.
  dev_share_pct      development costs / (winning bid + development costs)

Usage:  python3 dashboard/build_data.py [raw.json] [out.json]
"""

import gzip
import json
import re
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RAW = Path(sys.argv[1]) if len(sys.argv) > 1 else next(
    (p for p in (ROOT / "output" / "rmi_raw.json.gz", ROOT / "output" / "rmi_raw.json") if p.exists()),
    ROOT / "output" / "rmi_raw.json.gz")
OUT = Path(sys.argv[2]) if len(sys.argv) > 2 else ROOT / "dashboard" / "data.json"

# Code tables published by the authority's tender site (api/GeneralTablesApi),
# saved by the workflow to output/rmi_codes.json: 215 tender type, 66 region,
# -1 land use, 291 bid description. A tender's KodYeudMichraz uses table -1 (the
# older, detailed list), not 318, whose codes 1-7 mean different things: 3 is
# commerce and offices in -1 but protected housing in 318.
LAND_USE_TABLE = -1
CODES = ROOT / "output" / "rmi_codes.json"
# Tender types that are subsidised-housing programmes: מחיר מטרה (5),
# מחיר למשתכן (7), דיור במחיר מופחת (8).
PROGRAMME_TYPES = {5, 7, 8}
RENTAL_TYPE = 6
AMIDAR_TYPE = 10
RESIDENTIAL_USES = {1, 2, 12, 13, 14}
HOTEL_USES = {8, 9}
EMPLOYMENT_USES = {3, 4, 7, 10, 23, 24, 25, 26}
BID_WIN, BID_DISQUALIFIED = 1, 3


def load_codes():
    tables = json.loads(CODES.read_text(encoding="utf-8"))["general_tables"]
    out = {}
    for row in tables:
        out.setdefault(row["TableID"], {})[row["Code"]] = row["Value"].strip()
    return out


def segment(sug, yeud, units):
    """Dashboard category, from the tender type and land use."""
    if sug in PROGRAMME_TYPES:
        return "מגורים · מחיר מטרה / למשתכן"
    if sug == RENTAL_TYPE:
        return "דיור להשכרה"
    if sug == AMIDAR_TYPE:
        return "נכסי עמידר"
    if yeud in HOTEL_USES:
        return "אחר"
    if yeud in RESIDENTIAL_USES or units:
        return "מגורים · שוק חופשי"
    if yeud in EMPLOYMENT_USES:
        return "תעסוקה, אנרגיה וכרייה"
    return "אחר"


def market(sug):
    if sug in PROGRAMME_TYPES:
        return "מחיר מטרה / למשתכן"
    if sug == RENTAL_TYPE:
        return "דיור להשכרה"
    return "שוק חופשי"


STATUS_MARKERS = ("הצעות לא תקינות", "אין הצעות", "המציע זכה במתחם אחר",
                  "הצעות לא בטווח", "לא נתקבלו הצעות")

_QUOTES = re.compile(r"['\"״׳`’‘“”]+")
_LTD = re.compile(r'בע\s*"?\s*[מם]\b')
_ORG = re.compile(r'\b(חברה|שותפות|אגודה|עמותה|קיבוץ|מושב|קבוצת|רשת)\b|רשימת מציעים')
_BIZ = re.compile(
    r'\b(הנדסה|יזמות|ייזום|יזום|נדלן|נדל"ן|השקעות|אחזקות|החזקות|פיתוח|'
    r'בנייה|בנין|בניין|תעשיות|נכסים|מגורים|קבלנות|תשתיות|ליסינג|מלונות|'
    r'מלונאות|תיירות|מסחר|הובלות|שרותים|שירותים|ניהול|תכנון|קבלן|'
    r'בונה|בוני|מרכזי)\b')
MAX_AREA_FOR_PPSQM = 50_000  # larger lots are quarries or regional plots


_PUNCT = re.compile(r'[\s.,"\'\-״׳`’‘“”()]+')
_LEGAL = re.compile(r'בע\s*["\'״׳]*\s*[מם]\b|\bבעמ\b|\bבע\s*["\'״׳]*\s*$')


def entity_key(name):
    """Company identity across spellings: legal suffix, quotes and
    punctuation removed ("רמי שבירו ... בע"מ" and "... בע''מ" and "..." match)."""
    return _PUNCT.sub("", _LEGAL.sub("", _QUOTES.sub('"', name)))


_FORM_ONLY = re.compile(r'^(שותפות מוגבלת|שותפות|ש\.?\s*מ\.?|בע\s*["\'״׳]*\s*[מם]|בעמ|\d+)$')


# a part that continues the previous name ("אמנון חדד - יזום, השקעות ...")
_CONTINUES = re.compile(r'^(השקעות|אגודה שיתופית|ושירותי|ניהול|ופיתוח|ובניה)')


def split_name(name):
    """The comma-separated parts of a winner's name, legal forms and
    continuations joined back to the name before them."""
    parts = []
    for p in (p.strip() for p in re.split(r"\s*,\s*", name)):
        if not p:
            continue
        # a legal form after a comma belongs to the name before it
        if p == "רשימת מציעים":
            continue          # a placeholder the source adds, not a company
        if parts and (_FORM_ONLY.match(p) or (_CONTINUES.match(p) and not _LEGAL.search(parts[-1]))):
            parts[-1] += ", " + p
        else:
            parts.append(p)
    return parts


def partners_of(name):
    """A joint bid lists its companies separated by commas. Split only when
    at least two parts are company names, so a couple's names stay one
    winner. The source cuts long names short, so a last fragment may be
    partial; it is kept as published."""
    parts = split_name(name)
    if len(parts) > 1 and sum(1 for p in parts if is_company(p)) >= 2:
        return parts
    return [name.strip()]


def is_company(name):
    n = _QUOTES.sub('"', name)
    return bool(_LTD.search(n) or _ORG.search(n) or _BIZ.search(n))


def load_city_names():
    url = "https://raw.githubusercontent.com/barvhaim/remy-mcp/master/data/kod_yeshuv.py"
    ns = {}
    exec(urllib.request.urlopen(url, timeout=20).read().decode("utf-8"), ns)
    return ns["KOD_YESHUV_MAPPING"]


def pos(v):
    return v if isinstance(v, (int, float)) and v > 0 else None


GENERIC_AREAS = {"שלב א", "שלב ב", "שלב ג", "אזור תעשיה", "אזור תעשייה", 'אז"ת', "אזה\"ת"}


def place_name(code, hood, cities):
    """City name when the code is known. Otherwise the area name the tender
    gives (industrial zones and regional councils are missing from the code
    table), unless that name is generic, in which case the place is unknown."""
    city = cities.get(code)
    if city:
        return city.replace(")יישוב(", "").replace("(יישוב)", "").strip(), True
    if hood and hood not in GENERIC_AREAS:
        return hood, False
    return "יישוב לא מזוהה", False


def build(raw, cities, codes):
    lots = []
    dropped = {"unpriced": 0, "system": 0, "no_winner": 0}
    lots_offered = {}
    for key, body in raw["categories"].items():
        for entry in body["tenders"]:
            b, det = entry["basic"], entry["details"]
            hood = (b.get("Shchuna") or "").strip() or None
            sug, yeud = b.get("KodSugMichraz"), b.get("KodYeudMichraz")
            cat = segment(sug, yeud, pos(b.get("YechidotDiur")))
            place, mapped = place_name(b.get("KodYeshuv"), hood, cities)
            lots_offered[b.get("MichrazID")] = len(det.get("Tik") or [])
            for tik in det.get("Tik") or []:
                winner = (tik.get("ShemZoche") or "").strip()
                if not winner:
                    dropped["no_winner"] += 1
                    continue
                if any(m in winner for m in STATUS_MARKERS):
                    dropped["system"] += 1
                    continue
                win = pos(tik.get("SchumZchiya"))
                if not win:
                    dropped["unpriced"] += 1
                    continue
                raw_bids = [y for y in tik.get("mpHatzaaotMitcham") or [] if pos(y.get("HatzaaSum"))]
                bid_rows = sorted(({"sum": y["HatzaaSum"], "win": y.get("HatzaaDescription") == BID_WIN,
                                    "dq": y.get("HatzaaDescription") == BID_DISQUALIFIED}
                                   for y in raw_bids), key=lambda r: -r["sum"])
                # Disqualified bids are kept for display but do not compete on price.
                sums = [r["sum"] for r in bid_rows if not r["dq"]]
                others = list(sums)
                if win in others:
                    others.remove(win)          # the winning bid itself
                runner = max((x for x in others if x <= win), default=None)
                reserve = pos(tik.get("MechirSaf"))
                appraisal = pos(tik.get("mechirShuma"))
                dev = pos(tik.get("HotzaotPituach"))
                area = pos(tik.get("Shetach"))
                region = b.get("KodMerchav")
                lots.append({
                    "id": f'{b.get("MichrazID")}-{tik.get("TikID")}',
                    "tender_id": b.get("MichrazID"),
                    "region": codes.get(66, {}).get(region, f"מרחב {region}" if region is not None else None),
                    "market": market(sug),
                    "tender_type": codes.get(215, {}).get(sug, f"סוג {sug}"),
                    "land_use": codes.get(LAND_USE_TABLE, {}).get(yeud, f"ייעוד {yeud}" if yeud is not None else None),
                    "total_cost": win + dev if dev else win,
                    "tender": b.get("MichrazName"),
                    "url": f'https://apps.land.gov.il/MichrazimSite/#/michraz/{b.get("MichrazID")}',
                    "date": (b.get("VaadaDate") or "")[:10] or None,
                    "place": place,
                    "place_is_city": mapped,
                    "hood": hood,
                    "cat": cat,
                    "lot": (tik.get("MitchamName") or "").strip() or None,
                    "winner": winner,
                    "kind": "חברה" if is_company(winner) else "פרטי",
                    "win": win,
                    "reserve": reserve,
                    "appraisal": appraisal,
                    "dev": dev,
                    "area": area,
                    "tender_units": pos(b.get("YechidotDiur")),
                    "max_to_win": det.get("MaxToWin"),
                    "gush": ", ".join(f'{g.get("Gush", "")}/{g.get("Helka", "")}'
                                      for g in tik.get("GushHelka") or []) or None,
                    "bids": bid_rows,
                    "bidders": len(sums) or None,
                    "disqualified": sum(1 for r in bid_rows if r["dq"]),
                    "win_rank": 1 + sum(1 for x in sums if x > win) if sums else None,
                    "vs_appraisal_pct": (win / appraisal - 1) * 100 if appraisal else None,
                    "premium_pct": (win / reserve - 1) * 100 if reserve else None,
                    "reserve_of_appraisal_pct": reserve / appraisal * 100 if reserve and appraisal else None,
                    "runner_up": runner,
                    "gap_pct": (win / runner - 1) * 100 if runner else None,
                    "top_not_winner": bool(sums and sums[0] > win),
                    "land_ppsqm": win / area if area and area <= MAX_AREA_FOR_PPSQM else None,
                    "dev_share_pct": dev / (win + dev) * 100 if dev else None,
                })
    # Housing units are published per tender, not per lot. A winner gets the
    # tender's units only when it won every lot the tender offered, all at a
    # price; otherwise units stay empty for its lots rather than being split.
    by_tender = {}
    for lot in lots:
        by_tender.setdefault(lot["tender_id"], []).append(lot)
    for tid, group in by_tender.items():
        winners = {l["winner"] for l in group}
        whole = len(winners) == 1 and len(group) == lots_offered.get(tid)
        for i, lot in enumerate(group):
            lot["units_attributed"] = lot["tender_units"] if whole and i == 0 else None
            lot["units_partial"] = not whole and bool(lot["tender_units"])

    # One display name per company: the spelling it is most often published under.
    spell = {}
    for lot in lots:
        for p in partners_of(lot["winner"]):
            spell.setdefault(entity_key(p), {}).setdefault(p, 0)
            spell[entity_key(p)][p] += 1
    canon = {k: max(v, key=v.get) for k, v in spell.items()}
    for lot in lots:
        parts = partners_of(lot["winner"])
        lot["partners"] = [canon[entity_key(p)] for p in parts]
        lot["joint"] = len(parts) > 1

    # Guard against the source repeating a lot within a tender: same lot, winner,
    # amount, appraisal, area, development costs and bid list. Keep the first, flag the rest so they
    # stay visible but are left out of every statistic.
    seen = {}
    for lot in lots:
        key = (lot["tender"], lot["lot"], lot["winner"], lot["win"], lot["appraisal"],
               lot["area"], lot["dev"], tuple(b["sum"] for b in lot["bids"]))
        lot["duplicate_of"] = seen.get(key)
        seen.setdefault(key, lot["id"])
    # A lot offered again in a later tender (same place, lot and parcel):
    # both awards are real records; the earlier one likely did not close.
    by_parcel = {}
    for lot in lots:
        lot["retendered"] = False
        if lot["gush"]:
            by_parcel.setdefault((lot["place"], lot["lot"], lot["gush"]), []).append(lot)
    for group in by_parcel.values():
        tenders = {l["tender"] for l in group}
        for lot in group:
            lot["retendered"] = len(tenders) > 1
    meta = {
        "fetched": raw["fetched_at"][:10],
        "date_from": raw["date_from"],
        "date_to": raw["date_to"],
        "tenders_with_results_all_years": raw["total_with_results"],
        "tenders_in_range": raw["total_in_date_range"],
        "tenders_fetched": sum(len(b["tenders"]) for b in raw["categories"].values()),
        "failed": len(raw.get("failed", [])),
        "dropped": dropped,
    }
    return {"meta": meta, "lots": lots}


def main():
    opener = gzip.open if RAW.suffix == ".gz" else open
    with opener(RAW, "rt", encoding="utf-8") as f:
        raw = json.load(f)
    data = build(raw, load_city_names(), load_codes())
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    lots = data["lots"]
    print(f"{OUT}: {len(lots)} lots, "
          f"{sum(1 for l in lots if l['bidders'])} with bids, "
          f"{sum(1 for l in lots if l['vs_appraisal_pct'] is not None)} with appraisal, "
          f"dropped {data['meta']['dropped']}")


if __name__ == "__main__":
    main()

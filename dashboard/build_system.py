"""
build_system.py
===============
Builds dashboard/index.html: every developer tender of the Israel Land Authority
and every developer that won one.

Reads all output/rmi_raw*.json.gz files (a later fetch of a tender replaces an
earlier one). Kept: tenders for regular housing, target price (מחיר מטרה),
מחיר למשתכן, reduced price, rental housing, protected housing and hotels.
Left out: commerce, industry, quarries, energy, Amidar assets and the
registration lotteries, which have no price. Only tenders whose committee met in
YEAR are kept.

Within a tender only developer lots are kept: won by a company, or with 5 units
or more, or in a category that is for developers by nature. Self-build lots of
private people are left out.

Usage:  python3 dashboard/build_system.py
"""
import gzip
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.argv = sys.argv[:1]
sys.path.insert(0, str(HERE))
import build_data as bd  # noqa: E402

CATS = ["מגורים רגיל", "מחיר מטרה", "מחיר למשתכן", "מחיר מופחת", "דיור להשכרה", "דיור מוגן", "מלונאות"]
REDUCED = 8
YEAR = "2026"   # the committee year shown
STATUS = (("אין הצעות", "אין הצעות"), ("לא תקינות", "ההצעות נפסלו"), ("לא בטווח", "הצעות מתחת למינימום"),
          ("זכה במתחם אחר", "המציע זכה במגרש אחר"))
# company words build_data.is_company does not know; names without any marker are treated as private people
MORE_BIZ = re.compile(r'קפיטל|התחדשות|בונים לכם|משכן|הולדינג|\S+ (?:בניה|בנייה)\b|ובניו|החזקות|מכרזים|ריט |REIT|LTD|שיווק|מפעלי|פרויקט|גרופ|מרום הצפון|נכסי|יזמי|לבניין|לבנין|מלונ', re.I)
FIRST_NAMES = re.compile(r'^בניה\s|^\S+ בוני$')   # Bnaya, Boni: personal names that look like building words
SUPPLEMENT = re.compile(r"\s*תוספת לתמורה המופחתת.*$")


def category(sug, yeud):
    if sug in (5, 7, REDUCED):
        return {5: 1, 7: 2, REDUCED: 3}[sug]
    if yeud in bd.HOTEL_USES:
        return 6
    if yeud == 13:
        return 5
    if sug == 6 or yeud == 20:
        return 4
    if sug in (1, 3, 9) and yeud in (1, 2, 12, 14):
        return 0
    return None


def is_business(name):
    name = name.replace("רשימת מציעים", "").strip(" ,+")   # a placeholder the source adds to a person's name
    if not name or (FIRST_NAMES.search(name) and not bd._LTD.search(bd._QUOTES.sub('"', name))):
        return False
    return bd.is_company(name) or bool(MORE_BIZ.search(name))


def partners(name):
    """Companies of a winning bid; None stands for private people among them.
    A company that won with a private person keeps its own name."""
    parts = bd.partners_of(name)
    if len(parts) == 1:
        split = bd.split_name(name)
        firms = [p for p in split if bd._LTD.search(bd._QUOTES.sub('"', p))]
        people = [p for p in split if not is_business(p)]
        if len(firms) == 1 and len(firms) + len(people) == len(split) and people and all(" " in p for p in people):
            parts = split
    return [p if is_business(p) else None for p in parts]


def load():
    """Every fetched tender once, newest fetch first."""
    raws = [json.load(gzip.open(p, "rt", encoding="utf-8")) for p in sorted((ROOT / "output").glob("rmi_raw*.json.gz"))]
    raws.sort(key=lambda r: r["fetched_at"])
    tenders, failed = {}, set()
    for raw in raws:
        failed |= {f["MichrazID"] for f in raw.get("failed", [])}
        for body in raw["categories"].values():
            for t in body["tenders"]:
                tenders[t["basic"]["MichrazID"]] = t
    return tenders, sorted(failed - set(tenders)), min(r["date_from"] for r in raws), max(r["date_to"] for r in raws), raws[-1]["fetched_at"][:10]


def build():
    tenders, failed, d0, d1, fetched = load()
    cities, codes = bd.load_city_names(), bd.load_codes()
    tenders = {i: t for i, t in tenders.items() if (t["basic"].get("VaadaDate") or "").startswith(YEAR)}
    d0, d1 = max(d0, f"{YEAR}-01-01"), min(d1, f"{YEAR}-12-31")
    rows, spell = [], {}
    for tid, t in tenders.items():
        b, det = t["basic"], t["details"]
        cat = category(b.get("KodSugMichraz"), b.get("KodYeudMichraz"))
        day = (b.get("VaadaDate") or "")[:10]
        if cat is None or not day:
            continue
        lots, seen = [], set()
        for k in det.get("Tik") or []:
            name = SUPPLEMENT.sub("", (k.get("ShemZoche") or "").strip()).strip(" ,")
            price = bd.pos(k.get("SchumZchiya"))
            status = next((label for mark, label in STATUS if mark in name), None)
            if status or not price or not name:
                name, price, status = None, None, status or "לא נמכר"
            # in reduced-price tenders the published win is a price per sqm; the land payment is TmuraMufchetet
            win = bd.pos(k.get("TmuraMufchetet")) if name and b.get("KodSugMichraz") == REDUCED else price
            # for hotels the source does not say what the capacity counts, so it is not shown as housing units
            units, appraisal, dev = bd.pos(k.get("Kibolet")) if cat != 6 else None, bd.pos(k.get("mechirShuma")), bd.pos(k.get("HotzaotPituach"))
            company = bool(name) and is_business(name)
            if not (company or (units or 0) >= 5 or cat in (1, 2, 3, 4, 5, 6)):
                continue
            bids = [y for y in k.get("mpHatzaaotMitcham") or [] if bd.pos(y.get("HatzaaSum")) and y.get("HatzaaDescription") != bd.BID_DISQUALIFIED]
            lot = (k.get("MitchamName") or "").strip()
            key = (lot, name, price, appraisal, dev, k.get("Shetach"), tuple(sorted(y["HatzaaSum"] for y in bids)))
            if name and key in seen:
                continue          # the source repeats some lots
            seen.add(key)
            parts = partners(name) if name else []
            for p in filter(None, parts):
                c = spell.setdefault(bd.entity_key(p), {})
                c[p] = c.get(p, 0) + 1
            lots.append({"n": lot, "u": units, "a": appraisal, "d": dev, "w": win, "b": len(bids) or None, "p": parts, "s": status})
        if not lots:
            continue
        hood = (b.get("Shchuna") or "").strip()
        place, _ = bd.place_name(b.get("KodYeshuv"), hood, cities)
        rows.append({"i": tid, "t": b.get("MichrazName"), "d": day, "c": cat, "pl": place, "h": hood if hood != place else "",
                     "r": codes.get(66, {}).get(b.get("KodMerchav"), ""), "l": lots})
    canon = {k: max(v, key=v.get) for k, v in spell.items()}
    names = sorted(set(canon.values()))
    idx = {n: i for i, n in enumerate(names)}
    for r in rows:
        r["l"] = [[l["n"], l["u"], l["a"], l["d"], l["w"], l["b"], sorted({idx[canon[bd.entity_key(p)]] if p else -1 for p in l["p"]}, reverse=True), l["s"]] for l in r["l"]]
    rows.sort(key=lambda r: (r["d"], r["i"]), reverse=True)
    return {"meta": {"from": d0, "to": d1, "fetched": fetched, "source_tenders": len(tenders), "failed": len(failed)}, "cats": CATS, "names": names, "rows": rows}


def main():
    data = build()
    (HERE / "system.json").write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    page = (HERE / "system.html").read_text(encoding="utf-8")
    assert "__DATA__" in page
    out = page.replace("__DATA__", json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/"))
    (HERE / "index.html").write_text(out, encoding="utf-8")
    lots = [l for r in data["rows"] for l in r["l"]]
    print(data["meta"], len(data["rows"]), "tenders", len(lots), "lots", sum(l[7] is None for l in lots), "sold", len(data["names"]), "developers", f"{len(out.encode()):,} bytes")


if __name__ == "__main__":
    main()

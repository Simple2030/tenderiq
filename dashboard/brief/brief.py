"""
brief.py
========
A pre-bid report for one Israel Land Authority tender, from the authority's
own published results: the area's tender history, who won and for how much,
how many bids each lot drew, and, from comparable lots, the expected winning
range, the share of bids that won at each level, and the companies most
likely to compete.

The source publishes every bid amount but names only the winner, so the
"likely players" are past winners nearby, not past bidders.

Comparable lots, narrowest set with enough lots (MIN_LOTS with an appraisal):
  1. same city or area, same category (tender type and land use)
  2. same city or area, any residential category
  3. same RMI region, same category
With --backtest only lots decided before the tender's committee date are used,
and the report sets the forecast beside what actually happened.

Usage:
  python3 dashboard/brief/brief.py <tender: id like 20250345 or name like 345/2025> [--raw output/rmi_raw_5y.json.gz] [--backtest]
"""
import argparse
import gzip
import json
import statistics as st
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "dashboard"))
import build_data as bd  # noqa: E402

MIN_LOTS = 12
MIN_BIDS_PER_BAND = 20
RESIDENTIAL = {"מגורים · שוק חופשי", "מגורים · מחיר מטרה / למשתכן", "דיור להשכרה"}


def q(vals, p):
    s = sorted(v for v in vals if v is not None)
    if not s:
        return None
    i = (len(s) - 1) * p
    lo, hi = int(i), min(int(i) + 1, len(s) - 1)
    return s[lo] + (s[hi] - s[lo]) * (i - lo)


def quart(vals):
    v = [x for x in vals if x is not None]
    return {"n": len(v), "q10": q(v, .1), "q25": q(v, .25), "q50": q(v, .5), "q75": q(v, .75), "q90": q(v, .9),
            "min": min(v) if v else None, "max": max(v) if v else None}


BID_BANDS = ((1, 3, "1–3"), (4, 10, "4–10"), (11, 30, "11–30"), (31, 10**6, "31+"))
SCENARIO_MIN = 8


def reserve_band(pct):
    """Reserve price as a share of the appraisal, published before bidding."""
    if pct is None:
        return None
    return 0 if pct < 5 else 1 if pct < 15 else 2 if pct < 30 else 3


def scenarios(comp, wider):
    """Win / appraisal by how many valid bids a lot drew: the price at each level of competition."""
    out = []
    for lo, hi, label in BID_BANDS:
        own = [l["vs_appraisal_pct"] for l in comp if l["bidders"] and lo <= l["bidders"] <= hi]
        src = "comparable"
        if sum(1 for v in own if v is not None) < SCENARIO_MIN:
            own = [l["vs_appraisal_pct"] for l in wider if l["bidders"] and lo <= l["bidders"] <= hi]
            src = "region"
        out.append({"bids": label, "lo": lo, "hi": hi, "src": src, **quart(own)})
    return out


def residuals():
    """Forecast errors measured by calibrate.py (actual minus forecast median, in points of the appraisal)."""
    f = Path(__file__).resolve().parent / "calibration.json"
    if not f.exists():
        return None
    c = json.loads(f.read_text(encoding="utf-8"))
    r = [x["actual"] - x["q50"] for x in c["rows"]]
    return {"n": len(r), "since": c["summary"]["since"], "summary": c["summary"],
            **{k: q(r, p) for k, p in (("r10", .1), ("r25", .25), ("r50", .5), ("r75", .75), ("r90", .9))}}


def find_tender(raw, key):
    for body in raw["categories"].values():
        for t in body["tenders"]:
            b = t["basic"]
            if str(b.get("MichrazID")) == key or b.get("MichrazName") == key:
                return t
    return None


def win_curve(lots):
    """Share of valid bids that won, by bid / appraisal, sparse bands merged."""
    edges = [0, 50, 70, 80, 90, 100, 110, 120, 140, 170, 10**9]
    bands = [{"lo": a, "hi": b, "n": 0, "won": 0} for a, b in zip(edges, edges[1:])]
    for l in lots:
        if not l["appraisal"]:
            continue
        for b in l["bids"]:
            if b.get("dq"):
                continue
            r = b["sum"] / l["appraisal"] * 100
            band = next(x for x in bands if x["lo"] <= r < x["hi"])
            band["n"] += 1
            band["won"] += 1 if b["win"] else 0
    while len(bands) > 1 and bands[-1]["n"] < MIN_BIDS_PER_BAND:
        t = bands.pop(); bands[-1].update(hi=t["hi"], n=bands[-1]["n"] + t["n"], won=bands[-1]["won"] + t["won"])
    while len(bands) > 1 and bands[0]["n"] < MIN_BIDS_PER_BAND:
        t = bands.pop(0); bands[0].update(lo=t["lo"], n=bands[0]["n"] + t["n"], won=bands[0]["won"] + t["won"])
    return [dict(b, share=b["won"] / b["n"] * 100 if b["n"] else None) for b in bands if b["n"]]


def players(lots):
    agg = {}
    for l in lots:
        if l["kind"] != "חברה":
            continue
        for p in l["partners"]:
            a = agg.setdefault(p, {"name": p, "lots": 0, "joint": 0, "total": 0.0, "last": "", "vs": [], "places": set()})
            a["lots"] += 1
            a["joint"] += 1 if l["joint"] else 0
            a["total"] += l["total_cost"] if not l["joint"] else 0
            a["last"] = max(a["last"], l["date"] or "")
            a["places"].add(l["place"])
            if l["vs_appraisal_pct"] is not None:
                a["vs"].append(l["vs_appraisal_pct"])
    out = []
    for a in agg.values():
        out.append({"name": a["name"], "lots": a["lots"], "joint": a["joint"], "total_m": a["total"] / 1e6, "last": a["last"],
                    "med_vs": st.median(a["vs"]) if a["vs"] else None, "places": sorted(a["places"])[:4]})
    return sorted(out, key=lambda x: (-x["lots"], -x["total_m"]))


def history(raw, place, cutoff, cities):
    """Every tender in the place, priced or not, with what it offered and how it ended."""
    rows = []
    for body in raw["categories"].values():
        for t in body["tenders"]:
            b, det = t["basic"], t["details"]
            hood = (b.get("Shchuna") or "").strip() or None
            pl, _ = bd.place_name(b.get("KodYeshuv"), hood, cities)
            d = (b.get("VaadaDate") or "")[:10]
            if pl != place or (cutoff and d >= cutoff):
                continue
            tiks = det.get("Tik") or []
            priced = [k for k in tiks if (k.get("SchumZchiya") or 0) > 0]
            bids = [len([y for y in k.get("mpHatzaaotMitcham") or [] if (y.get("HatzaaSum") or 0) > 0 and y.get("HatzaaDescription") != 3]) for k in priced]
            vs = [(k["SchumZchiya"] / k["mechirShuma"] - 1) * 100 for k in priced if k.get("mechirShuma")]
            rows.append({"date": d, "tender": b.get("MichrazName"), "id": b.get("MichrazID"), "hood": hood,
                         "cat": bd.segment(b.get("KodSugMichraz"), b.get("KodYeudMichraz"), bd.pos(b.get("YechidotDiur"))),
                         "units": bd.pos(b.get("YechidotDiur")), "offered": len(tiks), "priced": len(priced),
                         "total_m": sum(k["SchumZchiya"] + (k.get("HotzaotPituach") or 0) for k in priced) / 1e6,
                         "med_bids": st.median(bids) if bids else None, "med_vs": st.median(vs) if vs else None,
                         "winners": sorted({(k.get("ShemZoche") or "").strip() for k in priced})[:4],
                         "url": f"https://apps.land.gov.il/MichrazimSite/#/michraz/{b.get('MichrazID')}"})
    return sorted(rows, key=lambda r: r["date"], reverse=True)


def make_report(raw, data, cities, codes, t, backtest):
    """The report for tender t; data is build_data.build(raw, ...), built once."""
    class A: pass
    a = A(); a.backtest = backtest
    b, det = t["basic"], t["details"]
    hood = (b.get("Shchuna") or "").strip() or None
    place, _ = bd.place_name(b.get("KodYeshuv"), hood, cities)
    cat = bd.segment(b.get("KodSugMichraz"), b.get("KodYeudMichraz"), bd.pos(b.get("YechidotDiur")))
    region = codes.get(66, {}).get(b.get("KodMerchav"))
    vaada = (b.get("VaadaDate") or "")[:10]
    cutoff = vaada if a.backtest else None

    lots = [l for l in data["lots"] if not l["duplicate_of"] and (not cutoff or l["date"] < cutoff) and l["tender_id"] != b.get("MichrazID")]
    use = codes.get(bd.LAND_USE_TABLE, {}).get(b.get("KodYeudMichraz"))
    # narrowest first; land use separates high-rise from low-rise, which price very differently
    tiers = [(f"{place}, {cat}, {use}", lambda l: l["place"] == place and l["cat"] == cat and l["land_use"] == use),
             (f"{place}, {cat}", lambda l: l["place"] == place and l["cat"] == cat),
             (f"{place}, כל מגרשי המגורים", lambda l: l["place"] == place and l["cat"] in RESIDENTIAL),
             (f"מרחב {region}, {cat}, {use}", lambda l: l["region"] == region and l["cat"] == cat and l["land_use"] == use),
             (f"מרחב {region}, {cat}", lambda l: l["region"] == region and l["cat"] == cat)]
    # the target's reserve band (median over its lots) and a two-year recency window narrow the set further when it stays large enough
    tres = [bd.pos(k.get("MechirSaf")) / bd.pos(k.get("mechirShuma")) * 100 for k in det.get("Tik") or [] if bd.pos(k.get("MechirSaf")) and bd.pos(k.get("mechirShuma"))]
    rband = reserve_band(st.median(tres)) if tres else None
    since = (date.fromisoformat(vaada) if vaada else date.today()).replace(year=(date.fromisoformat(vaada) if vaada else date.today()).year - 2).isoformat()
    tier_name, comp, narrowing = tiers[-1][0], [], []
    for name, f in tiers:
        base = [l for l in lots if f(l)]
        for recent, res in ((True, True), (False, True), (True, False), (False, False)):
            if res and rband is None:
                continue
            cand = [l for l in base if (not recent or (l["date"] or "") >= since) and (not res or reserve_band(l["reserve_of_appraisal_pct"]) == rband)]
            if sum(1 for l in cand if l["appraisal"]) >= MIN_LOTS:
                tier_name, comp = name, cand
                narrowing = (["שנתיים אחרונות"] if recent else []) + (["מחיר סף דומה מול השומה"] if res else [])
                break
        if comp:
            break
    if not comp:
        comp = [l for l in lots if tiers[-1][1](l)]
    wider = [l for l in lots if l["region"] == region and l["cat"] == cat]
    vs, gaps = quart([l["vs_appraisal_pct"] for l in comp]), quart([l["gap_pct"] for l in comp])
    bids = quart([l["bidders"] for l in comp])
    single = sum(1 for l in comp if l["bidders"] == 1)

    err = residuals()
    target = []
    for k in det.get("Tik") or []:
        appr, res = bd.pos(k.get("mechirShuma")), bd.pos(k.get("MechirSaf"))
        floor = res or 0.0  # a winning bid cannot be below the reserve price
        row = {"lot": (k.get("MitchamName") or "").strip(), "area": bd.pos(k.get("Shetach")), "appraisal": appr, "reserve": res,
               "dev": bd.pos(k.get("HotzaotPituach")), "units": None,
               "range": {p: appr * (1 + vs[p] / 100) for p in ("q10", "q25", "q50", "q75", "q90")} if appr and vs["n"] else None,
               # bands set by the measured errors of past forecasts, so a 50% band held half of past outcomes
               "calibrated": {k: max(floor, appr * (1 + (vs["q50"] + err[r]) / 100)) for k, r in
                              (("p10", "r10"), ("p25", "r25"), ("p50", "r50"), ("p75", "r75"), ("p90", "r90"))} if appr and vs["n"] and err else None}
        if a.backtest:
            w = bd.pos(k.get("SchumZchiya"))
            vb = [y for y in k.get("mpHatzaaotMitcham") or [] if (y.get("HatzaaSum") or 0) > 0 and y.get("HatzaaDescription") != 3]
            row["actual"] = {"winner": (k.get("ShemZoche") or "").strip(), "win": w, "bids": len(vb),
                             "vs": (w / appr - 1) * 100 if w and appr else None}
        target.append(row)

    report = {
        "generated": date.today().isoformat(), "backtest": a.backtest, "source_range": [raw["date_from"], raw["date_to"]],
        "tender": {"id": b.get("MichrazID"), "name": b.get("MichrazName"), "place": place, "hood": hood, "region": region,
                   "cat": cat, "type": codes.get(215, {}).get(b.get("KodSugMichraz")), "use": codes.get(bd.LAND_USE_TABLE, {}).get(b.get("KodYeudMichraz")),
                   "units": bd.pos(b.get("YechidotDiur")), "vaada": vaada, "max_to_win": det.get("MaxToWin"),
                   "url": f"https://apps.land.gov.il/MichrazimSite/#/michraz/{b.get('MichrazID')}"},
        "comparables": {"tier": tier_name, "narrowing": narrowing, "reserve_band": rband,
                        "scenarios": scenarios(comp, wider), "lots": len(comp), "with_appraisal": sum(1 for l in comp if l["appraisal"]),
                        "tenders": len({l["tender_id"] for l in comp}),
                        "from": min((l["date"] for l in comp), default=None), "to": max((l["date"] for l in comp), default=None),
                        "vs": vs, "gap": gaps, "bids": bids, "single": single, "curve": win_curve(comp),
                        "lots_list": sorted(({"date": l["date"], "tender": l["tender"], "place": l["place"], "lot": l["lot"], "winner": l["winner"],
                                              "kind": l["kind"], "win_m": l["win"] / 1e6, "vs": l["vs_appraisal_pct"], "bids": l["bidders"],
                                              "gap": l["gap_pct"], "url": l["url"]} for l in comp), key=lambda r: r["date"], reverse=True)},
        "accuracy": err,
        "players_local": players([l for l in lots if l["place"] == place and l["cat"] in RESIDENTIAL])[:12],
        "players_region": players([l for l in lots if l["region"] == region and l["cat"] == cat])[:12],
        "history": history(raw, place, cutoff, cities),
        "target": target,
    }
    return report


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("tender")
    ap.add_argument("--raw", default=str(ROOT / "output" / "rmi_raw_5y.json.gz"))
    ap.add_argument("--backtest", action="store_true")
    ap.add_argument("--out", default=None)
    a = ap.parse_args()
    raw = json.load(gzip.open(a.raw, "rt", encoding="utf-8"))
    cities, codes = bd.load_city_names(), bd.load_codes()
    t = find_tender(raw, a.tender)
    if not t:
        sys.exit(f"tender {a.tender} not found in {a.raw} (only tenders with published results are there)")
    report = make_report(raw, bd.build(raw, cities, codes), cities, codes, t, a.backtest)
    b = t["basic"]; vs, bids = report["comparables"]["vs"], report["comparables"]["bids"]
    place, cat, tier_name, c = report["tender"]["place"], report["tender"]["cat"], report["comparables"]["tier"], report["comparables"]
    out = Path(a.out) if a.out else ROOT / "dashboard" / "brief" / f"brief_{b.get('MichrazID')}{'_backtest' if a.backtest else ''}.json"
    out.write_text(json.dumps(report, ensure_ascii=False, indent=1, default=list), encoding="utf-8")
    c = report["comparables"]
    print(f"{report['tender']['name']} · {place} · {cat} · {tier_name}: {c['lots']} lots, vs appraisal {vs['q25']}/{vs['q50']}/{vs['q75']}, bids {bids['q50']}")
    print("written", out)


if __name__ == "__main__":
    main()

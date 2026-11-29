"""
calibrate.py
============
How well does the brief's forecast hold? For every residential tender with
priced lots decided in the window, rebuild the forecast from lots decided
before its committee date only, then compare each lot's actual win / appraisal
with the forecast band.

A well-calibrated band holds about half the actual wins between the lower and
upper quartile, and about a quarter on each side.

Usage: python3 dashboard/brief/calibrate.py [--raw ...] [--since 2025-11-29]
Writes dashboard/brief/calibration.json.
"""
import argparse
import gzip
import json
from pathlib import Path

import brief as br

ROOT = br.ROOT


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--raw", default=str(ROOT / "output" / "rmi_raw_5y.json.gz"))
    ap.add_argument("--since", default="2025-11-29")
    a = ap.parse_args()
    raw = json.load(gzip.open(a.raw, "rt", encoding="utf-8"))
    cities, codes = br.bd.load_city_names(), br.bd.load_codes()
    data = br.bd.build(raw, cities, codes)
    rows = []
    for body in raw["categories"].values():
        for t in body["tenders"]:
            b = t["basic"]
            d = (b.get("VaadaDate") or "")[:10]
            cat = br.bd.segment(b.get("KodSugMichraz"), b.get("KodYeudMichraz"), br.bd.pos(b.get("YechidotDiur")))
            if d < a.since or cat not in br.RESIDENTIAL:
                continue
            if not any((k.get("SchumZchiya") or 0) > 0 and k.get("mechirShuma") for k in t["details"].get("Tik") or []):
                continue
            r = br.make_report(raw, data, cities, codes, t, True)
            c = r["comparables"]
            if c["vs"]["n"] < br.MIN_LOTS:
                continue
            for lot in r["target"]:
                act = lot.get("actual") or {}
                if act.get("vs") is None:
                    continue
                v = act["vs"]
                sc = next((x for x in c["scenarios"] if act.get("bids") and x["lo"] <= act["bids"] <= x["hi"]), None)
                rows.append({"q10": c["vs"]["q10"], "q90": c["vs"]["q90"],
                             "sc_q25": sc and sc["q25"], "sc_q75": sc and sc["q75"], "sc_q50": sc and sc["q50"],"tender": r["tender"]["name"], "place": r["tender"]["place"], "cat": r["tender"]["cat"], "tier": c["tier"],
                             "q25": c["vs"]["q25"], "q50": c["vs"]["q50"], "q75": c["vs"]["q75"], "actual": v,
                             "pos": "below" if v < c["vs"]["q25"] else "above" if v > c["vs"]["q75"] else "inside",
                             "bids": act.get("bids"), "bids_q25": c["bids"]["q25"], "bids_q75": c["bids"]["q75"],
                             "local": not c["tier"].startswith("מרחב")})
    n = len(rows)
    summary = {"since": a.since, "lots": n, "tenders": len({r["tender"] for r in rows})}
    for k in ("inside", "below", "above"):
        summary[k + "_pct"] = sum(1 for r in rows if r["pos"] == k) / n * 100 if n else None
    loc = [r for r in rows if r["local"]]
    summary["local_lots"] = len(loc)
    summary["local_inside_pct"] = sum(1 for r in loc if r["pos"] == "inside") / len(loc) * 100 if loc else None
    few = [r for r in rows if r["bids"] is not None and r["bids_q25"] is not None and r["bids"] < r["bids_q25"]]
    summary["few_bidders_lots"] = len(few)
    summary["few_bidders_below_pct"] = sum(1 for r in few if r["pos"] == "below") / len(few) * 100 if few else None
    summary["wide_inside_pct"] = sum(1 for r in rows if r["q10"] <= r["actual"] <= r["q90"]) / n * 100 if n else None
    scn = [r for r in rows if r["sc_q25"] is not None]
    summary["scenario_lots"] = len(scn)
    summary["scenario_inside_pct"] = sum(1 for r in scn if r["sc_q25"] <= r["actual"] <= r["sc_q75"]) / len(scn) * 100 if scn else None
    summary["scenario_abs_err_median_pts"] = sorted(abs(r["actual"] - r["sc_q50"]) for r in scn)[len(scn) // 2] if scn else None
    summary["abs_err_median_pts"] = sorted(abs(r["actual"] - r["q50"]) for r in rows)[n // 2] if n else None
    out = Path(__file__).resolve().parent / "calibration.json"
    out.write_text(json.dumps({"summary": summary, "rows": rows}, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()

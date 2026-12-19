"""Independent diagnostics. Executed forecasts only; no promotion or sizing authority."""

import json
from collections import defaultdict
from statistics import fmean

from . import cloud_skills, execution


def review(db):
    # Score frozen probabilities on subsequent fills. Avoid duplicating flow variants.
    reports = {}
    for agent in cloud_skills.AGENTS:
        rows = db.execute(
            """SELECT f.day, f.payload FROM forward f
             JOIN skills s ON s.id=f.book WHERE s.agent=? AND json_extract(f.payload,'$.status')='done'
             ORDER BY f.day,f.slot""",
            (agent,),
        )
        daily = defaultdict(list)
        predictions = []
        for day, payload in rows:
            row = json.loads(payload)
            if (
                row.get("revision") != execution.REVISION
                or not row.get("asof", "9999") < day
            ):
                continue
            net = row["r"][1]
            prob = row.get("prior", {}).get("probability")
            if prob is not None and 0 <= prob <= 1:
                predictions.append((prob - int(net > 0)) ** 2)
            if row.get("benchmark"):
                daily[day].append(net - row["benchmark"]["r"][1])
        paired = [fmean(values) for values in daily.values()]
        reports[agent] = {
            "forecasts": len(predictions),
            "brier": fmean(predictions) if predictions else None,
            "baseline": 0.25,
            "days": len(paired),
            "pairs": sum(map(len, daily.values())),
            "mean_excess_bp": 10000 * fmean(paired) if paired else None,
        }
    return reports

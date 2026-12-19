"""Lots, appraisals and every bid from the RMI tender file the GitHub Action fetches.

A lot is the unit that is won. For each lot RMI publishes its appraisal (mechirShuma), its
development costs (HotzaotPituach), the winning sum (SchumZchiya) and, often, every bid submitted
(mpHatzaaotMitcham). In multi-lot tenders the bid list can cover the whole tender rather than the
lot, so bid-level analysis uses single-lot tenders only; lot-level ratios use every lot.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

DEFAULT_PATH = Path(__file__).resolve().parent.parent / "output" / "rmi_raw.json"

CATEGORIES = {
    "yazamot": "מגורים ליזמים",
    "malonaut": "מלונאות",
    "mechir_lemishtaken": "מחיר למשתכן",
}



@dataclass
class Lot:
    category: str
    tender: str
    tender_id: int
    lot_id: str
    region: int | None
    settlement: int | None
    neighbourhood: str
    units: int | None
    area_sqm: float | None
    appraisal: float | None
    dev_costs: float | None
    winning_bid: float | None
    winner: str
    decided: str  # ISO date of the tender committee (VaadaDate), or closing date
    lots_in_tender: int
    bids: list[float] = field(default_factory=list)
    plans: list[str] = field(default_factory=list)

    @property
    def win_ratio(self) -> float | None:
        if self.winning_bid and self.appraisal:
            return self.winning_bid / self.appraisal
        return None

    @property
    def single_lot(self) -> bool:
        return self.lots_in_tender == 1


def load(path: str | Path = DEFAULT_PATH) -> dict:
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def settlement_name(data: dict, code: int | None) -> str:
    """The settlement's name from the CBS list the fetch stores, or its code when the list is missing."""
    if code is None:
        return "—"
    return (data.get("settlements") or {}).get(str(code)) or f"יישוב {code}"


DEVELOPER_MIN_UNITS = 10  # below this a "developer" lot is mostly a build-your-own-home plot


def developer(lots: list[Lot]) -> list[Lot]:
    """Lots a developer competes for. RMI's developer category also holds single-family plots that
    households buy; they have their own bidders and prices, and on the full history they are half
    the single-lot tenders, so they would drown the developer market. A lot of unknown size stays."""
    return [lot for lot in lots if lot.units is None or lot.units >= DEVELOPER_MIN_UNITS]


def lots(data: dict, category: str | None = None) -> list[Lot]:
    out: list[Lot] = []
    for cat, block in data["categories"].items():
        if category and cat != category:
            continue
        for tender in block["tenders"]:
            det = tender.get("details") or {}
            tiks = det.get("Tik") or []
            decided = (det.get("VaadaDate") or det.get("SgiraDate") or "")[:10]
            for tik in tiks:
                bids = [b["HatzaaSum"] for b in tik.get("mpHatzaaotMitcham") or [] if b.get("HatzaaSum")]
                out.append(
                    Lot(
                        category=cat,
                        tender=det.get("MichrazName", ""),
                        tender_id=det.get("MichrazID", 0),
                        lot_id=tik.get("TikID", ""),
                        region=det.get("KodMerchav"),
                        settlement=det.get("KodYeshuv"),
                        neighbourhood=(det.get("Shchuna") or "").strip(),
                        units=tik.get("Kibolet") or (det.get("YechidotDiur") if len(tiks) == 1 else None),
                        area_sqm=tik.get("Shetach"),
                        appraisal=tik.get("mechirShuma") or None,
                        dev_costs=tik.get("HotzaotPituach") or None,
                        winning_bid=tik.get("SchumZchiya") or None,
                        winner=(tik.get("ShemZoche") or "").strip(),
                        decided=decided,
                        lots_in_tender=len(tiks),
                        bids=sorted(bids, reverse=True),
                        plans=tik.get("Tochnit") or sorted({p["Tochnit"] for p in tik.get("TochnitMigrash") or [] if p.get("Tochnit")}),
                    )
                )
    return out

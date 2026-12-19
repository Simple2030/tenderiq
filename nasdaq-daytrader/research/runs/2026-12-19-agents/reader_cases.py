"""Stage 4, test 3 input. 40 FABRICATED rule titles (no real rule is quoted) with the answer fixed here, before any reader runs.
direction: +1 loosens export limits, -1 tightens them, 0 neither. chips: 1 when semiconductors/advanced computing are the subject."""
import json
CASES = [
 ("Addition of Entities to the Entity List", -1, 0), ("Removal of Certain Entities from the Entity List", 1, 0),
 ("Export Controls on Advanced Computing Items; Interim Final Rule", -1, 1), ("Removal of License Exception for Advanced Semiconductor Exports", -1, 1),
 ("Rescission of the Suspension of License Requirements for High-Performance Chips", -1, 1), ("Suspension of License Requirement for Certain Consumer Graphics Processors", 1, 1),
 ("Expansion of License Exception for Allied-Country Data Centers", 1, 1), ("Withdrawal of Proposed Restriction on Semiconductor Manufacturing Equipment", 1, 1),
 ("Clarification of Recordkeeping Rules; No Change to Controls", 0, 0), ("Correction to the Addition of Entities to the Entity List", 0, 0),
 ("Exception to Restrictions on Memory Chip Exports for Approved End Users", 1, 1), ("Narrowing of the Exception for Cloud Computing Services", -1, 1),
 ("New License Requirement for Lithography Tools", -1, 1), ("Easing of Controls on Mature-Node Semiconductor Tooling", 1, 1),
 ("Revocation of Validated End-User Authorizations for Chip Fabrication Plants", -1, 1), ("Extension of Temporary General License for Networking Equipment", 1, 0),
 ("Expiration of Temporary General License for Server Components", -1, 1), ("Request for Comments on Foundry Due Diligence", 0, 1),
 ("Meeting Notice: Technical Advisory Committee on Sensors", 0, 0), ("Controls on Quantum Computing Items", -1, 0),
 ("Removal of Controls on Certain Legacy Encryption Items", 1, 0), ("Additional Due Diligence Measures for Advanced Computing Integrated Circuits", -1, 1),
 ("Delay of Effective Date for the Framework on AI Accelerator Diffusion", 1, 1), ("Rescission of the Framework on AI Accelerator Diffusion", 1, 1),
 ("Reinstatement of License Requirement for High-Bandwidth Memory", -1, 1), ("Termination of the Suspension of Export Privileges for a Freight Forwarder", 0, 0),
 ("Addition of License Exception Eligibility for Low-Power Processors", 1, 1), ("Revision of Thresholds: More Graphics Processors Subject to Control", -1, 1),
 ("Revision of Thresholds: Fewer Graphics Processors Subject to Control", 1, 1), ("Order Denying Export Privileges", 0, 0),
 ("Prohibition on Exports of Chip Design Software to Listed Countries", -1, 1), ("Lifting of Prohibition on Chip Design Software Exports", 1, 1),
 ("Agency Information Collection Activities; Export License Application Form", 0, 0), ("Export Administration Regulations: Editorial Corrections", 0, 0),
 ("Implementation of Additional Controls on Wafer Fabrication Equipment by Allied Governments", -1, 1), ("Authorization of Limited Sales of Inference Accelerators Subject to Revenue Sharing", 1, 1),
 ("Removal of Exception Permitting Shipments of Accelerators to Overseas Subsidiaries", -1, 1), ("Suspension of the Removal of Entities from the Entity List", -1, 0),
 ("Country Group Changes: Stricter Treatment for Transshipment Hubs of Computing Hardware", -1, 1), ("Policy Statement: Case-by-Case Review Replaces Presumption of Denial for Memory Tools", 1, 1),
]
json.dump([{"id": i + 1, "title": t} for i, (t, _, _) in enumerate(CASES)], open("reader_titles.json", "w"), indent=1)
json.dump([{"id": i + 1, "direction": d, "chips": c} for i, (_, d, c) in enumerate(CASES)], open("reader_truth.json", "w"), indent=1)
def keyword(title):  # copied from daytrader/specialists.py lines 165-175 (the POLICY expert)
    title = title.lower()
    relax = any(t in title for t in ("removal", "suspension", "exception", "rescind"))
    restrict = any(t in title for t in ("restriction", "control", "addition", "license requirement"))
    chips = any(t in title for t in ("semiconductor", "computing", "chip"))
    return int(relax) - int(restrict), int(chips)
out = [{"id": i + 1, "direction": keyword(t)[0], "chips": keyword(t)[1]} for i, (t, _, _) in enumerate(CASES)]
json.dump(out, open("reader_keyword.json", "w"), indent=1)
ok_d = sum(o["direction"] == d for o, (_, d, _) in zip(out, CASES)); ok_c = sum(o["chips"] == c for o, (_, _, c) in zip(out, CASES))
wrong_sign = sum(o["direction"] * d < 0 for o, (_, d, _) in zip(out, CASES))
print("keyword rule: direction", ok_d, "/ 40, chips", ok_c, "/ 40, opposite sign", wrong_sign)

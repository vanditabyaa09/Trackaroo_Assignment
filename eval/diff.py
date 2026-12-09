"""Show every field where the agent disagrees with the label, thread by thread.

Usage: python eval/diff.py --outputs eval/outputs --labels dev/labelled/labels [--field mood]
"""
import argparse
import json
from collections import Counter
from pathlib import Path


def view(field, d):
    v = d.get(field)
    if field == "booking" and v:
        return {"status": v.get("status"), "slot_id": v.get("slot_id")}
    if field == "sales_lead" and v:
        return {"is_lead": v.get("is_lead"), "interest": v.get("interest")}
    return v


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--outputs", default="eval/outputs")
    ap.add_argument("--labels", default="dev/labelled/labels")
    ap.add_argument("--field", default=None)
    a = ap.parse_args()
    wrong = Counter()
    for lf in sorted(Path(a.labels).glob("*.json")):
        lab = json.loads(lf.read_text())
        exp, tid = lab["expected"], lab["thread_id"]
        of = Path(a.outputs) / f"{tid}.json"
        out = (json.loads(of.read_text()).get("output") or {}) if of.exists() else {}
        rows = []
        for field in exp:
            if a.field and field != a.field:
                continue
            if view(field, out) != view(field, exp):
                wrong[field] += 1
                rows.append(f"   {field}: got {view(field, out)} | want {view(field, exp)}")
        if out.get("needs_human"):
            rows.append(f"   (needs_human=true, abstain acceptable={lab.get('acceptable_abstain')})")
        if rows:
            print(f"{tid}  [{lab.get('notes', '')}]")
            print("\n".join(rows))
    print("\nwrong per field:", dict(wrong.most_common()))


if __name__ == "__main__":
    main()

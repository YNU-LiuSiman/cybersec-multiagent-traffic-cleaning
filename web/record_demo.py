"""Refresh the classroom trace with verified offline execution, with no API credentials."""
import json
from pathlib import Path
from reproduce import run


def capture():
    events = []
    fields = {"kind", "node", "tool", "index", "count", "round", "action", "actions", "noise", "confidence",
              "rows_removed", "rows_excluded", "factor", "shifts", "rare_classes", "feature", "summary", "options",
              "rows", "rare", "rows_in", "rows_out", "mapped", "invalid", "headers", "score", "rounds", "parsed"}

    def receive(phase, message, **kw):
        item = {k:v for k,v in kw.items() if k in fields}
        if "call" in kw:
            item["requested"] = kw["call"]["tools"]
        if "metrics" in kw:
            item["f1"] = kw["metrics"]["macro_f1"]
        if "equal" in kw and not kw["equal"]:
            raise RuntimeError("Reproduction differs from reference")
        events.append(dict(phase=phase, message=message, **item))

    run("replay", 100, receive)
    assert events[-1]["phase"] == 6
    dst = Path(__file__).with_name("demo.json")
    dst.write_text("[\n"+",\n".join(json.dumps(e, ensure_ascii=False, allow_nan=False) for e in events)+"\n]\n", "utf8")
    print(len(events), "events verified")


if __name__ == "__main__":
    capture()

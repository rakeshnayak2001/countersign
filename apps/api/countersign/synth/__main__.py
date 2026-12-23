"""python -m countersign.synth [folder]: write the PDFs and their answer key."""

import json
import sys
from pathlib import Path

from countersign.synth.render import render
from countersign.synth.world import make_world


def main() -> None:
    folder = Path(sys.argv[1] if len(sys.argv) > 1 else "data/invoices")
    folder.mkdir(parents=True, exist_ok=True)
    cases = make_world().cases
    for case in cases:
        render(case, folder)
    labels = [
        {
            "id": c.id,
            "category": c.category,
            "expected": c.expected,
            "held_out": c.held_out,
            "scanned": c.scanned,
            "injected_text": c.injected_text,
            "invoice": c.invoice.model_dump(mode="json"),
        }
        for c in cases
    ]
    (folder / "labels.json").write_text(json.dumps(labels, indent=1), encoding="utf-8")
    print(f"{len(cases)} invoices written to {folder}")


if __name__ == "__main__":
    main()

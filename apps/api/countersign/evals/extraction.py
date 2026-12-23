"""python -m countersign.evals.extraction [--split dev|held_out] [--limit N] [--pause S]

Reads the test invoices with a real model and reports how often it was right.
"""

import argparse
import json
import tempfile
import time
from collections import Counter, defaultdict
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from countersign.agents.extractor import Extraction, extract
from countersign.agents.reading import differences
from countersign.llm import Model, ModelUnavailable, default_model
from countersign.synth.render import render
from countersign.synth.world import LabelledCase, make_world

FIELDS = [
    "invoice_number",
    "vendor_tax_id",
    "invoice_date",
    "po_number",
    "currency",
    "subtotal",
    "tax",
    "total",
    "bank_account",
    "lines",
]


def summarise(results: list[tuple[LabelledCase, Extraction]]) -> dict[str, Any]:
    right: Counter[str] = Counter()
    groups: dict[str, Counter[str]] = defaultdict(Counter)
    mistakes = []
    for case, result in results:
        wrong = FIELDS if result.invoice is None else differences(case.invoice, result.invoice)
        right.update(f for f in FIELDS if f not in wrong)
        kind = "injection" if case.injected_text else "scan" if case.scanned else "digital"
        for group in ("all", kind):
            groups[group].update(
                invoices=1,
                fully_correct=not wrong,
                verified=result.verified,
                wrong_but_verified=bool(wrong) and result.verified,
            )
        if wrong:
            mistakes.append({"id": case.id, "wrong": wrong, "problems": result.problems})
    replies = [r for _, result in results for r in result.replies]
    n = max(1, len(results))
    return {
        "field_accuracy": {f: round(right[f] / n, 4) for f in FIELDS},
        "groups": {name: dict(counts) for name, counts in groups.items()},
        "cost_usd_per_invoice": round(sum(r.cost_usd for r in replies) / n, 6),
        "model_seconds_per_invoice": round(sum(r.seconds for r in replies) / n, 2),
        "mistakes": mistakes,
    }


def run(model: Model, cases: list[LabelledCase], pause: float = 0) -> dict[str, Any]:
    results, failed = [], []
    with tempfile.TemporaryDirectory() as folder:
        for case in cases:
            document = render(case, Path(folder)).read_bytes()
            try:
                results.append((case, extract(document, model)))
            except ModelUnavailable as error:
                failed.append({"id": case.id, "error": str(error)})
                if len(failed) >= 3 and not results:
                    break  # a bad key or no quota: do not keep trying
            time.sleep(pause)
    return {
        "models": sorted({r.model for _, result in results for r in result.replies}),
        "asked_for": len(cases),
        "not_measured": failed,  # provider failures are reported, never counted as right or wrong
        **summarise(results),
    }


def markdown(report: dict[str, Any]) -> str:
    rows = [
        "| Invoices | Count | Fully correct | Verified | Wrong but verified |",
        "|" + "---|" * 5,
    ]
    for name, g in report["groups"].items():
        rows.append(
            f"| {name} | {g['invoices']} | {g['fully_correct']} | {g['verified']} "
            f"| {g['wrong_but_verified']} |"
        )
    fields = ["| Field | Accuracy |", "|---|---|"]
    fields += [f"| {name} | {value:.1%} |" for name, value in report["field_accuracy"].items()]
    return "\n".join(
        [
            f"## Invoice reading: {', '.join(report['models']) or 'no model answered'}",
            "",
            f"{report['split']} split, {report['at']}. "
            f"{len(report['not_measured'])} of {report['asked_for']} could not be measured.",
            "",
            *rows,
            "",
            *fields,
            "",
            f"Average per invoice: ${report['cost_usd_per_invoice']:.6f} at paid prices, "
            f"{report['model_seconds_per_invoice']} s of model time.",
        ]
    )


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--split", choices=["dev", "held_out"], default="dev")
    parser.add_argument("--limit", type=int)
    parser.add_argument("--pause", type=float, default=5, help="seconds between invoices")
    parser.add_argument("--out", type=Path, default=Path("data/extraction.json"))
    args = parser.parse_args()
    cases = [c for c in make_world().cases if c.held_out == (args.split == "held_out")]
    try:
        model = default_model()
    except ModelUnavailable as error:
        raise SystemExit(str(error)) from error
    report = run(model, cases[: args.limit], args.pause)
    report |= {"split": args.split, "at": datetime.now(UTC).isoformat(timespec="minutes")}
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report, indent=1), encoding="utf-8")
    print(markdown(report))
    if report["not_measured"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()

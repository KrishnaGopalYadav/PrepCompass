"""Score classifier predictions against a human-reviewed gold-set JSON file.

Each record requires: exam_id, question_id, expected_topic_ids, predicted_topic_ids.
Records without an adjudicated expected label are invalid and must not be scored.
"""
from __future__ import annotations
import argparse
import json
from collections import defaultdict
from pathlib import Path

VALID_EXAMS = {"upsc_cse", "upsc_ifos", "uppsc_pcs", "uppsc_acf_rfo"}


def score(records: list[dict]) -> dict:
    if not records:
        raise ValueError("Gold set is empty; no accuracy claim can be made.")
    seen = set()
    tp = fp = fn = exact = 0
    per_exam = defaultdict(lambda: {"records": 0, "exact": 0, "tp": 0, "fp": 0, "fn": 0})
    for row in records:
        exam = row.get("exam_id")
        if exam not in VALID_EXAMS:
            raise ValueError(f"Unsupported or missing exam_id: {exam!r}")
        if row.get("adjudicated") is not True:
            raise ValueError(f"Record {row.get('question_id')} is not adjudicated.")
        key = (exam, str(row.get("question_id", "")))
        if not key[1] or key in seen:
            raise ValueError(f"Missing or duplicate question_id: {key}")
        seen.add(key)
        expected = set(row.get("expected_topic_ids") or [])
        predicted = set(row.get("predicted_topic_ids") or [])
        if not expected and not row.get("expected_unmapped", False):
            raise ValueError(f"Record {key} needs expected_topic_ids or expected_unmapped=true.")
        if expected and row.get("expected_unmapped", False):
            raise ValueError(f"Record {key} cannot be mapped and expected_unmapped.")
        row_tp, row_fp, row_fn = len(expected & predicted), len(predicted - expected), len(expected - predicted)
        tp += row_tp; fp += row_fp; fn += row_fn
        exact += expected == predicted
        bucket = per_exam[exam]
        bucket["records"] += 1; bucket["exact"] += expected == predicted
        bucket["tp"] += row_tp; bucket["fp"] += row_fp; bucket["fn"] += row_fn

    precision = tp / (tp + fp) if tp + fp else 0.0
    recall = tp / (tp + fn) if tp + fn else 0.0
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    return {
        "records": len(records), "micro_precision": round(precision, 4),
        "micro_recall": round(recall, 4), "micro_f1": round(f1, 4),
        "exact_set_accuracy": round(exact / len(records), 4),
        "per_exam": {
            exam: {
                "records": values["records"],
                "exact_set_accuracy": round(values["exact"] / values["records"], 4),
                "micro_precision": round(values["tp"] / (values["tp"] + values["fp"]), 4) if values["tp"] + values["fp"] else 0.0,
                "micro_recall": round(values["tp"] / (values["tp"] + values["fn"]), 4) if values["tp"] + values["fn"] else 0.0,
            } for exam, values in sorted(per_exam.items())
        },
        "limitations": "Metrics are valid only for the supplied adjudicated sample; they do not establish representativeness or future-cycle accuracy."
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("gold_set", type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    payload = json.loads(args.gold_set.read_text(encoding="utf-8"))
    result = score(payload.get("records", []))
    rendered = json.dumps(result, indent=2)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(rendered + "\n", encoding="utf-8")
    print(rendered)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

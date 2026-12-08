"""Offline evaluation utilities for PrepCompass retrieval quality.

The evaluator is provider-free: it measures retrieval against human-curated
relevant chunk IDs and reports exam/stage scope leakage separately. It does not
grade factual correctness or claim that a benchmark is exhaustive.
"""
from __future__ import annotations

from typing import Any, Callable, Mapping, Sequence


def validate_citation_ids(candidate_ids: Any, retrieved_ids: Sequence[int]) -> list[int]:
    """Validate model-supplied citations against the exact retrieved evidence set."""
    if not isinstance(candidate_ids, list) or not candidate_ids:
        raise ValueError("At least one retrieved citation ID is required")
    allowed = set(retrieved_ids)
    if any(type(item) is not int or item not in allowed for item in candidate_ids):
        raise ValueError("Citation IDs must be integers from the retrieved evidence set")
    return list(dict.fromkeys(candidate_ids))


def evaluate_retrieval_cases(
    cases: Sequence[Mapping[str, Any]],
    retrieve: Callable[[Mapping[str, Any]], Sequence[Mapping[str, Any]]],
    *,
    k: int = 5,
) -> dict[str, Any]:
    """Evaluate ranked results using expected IDs and optional exam/stage scope."""
    if type(k) is not int or k < 1 or k > 50:
        raise ValueError("k must be an integer between 1 and 50")
    if not cases:
        raise ValueError("At least one evaluation case is required")

    evaluated = []
    totals = {"precision_at_k": 0.0, "recall_at_k": 0.0,
              "reciprocal_rank": 0.0, "hit_rate_at_k": 0.0}
    returned_count = scope_violations = 0

    for index, case in enumerate(cases):
        relevant_values = case.get("relevant_chunk_ids") or []
        if any(type(item) is not int for item in relevant_values):
            raise ValueError(f"Case {index} has a non-integer relevant chunk ID")
        relevant = set(relevant_values)
        ranked = list(retrieve(case) or [])[:k]
        ids = [item.get("id") for item in ranked]
        if any(type(item) is not int for item in ids):
            raise ValueError(f"Retriever returned a missing or non-integer chunk ID in case {index}")
        if len(set(ids)) != len(ids):
            raise ValueError(f"Retriever returned duplicate chunk IDs in case {index}")

        hits = len(set(ids) & relevant)
        reciprocal_rank = next((1.0 / rank for rank, chunk_id in enumerate(ids, 1)
                                if chunk_id in relevant), 0.0)
        violations = sum(
            (case.get("exam_id") is not None and item.get("exam_id") != case.get("exam_id"))
            + (case.get("stage") is not None and item.get("stage") != case.get("stage"))
            for item in ranked
        )
        count = len(ranked)
        returned_count += count
        scope_violations += violations
        metrics = {
            "precision_at_k": hits / k,
            "recall_at_k": hits / len(relevant) if relevant else 0.0,
            "reciprocal_rank": reciprocal_rank,
            "hit_rate_at_k": 1.0 if hits else 0.0,
            "relevant_hits": hits, "returned": count,
            "scope_violations": violations,
        }
        for key in totals:
            totals[key] += metrics[key]
        evaluated.append({"case_id": case.get("case_id", str(index + 1)),
                          "query": case.get("query", ""), **metrics})

    case_count = len(evaluated)
    summary = {key: round(value / case_count, 4) for key, value in totals.items()}
    summary.update({
        "scope_violation_rate": round(scope_violations / returned_count, 4) if returned_count else 0.0,
        "scope_violations": scope_violations, "returned_chunks": returned_count,
    })
    return {"k": k, "case_count": case_count, "metrics": summary, "cases": evaluated}

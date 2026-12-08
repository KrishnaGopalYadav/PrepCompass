import pytest

from app.rag_evaluation import evaluate_retrieval_cases, validate_citation_ids


def test_citation_ids_must_belong_to_the_retrieved_evidence():
    assert validate_citation_ids([7, 8, 7], [7, 8, 9]) == [7, 8]
    with pytest.raises(ValueError, match="retrieved evidence"):
        validate_citation_ids([7, 99], [7, 8])
    with pytest.raises(ValueError):
        validate_citation_ids([True], [1])
    with pytest.raises(ValueError):
        validate_citation_ids([], [1])


def test_retrieval_evaluation_reports_ranking_and_scope_leakage():
    cases = [
        {
            "case_id": "cse-polity",
            "query": "fundamental rights",
            "exam_id": "upsc_cse",
            "stage": "preliminary",
            "relevant_chunk_ids": [11, 12],
        },
        {
            "case_id": "ifos-forestry",
            "query": "forest ecology",
            "exam_id": "upsc_ifos",
            "stage": "mains",
            "relevant_chunk_ids": [21],
        },
    ]
    results = {
        "cse-polity": [
            {"id": 11, "exam_id": "upsc_cse", "stage": "preliminary"},
            {"id": 90, "exam_id": "upsc_ifos", "stage": "mains"},
        ],
        "ifos-forestry": [
            {"id": 21, "exam_id": "upsc_ifos", "stage": "mains"},
        ],
    }
    report = evaluate_retrieval_cases(
        cases, lambda case: results[case["case_id"]], k=2
    )
    metrics = report["metrics"]
    assert report["case_count"] == 2
    assert metrics["precision_at_k"] == 0.5
    assert metrics["recall_at_k"] == 0.75
    assert metrics["reciprocal_rank"] == 1.0
    assert metrics["hit_rate_at_k"] == 1.0
    assert metrics["scope_violations"] == 2
    assert metrics["scope_violation_rate"] == pytest.approx(2 / 3, abs=0.0001)


def test_retrieval_evaluation_handles_empty_relevance_and_rejects_bad_inputs():
    report = evaluate_retrieval_cases(
        [{"query": "no known answer", "relevant_chunk_ids": []}],
        lambda _case: [],
        k=3,
    )
    assert report["metrics"]["recall_at_k"] == 0
    assert report["metrics"]["hit_rate_at_k"] == 0
    with pytest.raises(ValueError, match="(?i)at least one"):
        evaluate_retrieval_cases([], lambda _case: [])
    with pytest.raises(ValueError, match="between 1 and 50"):
        evaluate_retrieval_cases([{"relevant_chunk_ids": []}], lambda _case: [], k=0)
    with pytest.raises(ValueError, match="duplicate"):
        evaluate_retrieval_cases(
            [{"relevant_chunk_ids": [1]}],
            lambda _case: [{"id": 1}, {"id": 1}],
            k=2,
        )

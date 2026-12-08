import importlib.util
from pathlib import Path
import pytest

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("pyq_gold_benchmark", ROOT / "scripts" / "score_pyq_gold_set.py")
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


def test_gold_set_reports_exact_and_micro_metrics_per_exam():
    rows = [
        {"exam_id":"upsc_cse","question_id":"1","adjudicated":True,
         "expected_topic_ids":["gs.polity_governance.constitution"],
         "predicted_topic_ids":["gs.polity_governance.constitution"]},
        {"exam_id":"uppsc_pcs","question_id":"2","adjudicated":True,
         "expected_topic_ids":["up.state_specific"],
         "predicted_topic_ids":["gs.polity_governance.constitution"]},
    ]
    result = MODULE.score(rows)
    assert result["records"] == 2
    assert result["exact_set_accuracy"] == 0.5
    assert result["micro_precision"] == 0.5
    assert result["micro_recall"] == 0.5
    assert set(result["per_exam"]) == {"upsc_cse", "uppsc_pcs"}


def test_gold_set_rejects_empty_or_unreviewed_labels():
    with pytest.raises(ValueError, match="empty"):
        MODULE.score([])
    with pytest.raises(ValueError, match="not adjudicated"):
        MODULE.score([{"exam_id":"upsc_cse","question_id":"1","adjudicated":False,
                       "expected_topic_ids":["gs.polity_governance.constitution"],
                       "predicted_topic_ids":[]}])

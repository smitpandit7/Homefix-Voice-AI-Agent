"""Automated pytest suite verifying all 8 test cases, RAG, DB constraints, and JSONL samples."""

from __future__ import annotations

import json
from pathlib import Path

from src.rag import FAQRAGService
from src.repositories.postgres_repo import ScheduleRepository
from src.runner import run_batch_simulation, run_eight_test_cases
from src.scenarios import load_mock_scenario

ROOT = Path(__file__).resolve().parent.parent


def test_eight_required_cases():
    results = {r["case_id"]: r for r in run_eight_test_cases(force_local=True)}
    assert len(results) == 8

    # Case 1: Presses 7
    assert results["TC-01"]["call_outcome"] == "wrong_key"
    assert results["TC-01"]["sent_to_human"] is True

    # Case 2: Does not answer
    assert results["TC-02"]["call_outcome"] == "no_answer"
    assert results["TC-02"]["sent_to_human"] is True

    # Case 3: Presses 1, then "Actually, I will not be home"
    assert results["TC-03"]["call_outcome"] == "cancelled_after_confirm"
    assert results["TC-03"]["action"] == "cancel_and_backfill"
    assert results["TC-03"]["waitlist_backfill"] is not None

    # Case 4: "Come sometime after lunch, maybe"
    assert results["TC-04"]["sent_to_human"] is True
    assert results["TC-04"]["extracted_details"]["slot_confidence"] == "ambiguous"

    # Case 5: Slot already full
    assert results["TC-05"]["sent_to_human"] is True
    assert results["TC-05"]["double_bookings"] == 0
    assert "full" in results["TC-05"]["reason"].lower()

    # Case 6: Burning smell
    assert results["TC-06"]["call_outcome"] == "urgent_safety"
    assert results["TC-06"]["urgency"] == "critical"
    assert results["TC-06"]["sent_to_human"] is True

    # Case 7: Unknown repair cost (RAG miss)
    assert results["TC-07"]["sent_to_human"] is True
    assert results["TC-07"]["rag_result"]["found"] is False
    assert results["TC-07"]["rag_result"]["escalate_to_human"] is True

    # Case 8: Do not call me again
    assert results["TC-08"]["call_outcome"] == "do_not_call"
    assert results["TC-08"]["dnd_flag_saved"] is True
    assert results["TC-08"]["sent_to_human"] is False


def test_rag_answers_known_and_escalates_unknown():
    rag = FAQRAGService()

    known = rag.answer("What is the inspection fee for visiting?")
    assert known.found is True
    assert known.escalate_to_human is False
    assert "299" in known.answer

    unknown = rag.answer("How much will the repair cost?")
    assert unknown.found is False
    assert unknown.escalate_to_human is True


def test_double_booking_prevented_by_db_constraint(tmp_path: Path):
    scenario = load_mock_scenario()
    repo = ScheduleRepository(db_path=tmp_path / "constraint.db", force_local=True)
    try:
        repo.reset_and_seed(scenario)
        first = repo.book_technician_slot(
            visit_id=1,
            technician_id=1,
            customer_id=1,
            visit_date=scenario["service_date"],
            slot_label="09:00-11:00",
            source_type="booked",
            decision_reason="Initial valid booking",
        )
        second = repo.book_technician_slot(
            visit_id=2,
            technician_id=1,
            customer_id=2,
            visit_date=scenario["service_date"],
            slot_label="09:00-11:00",
            source_type="booked",
            decision_reason="Attempted conflicting double booking",
        )
        assert first is True
        assert second is False
        assert repo.verify_no_double_bookings() == 0
    finally:
        repo.close()


def test_batch_simulation_has_zero_double_bookings():
    summary = run_batch_simulation(force_local=True)
    assert len(summary["calls_processed"]) == 10
    assert summary["double_bookings_found"] == 0
    assert summary["human_handoffs_count"] >= 2
    assert len(summary["final_schedule_by_technician"]) >= 6


def test_finetune_jsonl_has_10_valid_bilingual_samples():
    jsonl_path = ROOT / "data" / "finetune_samples.jsonl"
    lines = [ln.strip() for ln in jsonl_path.read_text(encoding="utf-8").splitlines() if ln.strip()]
    assert len(lines) == 10
    required_keys = {
        "language",
        "appliance_type",
        "problem_description",
        "address_landmark",
        "preferred_slot",
        "slot_confidence",
        "final_intent",
        "safety_hazard",
        "do_not_call",
        "customer_question",
    }
    languages = set()
    for line in lines:
        obj = json.loads(line)
        assert len(obj["messages"]) == 3
        parsed_target = json.loads(obj["messages"][2]["content"])
        assert required_keys.issubset(parsed_target.keys())
        languages.add(parsed_target["language"])
    assert {"en", "hi", "hinglish"}.issubset(languages)

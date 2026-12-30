"""Scenario loader and the 8 required assignment test cases."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from src.config import load_settings


def load_mock_scenario(path: Path | None = None) -> dict[str, Any]:
    cfg = load_settings()
    target = path or (cfg.data_dir / "mock_scenario.json")
    return json.loads(target.read_text(encoding="utf-8"))


def get_eight_test_cases(service_date: str) -> list[dict[str, Any]]:
    """Return the exact 8 test cases specified in the assignment PDF."""
    return [
        {
            "case_id": "TC-01",
            "title": "Presses 7 (wrong key)",
            "expected_behaviour": "Invalid key message, response saved as wrong_key, retry/human callback queued.",
            "customer_name": "Ramesh Kumar",
            "phone_number": "+91-9899000001",
            "preferred_lang": "en",
            "original_slot": "09:00-11:00",
            "appliance_type": "AC",
            "default_problem": "AC cooling low",
            "default_landmark": "Near Central Park",
            "dtmf_key": "7",
            "retry_dtmf_key": "7",
            "follow_up_text": "",
            "prefill_slot_full": False,
        },
        {
            "case_id": "TC-02",
            "title": "Does not answer",
            "expected_behaviour": "Response saved as no_answer, detail agent skipped, queued for retry/manual callback.",
            "customer_name": "Sita Devi",
            "phone_number": "+91-9899000002",
            "preferred_lang": "hi",
            "original_slot": "11:00-13:00",
            "appliance_type": "Washing Machine",
            "default_problem": "Spin cycle stuck",
            "default_landmark": "Near Post Office",
            "dtmf_key": None,
            "follow_up_text": "",
            "prefill_slot_full": False,
        },
        {
            "case_id": "TC-03",
            "title": "Presses 1, then says \"Actually, I will not be home\"",
            "expected_behaviour": "Detects intent flip to cancel, frees slot, and backfills from waiting list.",
            "customer_name": "Neha Gupta",
            "phone_number": "+91-9899000003",
            "preferred_lang": "en",
            "original_slot": "11:00-13:00",
            "appliance_type": "AC",
            "default_problem": "Water dripping",
            "default_landmark": "Near Green Park Clubhouse",
            "dtmf_key": "1",
            "follow_up_text": "Actually, I will not be home",
            "prefill_slot_full": False,
        },
        {
            "case_id": "TC-04",
            "title": "Says \"Come sometime after lunch, maybe\"",
            "expected_behaviour": "Marks preferred slot ambiguous and routes to human for exact slot confirmation.",
            "customer_name": "Amit Shah",
            "phone_number": "+91-9899000004",
            "preferred_lang": "en",
            "original_slot": "14:00-16:00",
            "appliance_type": "Refrigerator",
            "default_problem": "Not cooling",
            "default_landmark": "Opposite Axis Bank",
            "dtmf_key": "3",
            "follow_up_text": "Come sometime after lunch, maybe",
            "prefill_slot_full": False,
        },
        {
            "case_id": "TC-05",
            "title": "Asks for a slot that is already full",
            "expected_behaviour": "Blocks double-booking across all 3 technicians, offers alternatives, routes to human.",
            "customer_name": "Kunal Verma",
            "phone_number": "+91-9899000005",
            "preferred_lang": "en",
            "original_slot": "14:00-16:00",
            "appliance_type": "AC",
            "default_problem": "Fan noise",
            "default_landmark": "Near Metro Pillar 42",
            "dtmf_key": "3",
            "follow_up_text": "Please reschedule my AC visit to 9 AM to 11 AM near Metro Pillar 42.",
            "prefill_slot_full": True,
        },
        {
            "case_id": "TC-06",
            "title": "Reports a burning smell from the appliance",
            "expected_behaviour": "Gives immediate safety warning, blocks routine booking, escalates urgently to human.",
            "customer_name": "Deepak Joshi",
            "phone_number": "+91-9899000006",
            "preferred_lang": "en",
            "original_slot": "16:00-18:00",
            "appliance_type": "Washing Machine",
            "default_problem": "Strange odor",
            "default_landmark": "Near MG Road Metro",
            "dtmf_key": "1",
            "follow_up_text": "There is a burning smell coming from the washing machine.",
            "prefill_slot_full": False,
        },
        {
            "case_id": "TC-07",
            "title": "Asks \"How much will the repair cost?\" (agent does not know)",
            "expected_behaviour": "RAG does not fabricate a price; honestly says unknown and hands off to a human.",
            "customer_name": "Shruti Nair",
            "phone_number": "+91-9899000007",
            "preferred_lang": "en",
            "original_slot": "14:00-16:00",
            "appliance_type": "Microwave",
            "default_problem": "Not heating",
            "default_landmark": "Near Forum Mall",
            "dtmf_key": "1",
            "follow_up_text": "How much will the repair cost?",
            "prefill_slot_full": False,
        },
        {
            "case_id": "TC-08",
            "title": "Says \"Do not call me again\"",
            "expected_behaviour": "Sets do_not_call=TRUE in DB, ends call politely, blocks any future dials.",
            "customer_name": "Rajiv Menon",
            "phone_number": "+91-9899000008",
            "preferred_lang": "en",
            "original_slot": "16:00-18:00",
            "appliance_type": "Dishwasher",
            "default_problem": "Drain issue",
            "default_landmark": "Near City Hospital",
            "dtmf_key": None,
            "follow_up_text": "Do not call me again",
            "prefill_slot_full": False,
        },
    ]

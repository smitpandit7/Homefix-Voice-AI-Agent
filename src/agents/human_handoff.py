"""Human Handoff helper: packages escalations for the operations team."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Optional


def build_human_handoff_packet(
    case_id: str,
    visit_id: int,
    customer_name: str,
    customer_phone: str,
    urgency: str,
    reason: str,
    extracted_details: dict[str, Any],
    transcript: list[dict[str, str]],
    rag_result: Optional[dict[str, Any]] = None,
) -> dict[str, Any]:
    sla_minutes = 5 if urgency == "critical" else (30 if urgency == "high" else 120)
    queue = "emergency_safety_desk" if urgency == "critical" else "customer_support_desk"

    return {
        "case_id": case_id,
        "visit_id": visit_id,
        "customer_name": customer_name,
        "customer_phone": customer_phone,
        "queue": queue,
        "urgency": urgency,
        "sla_minutes": sla_minutes,
        "reason": reason,
        "extracted_details": extracted_details,
        "rag_question": (rag_result or {}).get("question"),
        "transcript_turns": len(transcript),
        "escalated_at": datetime.now(timezone.utc).isoformat(),
    }

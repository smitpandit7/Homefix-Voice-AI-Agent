"""Decision Agent: assigns technicians safely, backfills waitlist, or routes to a human."""

from __future__ import annotations

from typing import Any, Optional

from src.config import SLOTS
from src.repositories.postgres_repo import ScheduleRepository
from src.schemas import CustomerDetailExtraction, DecisionResult


def _find_alternative_slots(repo: ScheduleRepository, visit_date: str, appliance_type: str, exclude_slot: str) -> list[str]:
    alternatives: list[str] = []
    for slot in SLOTS:
        if slot == exclude_slot:
            continue
        if repo.find_available_technician(visit_date, slot, appliance_type) is not None:
            alternatives.append(slot)
    return alternatives


def run_decision_agent(
    repo: ScheduleRepository,
    visit_id: int,
    customer_id: int,
    customer_name: str,
    visit_date: str,
    original_slot: str,
    appliance_type: str,
    initial_outcome: str,
    extracted: Optional[CustomerDetailExtraction],
    rag_result: Optional[dict[str, Any]] = None,
) -> DecisionResult:
    """Apply deterministic scheduling policy with DB-enforced double-booking protection."""

    # 1. Do Not Call (highest compliance priority)
    if initial_outcome == "do_not_call" or (extracted and extracted.do_not_call):
        repo.mark_do_not_call(customer_id, reason="Customer opted out during confirmation call")
        repo.update_visit_status(visit_id, "dnd_blocked", urgency="normal")
        return DecisionResult(
            action="dnd_stopped",
            visit_status="dnd_blocked",
            urgency="normal",
            sent_to_human=False,
            reason="Customer requested Do Not Call; DND flag saved and all future calls blocked.",
        )

    # 2. Urgent safety hazard (burning smell / smoke / sparks)
    if extracted and extracted.safety_hazard:
        repo.update_visit_status(
            visit_id,
            "urgent_escalation",
            urgency="critical",
            problem_summary=extracted.problem_description,
            address_landmark=extracted.address_landmark,
        )
        return DecisionResult(
            action="human_handoff",
            visit_status="urgent_escalation",
            urgency="critical",
            sent_to_human=True,
            human_handoff_reason="Urgent safety hazard reported (e.g. burning smell); routine slot blocked and escalated to emergency coordinator.",
            reason="Urgent safety hazard detected; customer warned to unplug appliance and escalated immediately to a human.",
        )

    # 3. Unanswered call
    if initial_outcome == "no_answer":
        repo.update_visit_status(visit_id, "needs_human_review", urgency="normal")
        return DecisionResult(
            action="retry_later",
            visit_status="needs_human_review",
            urgency="normal",
            sent_to_human=True,
            human_handoff_reason="Customer did not answer the confirmation call; needs retry or manual callback.",
            reason="No answer received; logged attempt and queued for retry/manual follow-up.",
        )

    # 4. Wrong DTMF key (after retry or single-shot invalid input)
    if initial_outcome == "wrong_key":
        repo.update_visit_status(visit_id, "needs_human_review", urgency="normal")
        return DecisionResult(
            action="human_handoff",
            visit_status="needs_human_review",
            urgency="normal",
            sent_to_human=True,
            human_handoff_reason="Customer pressed an invalid IVR key; human callback requested to confirm visit.",
            reason="Invalid key pressed repeatedly; visit held and sent to human support for confirmation.",
        )

    # 5. Cancellation (direct press 2 OR intent flip after pressing 1)
    if initial_outcome == "cancelled" or (extracted and extracted.final_intent == "cancel"):
        was_flip = initial_outcome == "confirmed" and extracted and extracted.final_intent == "cancel"
        repo.update_visit_status(visit_id, "cancelled", urgency="normal")
        repo.release_visit_slot(visit_id)

        backfill = repo.backfill_from_waitlist(
            visit_date=visit_date,
            slot_label=original_slot,
            freed_reason=(
                f"Backfilled slot {original_slot} after {customer_name} cancelled following confirmation."
                if was_flip
                else f"Backfilled slot {original_slot} after {customer_name} cancelled tomorrow's visit."
            ),
        )
        if backfill:
            return DecisionResult(
                action="cancel_and_backfill",
                visit_status="cancelled",
                urgency="normal",
                assigned_technician_id=backfill["technician_id"],
                assigned_technician_name=backfill["technician_name"],
                assigned_slot=original_slot,
                waitlist_backfill_customer=backfill["customer_name"],
                sent_to_human=False,
                reason=(
                    f"{'Intent flip to cancel' if was_flip else 'Customer cancelled'}; freed {original_slot} "
                    f"and assigned {backfill['customer_name']} from waitlist to {backfill['technician_name']}."
                ),
            )
        return DecisionResult(
            action="cancel_no_waitlist",
            visit_status="cancelled",
            urgency="normal",
            sent_to_human=False,
            reason=(
                f"{'Intent flip to cancel' if was_flip else 'Customer cancelled'}; freed {original_slot} "
                "(no matching waiting list customer available)."
            ),
        )

    # 6. RAG miss (e.g., customer asks unknown repair cost)
    if rag_result and rag_result.get("escalate_to_human"):
        repo.update_visit_status(visit_id, "needs_human_review", urgency="normal")
        return DecisionResult(
            action="human_handoff",
            visit_status="needs_human_review",
            urgency="normal",
            sent_to_human=True,
            human_handoff_reason=f"Question not answered in FAQ/price list: '{rag_result.get('question')}'",
            reason="FAQ/price list lacks the exact repair cost; escalated politely to a human agent.",
        )

    # 7. Ambiguous / unclear preferred slot (e.g., "Come sometime after lunch, maybe")
    if extracted and (extracted.slot_confidence == "ambiguous" or extracted.final_intent == "clarify"):
        repo.update_visit_status(
            visit_id,
            "needs_human_review",
            urgency="normal",
            problem_summary=extracted.problem_description,
            address_landmark=extracted.address_landmark,
        )
        return DecisionResult(
            action="human_handoff",
            visit_status="needs_human_review",
            urgency="normal",
            sent_to_human=True,
            human_handoff_reason="Customer gave an ambiguous time slot (e.g. 'after lunch, maybe'); needs human confirmation.",
            reason="Preferred time slot is ambiguous; routed to human to lock an exact 2-hour window.",
        )

    # 8. Confirmed or Rescheduled visit — try assigning a skilled technician with DB uniqueness guard
    target_slot = (extracted.preferred_slot if extracted and extracted.preferred_slot else original_slot)
    target_appliance = (extracted.appliance_type if extracted and extracted.appliance_type else appliance_type)
    problem_summary = extracted.problem_description if extracted else None
    landmark = extracted.address_landmark if extracted else None
    source_type = "rescheduled" if (initial_outcome == "reschedule" or target_slot != original_slot) else "booked"

    tech = repo.find_available_technician(visit_date, target_slot, target_appliance)
    if tech is None:
        alternatives = _find_alternative_slots(repo, visit_date, target_appliance, target_slot)
        alt_text = ", ".join(alternatives[:2]) if alternatives else "none tomorrow"
        repo.update_visit_status(
            visit_id,
            "needs_human_review",
            urgency="high",
            problem_summary=problem_summary,
            address_landmark=landmark,
        )
        return DecisionResult(
            action="human_handoff",
            visit_status="needs_human_review",
            urgency="high",
            sent_to_human=True,
            alternative_slots=alternatives,
            human_handoff_reason=(
                f"Requested slot {target_slot} is fully booked across all technicians; "
                f"alternatives: {alt_text}."
            ),
            reason=f"Slot {target_slot} is already full (double-booking prevented); offered {alt_text} and sent to human.",
        )

    reason = (
        f"Rescheduled to {target_slot} and assigned to {tech['full_name']} (skill match: {target_appliance})."
        if source_type == "rescheduled"
        else f"Confirmed {target_slot} and assigned to {tech['full_name']} (skill match: {target_appliance})."
    )
    repo.update_visit_status(
        visit_id,
        "confirmed",
        urgency="normal",
        problem_summary=problem_summary,
        address_landmark=landmark,
    )
    booked = repo.book_technician_slot(
        visit_id=visit_id,
        technician_id=tech["technician_id"],
        customer_id=customer_id,
        visit_date=visit_date,
        slot_label=target_slot,
        source_type=source_type,
        decision_reason=reason,
    )
    if not booked:
        alternatives = _find_alternative_slots(repo, visit_date, target_appliance, target_slot)
        repo.update_visit_status(visit_id, "needs_human_review", urgency="high")
        return DecisionResult(
            action="human_handoff",
            visit_status="needs_human_review",
            urgency="high",
            sent_to_human=True,
            alternative_slots=alternatives,
            human_handoff_reason=f"DB uniqueness constraint blocked double-booking for {target_slot}.",
            reason=f"Slot {target_slot} hit booking conflict (DB guard prevented double-booking); escalated to human.",
        )

    return DecisionResult(
        action="schedule_rescheduled" if source_type == "rescheduled" else "schedule_confirmed",
        visit_status="confirmed",
        urgency="normal",
        assigned_technician_id=tech["technician_id"],
        assigned_technician_name=tech["full_name"],
        assigned_slot=target_slot,
        sent_to_human=False,
        reason=reason,
    )

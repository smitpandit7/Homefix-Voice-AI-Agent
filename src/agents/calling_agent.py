"""Calling Agent: handles the IVR call, DTMF choices, wrong key, no answer, and DND."""

from __future__ import annotations

import re

from src.schemas import CallingResult

IVR_PROMPT = (
    "Hello! This is HomeFix Appliance Repair calling about tomorrow's visit. "
    "Press 1 to confirm tomorrow's visit, 2 to cancel, 3 to reschedule."
)

DND_PATTERNS = [
    r"\bdo not call\b",
    r"\bdon'?t call\b",
    r"\bstop calling\b",
    r"\bremove my number\b",
    r"\bunsubscribe\b",
    r"\bdnd\b",
    r"\bdobara call mat\b",
    r"\bcall mat karo\b",
    r"\bcall mat kijiye\b",
    r"कॉल मत",
    r"दोबारा फोन मत",
]


def is_dnd_phrase(text: str) -> bool:
    if not text:
        return False
    lowered = text.lower().strip()
    return any(re.search(pattern, lowered) for pattern in DND_PATTERNS)


def run_calling_agent(
    dtmf_key: str | None,
    follow_up_text: str = "",
    attempt_number: int = 1,
    already_dnd: bool = False,
) -> CallingResult:
    """Process a single IVR interaction and return a typed CallingResult."""
    if already_dnd:
        return CallingResult(
            raw_dtmf=dtmf_key,
            call_outcome="do_not_call",
            bot_reply="Call skipped because this customer is on the Do Not Call (DND) list.",
            attempt_number=attempt_number,
            should_collect_details=False,
            is_dnd=True,
        )

    # Check if customer immediately requested DND verbally instead of pressing a key
    if is_dnd_phrase(follow_up_text) and not dtmf_key:
        return CallingResult(
            raw_dtmf=dtmf_key,
            call_outcome="do_not_call",
            bot_reply=(
                "Understood. I have marked your number as Do Not Call and will not call you again. "
                "Thank you and sorry for the inconvenience."
            ),
            attempt_number=attempt_number,
            should_collect_details=False,
            is_dnd=True,
        )

    key = (dtmf_key or "").strip()

    if key == "":
        return CallingResult(
            raw_dtmf=None,
            call_outcome="no_answer",
            bot_reply=(
                "No answer received. We have logged this missed attempt and will retry later "
                "or flag it for a courtesy callback."
            ),
            attempt_number=attempt_number,
            should_collect_details=False,
        )

    if key == "1":
        return CallingResult(
            raw_dtmf="1",
            call_outcome="confirmed",
            bot_reply=(
                "Thank you for confirming tomorrow's visit! Please share the appliance problem, "
                "a nearby address landmark, and your preferred time slot in Hindi or English."
            ),
            attempt_number=attempt_number,
            should_collect_details=True,
        )

    if key == "2":
        return CallingResult(
            raw_dtmf="2",
            call_outcome="cancelled",
            bot_reply=(
                "Your visit for tomorrow has been cancelled. You will not be charged. "
                "We will offer the freed slot to the next customer on our waiting list."
            ),
            attempt_number=attempt_number,
            should_collect_details=False,
        )

    if key == "3":
        return CallingResult(
            raw_dtmf="3",
            call_outcome="reschedule",
            bot_reply=(
                "Sure, let's reschedule your visit. Please tell us the appliance problem, "
                "your address landmark, and the time slot you prefer in Hindi or English."
            ),
            attempt_number=attempt_number,
            should_collect_details=True,
        )

    # Wrong key (e.g., 7, 9, *, #)
    return CallingResult(
        raw_dtmf=key,
        call_outcome="wrong_key",
        bot_reply=(
            f"Sorry, '{key}' is not a valid option. Please press 1 to confirm tomorrow's visit, "
            "2 to cancel, or 3 to reschedule."
        ),
        attempt_number=attempt_number,
        should_collect_details=False,
    )

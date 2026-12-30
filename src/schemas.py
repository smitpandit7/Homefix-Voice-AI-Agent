"""Pydantic schemas and LangGraph state definition."""

from __future__ import annotations

from typing import Any, Literal, Optional, TypedDict

from pydantic import BaseModel, Field

SlotLabel = Literal["09:00-11:00", "11:00-13:00", "14:00-16:00", "16:00-18:00"]
CallOutcome = Literal[
    "confirmed",
    "cancelled",
    "cancelled_after_confirm",
    "reschedule",
    "wrong_key",
    "no_answer",
    "do_not_call",
    "urgent_safety",
    "needs_human",
]
FinalIntent = Literal[
    "confirm",
    "cancel",
    "reschedule",
    "clarify",
    "question",
    "escalate_urgent",
    "do_not_call",
]
DecisionAction = Literal[
    "schedule_confirmed",
    "schedule_rescheduled",
    "cancel_and_backfill",
    "cancel_no_waitlist",
    "retry_later",
    "dnd_stopped",
    "human_handoff",
]


class CustomerDetailExtraction(BaseModel):
    """Structured JSON extracted from free text / speech in Hindi, Hinglish, or English."""

    language: Literal["en", "hi", "hinglish"] = Field(
        default="en", description="Detected language of the customer reply."
    )
    appliance_type: Optional[str] = Field(
        default=None,
        description="Appliance type (e.g., AC, Washing Machine, Refrigerator, Microwave, Geyser, RO Purifier, Dishwasher).",
    )
    problem_description: Optional[str] = Field(
        default=None, description="Short clear summary of the reported appliance problem."
    )
    address_landmark: Optional[str] = Field(
        default=None, description="Nearby landmark mentioned by the customer."
    )
    preferred_slot: Optional[SlotLabel] = Field(
        default=None,
        description="Exact 2-hour slot only if clearly stated: 09:00-11:00, 11:00-13:00, 14:00-16:00, or 16:00-18:00.",
    )
    slot_confidence: Literal["high", "ambiguous", "low"] = Field(
        default="low",
        description="Use 'high' for exact slots, 'ambiguous' for vague phrases like 'after lunch, maybe', and 'low' when missing.",
    )
    final_intent: FinalIntent = Field(
        default="confirm",
        description="True customer intent after reading the full follow-up reply.",
    )
    safety_hazard: bool = Field(
        default=False,
        description="True if customer mentions burning smell, smoke, sparks, shock, fire, or gas leak.",
    )
    do_not_call: bool = Field(
        default=False,
        description="True if customer asks not to be called again or opts out.",
    )
    customer_question: Optional[str] = Field(
        default=None,
        description="Any FAQ or pricing question asked by the customer that should be checked via RAG.",
    )


class CallingResult(BaseModel):
    """Output of the Calling Agent."""

    raw_dtmf: Optional[str] = None
    call_outcome: CallOutcome
    bot_reply: str
    attempt_number: int = 1
    should_collect_details: bool = False
    is_dnd: bool = False


class RAGAnswer(BaseModel):
    """Output of the FAQ & Price List RAG tool."""

    found: bool
    score: float
    question: str
    answer: str
    source_section: Optional[str] = None
    escalate_to_human: bool = False


class DecisionResult(BaseModel):
    """Output of the Decision Agent with a mandatory one-line reason."""

    action: DecisionAction
    visit_status: str
    urgency: Literal["normal", "high", "critical"] = "normal"
    assigned_technician_id: Optional[int] = None
    assigned_technician_name: Optional[str] = None
    assigned_slot: Optional[str] = None
    waitlist_backfill_customer: Optional[str] = None
    sent_to_human: bool = False
    human_handoff_reason: Optional[str] = None
    reason: str = Field(description="Mandatory concise one-line explanation for the decision.")
    alternative_slots: list[str] = Field(default_factory=list)


class TranscriptEntry(TypedDict):
    speaker: str
    text: str


class AgentState(TypedDict, total=False):
    """Shared LangGraph state passed across Calling, Detail, RAG, Decision, and Human Handoff nodes."""

    case_id: str
    visit_id: int
    customer_id: int
    customer_name: str
    customer_phone: str
    preferred_lang: str
    visit_date: str
    original_slot: str
    appliance_type: str
    default_problem: Optional[str]
    default_landmark: Optional[str]
    already_dnd: bool

    # Simulated inputs
    dtmf_key: Optional[str]
    follow_up_text: str
    attempt_number: int
    retry_dtmf_key: Optional[str]
    force_failure: bool  # Used only for generating a LangSmith failed trace demo

    # Intermediate / output state
    transcript: list[TranscriptEntry]
    calling_result: dict[str, Any]
    extracted_details: dict[str, Any]
    rag_result: dict[str, Any]
    decision_result: dict[str, Any]
    final_message: str
    call_outcome: str
    sent_to_human: bool
    human_handoff_packet: Optional[dict[str, Any]]
    route_next: str
    errors: list[str]

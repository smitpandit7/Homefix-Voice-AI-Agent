"""Detail Agent: extracts structured JSON from Hindi, Hinglish, or English customer text.

Uses LangChain ChatPromptTemplate + structured output when an LLM provider is configured,
with a deterministic bilingual parser fallback for offline testing.
"""

from __future__ import annotations

import logging
import re
from typing import Optional

from src.agents.calling_agent import is_dnd_phrase
from src.llm import get_chat_model
from src.prompts import DETAIL_EXTRACTION_PROMPT
from src.schemas import CustomerDetailExtraction

logger = logging.getLogger(__name__)

SAFETY_PATTERNS = [
    r"\bburning\s+smell\b",
    r"\bsmell(s)?\s+burnt\b",
    r"\bsmoke\b",
    r"\bspark(s|ing)?\b",
    r"\bshort\s+circuit\b",
    r"\belectric\s+shock\b",
    r"\bfire\b",
    r"\bflame\b",
    r"\bgas\s+leak\b",
    r"\bjalne\s+ki\s+(boo|badbu|gandh)\b",
    r"\bdhua(n|a)?\b",
    r"\bchingari\b",
    r"जलने की",
    r"धुआं|धुआँ",
    r"स्पार्क|शॉक|आग",
]

CANCEL_PATTERNS = [
    r"\bwill not be home\b",
    r"\bwon'?t be home\b",
    r"\bnot at home\b",
    r"\bnot available\b",
    r"\bactually.*cancel\b",
    r"\bcancel (it|the visit|tomorrow)\b",
    r"\bghar pe nahi\b",
    r"\bghar par nahi\b",
    r"\bavailable nahi\b",
    r"घर पर नहीं|नहीं रहूंगा|नहीं रहूँगी|कैंसल",
]

AMBIGUOUS_SLOT_PATTERNS = [
    r"\bafter lunch\b",
    r"\bmaybe\b",
    r"\bsometime\b",
    r"\bany ?time\b",
    r"\bwhenever\b",
    r"\bshaam ko dekhte\b",
    r"\bdopahar ke baad\b",
    r"\bkabhi bhi\b",
    r"लंच के बाद|शायद|कभी भी",
]

QUESTION_PATTERNS = [
    r"\?",
    r"\bhow much\b",
    r"\bcost\b",
    r"\bprice\b",
    r"\bcharge(s)?\b",
    r"\bfee\b",
    r"\bwarranty\b",
    r"\bworking hours\b",
    r"\bpayment\b",
    r"\bkitna\b",
]

APPLIANCE_KEYWORDS = {
    "Washing Machine": ["washing machine", "washer", "spin drum", "वॉशिंग मशीन", "वाशिंग मशीन"],
    "Refrigerator": ["fridge", "refrigerator", "freezer", "फ्रिज"],
    "Microwave": ["microwave", "oven", "माइक्रोवेव"],
    "Geyser": ["geyser", "water heater", "गीजर", "गीज़र"],
    "RO Purifier": ["ro purifier", "purifier", "water filter", "ro", "आरओ"],
    "Dishwasher": ["dishwasher", "डिशवॉशर"],
    "AC": ["split ac", "window ac", "air conditioner", "ac", "एसी"],
}


def _detect_language(text: str) -> str:
    if re.search(r"[\u0900-\u097F]", text):
        return "hi"
    hinglish_markers = [
        "mera", "meri", "hai", "nahi", "paani", "garam", "subah", "dopahar",
        "shaam", "kar", "do", "baje", "awaaz", "saamne", "peeche", "paas",
        "jalne", "boo", "mujhe", "dobara", "mat", "karo", "kal", "ghar", "kitna",
    ]
    tokens = set(re.findall(r"[a-z]+", text.lower()))
    if len(tokens.intersection(hinglish_markers)) >= 2:
        return "hinglish"
    return "en"


def _detect_slot(text: str) -> tuple[Optional[str], str]:
    lowered = text.lower()
    exact_patterns = [
        ("09:00-11:00", r"\b(9\s*(am)?\s*(to|-|se)\s*11|09:00\s*-\s*11:00|9\s*से\s*11)\b"),
        ("11:00-13:00", r"\b(11\s*(am)?\s*(to|-|se)\s*(1|13)|11:00\s*-\s*13:00|11\s*से\s*1)\b"),
        ("14:00-16:00", r"\b(2\s*(pm)?\s*(to|-|se)\s*4|14:00\s*-\s*16:00|2\s*से\s*4)\b"),
        ("16:00-18:00", r"\b(4\s*(pm)?\s*(to|-|se)\s*6|16:00\s*-\s*18:00|4\s*से\s*6)\b"),
    ]
    for slot, pattern in exact_patterns:
        if re.search(pattern, lowered):
            return slot, "high"

    if any(re.search(p, lowered) for p in AMBIGUOUS_SLOT_PATTERNS):
        return None, "ambiguous"

    return None, "low"


def _detect_appliance(text: str, fallback: Optional[str]) -> Optional[str]:
    lowered = text.lower()
    for canonical, keywords in APPLIANCE_KEYWORDS.items():
        for kw in keywords:
            # Use word boundaries for ASCII terms so "ac" never matches "machine"
            if kw.isascii():
                if re.search(rf"\b{re.escape(kw)}\b", lowered):
                    return canonical
            elif kw in lowered:
                return canonical
    return fallback


def _detect_landmark(text: str, fallback: Optional[str]) -> Optional[str]:
    patterns = [
        r"(near\s+[^.,;]+)",
        r"(opposite\s+[^.,;]+)",
        r"(behind\s+[^.,;]+)",
        r"(next to\s+[^.,;]+)",
        r"(beside\s+[^.,;]+)",
        r"([A-Za-z0-9 ]+ke\s+(?:saamne|peeche|paas)[^.,;]*)",
        r"((?:पता|landmark)\s*[:\-]?\s*[^।.,;]+)",
    ]
    for pat in patterns:
        match = re.search(pat, text, flags=re.IGNORECASE)
        if match:
            return match.group(1).strip()
    return fallback


def _heuristic_extract(
    customer_text: str,
    appliance_type: str,
    original_slot: str,
    initial_outcome: str,
    default_problem: Optional[str] = None,
    default_landmark: Optional[str] = None,
) -> CustomerDetailExtraction:
    text = (customer_text or "").strip()
    lowered = text.lower()
    lang = _detect_language(text)
    detected_appliance = _detect_appliance(text, appliance_type)
    landmark = _detect_landmark(text, default_landmark)
    slot, slot_conf = _detect_slot(text)

    if is_dnd_phrase(text):
        return CustomerDetailExtraction(
            language=lang,
            appliance_type=detected_appliance,
            problem_description=default_problem,
            address_landmark=landmark,
            preferred_slot=None,
            slot_confidence="low",
            final_intent="do_not_call",
            safety_hazard=False,
            do_not_call=True,
        )

    if any(re.search(p, lowered) for p in SAFETY_PATTERNS):
        return CustomerDetailExtraction(
            language=lang,
            appliance_type=detected_appliance,
            problem_description=text,
            address_landmark=landmark,
            preferred_slot=None,
            slot_confidence="low",
            final_intent="escalate_urgent",
            safety_hazard=True,
            do_not_call=False,
        )

    if any(re.search(p, lowered) for p in CANCEL_PATTERNS):
        return CustomerDetailExtraction(
            language=lang,
            appliance_type=detected_appliance,
            problem_description=text or default_problem,
            address_landmark=landmark,
            preferred_slot=None,
            slot_confidence="low",
            final_intent="cancel",
            safety_hazard=False,
            do_not_call=False,
        )

    is_question = any(re.search(p, lowered) for p in QUESTION_PATTERNS)
    if is_question:
        return CustomerDetailExtraction(
            language=lang,
            appliance_type=detected_appliance,
            problem_description=default_problem,
            address_landmark=landmark,
            preferred_slot=slot,
            slot_confidence=slot_conf,
            final_intent="question",
            safety_hazard=False,
            do_not_call=False,
            customer_question=text,
        )

    if slot_conf == "ambiguous":
        return CustomerDetailExtraction(
            language=lang,
            appliance_type=detected_appliance,
            problem_description=default_problem or text,
            address_landmark=landmark,
            preferred_slot=None,
            slot_confidence="ambiguous",
            final_intent="clarify",
            safety_hazard=False,
            do_not_call=False,
        )

    final_intent = "reschedule" if (initial_outcome == "reschedule" or (slot and slot != original_slot)) else "confirm"
    chosen_slot = slot or (original_slot if initial_outcome == "confirmed" else None)
    final_conf = "high" if chosen_slot else "low"

    return CustomerDetailExtraction(
        language=lang,
        appliance_type=detected_appliance,
        problem_description=text if text else default_problem,
        address_landmark=landmark,
        preferred_slot=chosen_slot,
        slot_confidence=final_conf,
        final_intent=final_intent,
        safety_hazard=False,
        do_not_call=False,
    )


def run_detail_agent(
    customer_text: str,
    appliance_type: str,
    original_slot: str,
    initial_outcome: str,
    default_problem: Optional[str] = None,
    default_landmark: Optional[str] = None,
) -> CustomerDetailExtraction:
    """Extract structured JSON from customer text using LangChain structured output (with fallback)."""
    text = (customer_text or "").strip()

    # Fast deterministic safety / DND guard runs alongside LLM extraction to guarantee zero misses.
    safety_hit = any(re.search(p, text.lower()) for p in SAFETY_PATTERNS)
    dnd_hit = is_dnd_phrase(text)

    llm = get_chat_model()
    if llm is not None and text:
        try:
            structured_llm = llm.with_structured_output(CustomerDetailExtraction)
            chain = DETAIL_EXTRACTION_PROMPT | structured_llm
            result = chain.invoke(
                {
                    "appliance_type": appliance_type,
                    "original_slot": original_slot,
                    "initial_outcome": initial_outcome,
                    "customer_text": text,
                }
            )
            if isinstance(result, CustomerDetailExtraction):
                if safety_hit:
                    result.safety_hazard = True
                    result.final_intent = "escalate_urgent"
                if dnd_hit:
                    result.do_not_call = True
                    result.final_intent = "do_not_call"
                if not result.appliance_type:
                    result.appliance_type = appliance_type
                if not result.address_landmark:
                    result.address_landmark = default_landmark
                if not result.problem_description:
                    result.problem_description = default_problem
                return result
        except Exception as exc:
            logger.warning("Structured LLM extraction failed (%s); falling back to heuristic parser.", exc)

    return _heuristic_extract(
        customer_text=text,
        appliance_type=appliance_type,
        original_slot=original_slot,
        initial_outcome=initial_outcome,
        default_problem=default_problem,
        default_landmark=default_landmark,
    )

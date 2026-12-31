from __future__ import annotations

import os
import re
from collections.abc import Callable, Mapping
from urllib.error import URLError
from urllib.request import urlopen

from app.gemma_extractor import (
    AmountField,
    CustomerField,
    DueDateField,
    ExtractionResult,
    Item,
    _apply_safety_rules,
    _apply_transaction_type_rules,
    _check_amount_against_transcript,
    _spoken_amounts,
)

DEMO_BANNER_TEXT = "Demo mode: scripted extractor, no AI model"

SAMPLE_SENTENCES = [
    "Rahul ne 500 ka saman liya",
    "Sita paid 200",
    "Amit-er 2 kg rice, 340 baaki, Friday-te dibe",
    "Neha 150 na 1500 baaki",
    "Kiran 400 taka debe",
]

_TRUTHY = {"1", "true", "yes", "on"}

_ITEM_PATTERN = re.compile(
    r"(?P<qty>\d+(?:\.\d+)?)\s*"
    r"(?P<unit>kgs?|gms?|grams?|g|litres?|liters?|ltr|l|ml|pcs|pieces?|packets?|dozen|seer)\b"
    r"(?:\s+(?P<name>[A-Za-z]+))?",
    flags=re.IGNORECASE,
)

_DUE_PATTERN = re.compile(
    r"\b(next\s+(?:monday|tuesday|wednesday|thursday|friday|saturday|sunday|week)"
    r"|(?:monday|tuesday|wednesday|thursday|friday|saturday|sunday)(?:-te)?"
    r"|tomorrow|kal)\b",
    flags=re.IGNORECASE,
)

_CREDIT_WORDS = (
    "baaki",
    "baki",
    "udhar",
    "bakaya",
    "due",
    "owes",
    "credit",
    "saman liya",
    "liya",
    "bought",
    "took",
)

_PAID_WORDS = (
    "paid",
    "diyeche",
    "diye gelo",
    "diyechhe",
    "de diya",
    "payment koreche",
    "payment",
    "settled",
    "gave",
    "received",
)

_FUTURE_WORDS = (
    "debe",
    "dibe",
    "dega",
    "dengi",
)

_STOP_NAMES = {
    "hello",
    "hi",
    "hey",
    "test",
    "paid",
    "credit",
    "payment",
    "baaki",
    "baki",
    "udhar",
    "taka",
    "rs",
    "inr",
    "rupees",
}


def is_demo_env(env: Mapping[str, str] | None = None) -> bool:
    """Return True when OPENKHATA_DEMO enables scripted demo mode."""
    source = os.environ if env is None else env
    value = str(source.get("OPENKHATA_DEMO", "")).strip().lower()
    return value in _TRUTHY


def is_ollama_reachable(
    url: str | None = None,
    timeout: float = 0.5,
) -> bool:
    """Return True if a local Ollama server responds with HTTP 200."""
    target = url
    if target is None:
        host = os.environ.get("OLLAMA_HOST", "http://127.0.0.1:11434").rstrip("/")
        target = f"{host}/api/tags"

    try:
        with urlopen(target, timeout=timeout) as response:
            return int(getattr(response, "status", 200)) == 200
    except (OSError, URLError, TimeoutError, ValueError):
        return False


def resolve_demo_mode(
    ollama_checker: Callable[[], bool] = is_ollama_reachable,
    env: Mapping[str, str] | None = None,
) -> tuple[bool, str]:
    """
    Decide whether to run in demo mode and why.

    Returns one of:
    - (True, "env")
    - (True, "ollama_unreachable")
    - (False, "live")
    """
    if is_demo_env(env):
        return True, "env"

    if not ollama_checker():
        return True, "ollama_unreachable"

    return False, "live"


def demo_banner_message(reason: str) -> str:
    """Return the banner text shown in the app for a demo-mode reason."""
    if reason == "env":
        return (
            f"{DEMO_BANNER_TEXT} (OPENKHATA_DEMO=1 is enabled). "
            "Whisper and Gemma are disabled; safety rules still apply."
        )
    if reason == "ollama_unreachable":
        return (
            f"{DEMO_BANNER_TEXT} (Ollama is not reachable). "
            "Whisper and Gemma are disabled; safety rules still apply."
        )
    return ""


def _extract_customer(transcript: str) -> str | None:
    stripped = transcript.strip()
    if not stripped:
        return None

    match = re.match(r"^([A-Za-z][A-Za-z0-9'.-]*)", stripped)
    if not match:
        return None

    raw = match.group(1)
    # Strip common Bengali/English possessive suffixes.
    cleaned = re.sub(r"(?:-er|'s|-da|-di)$", "", raw, flags=re.IGNORECASE)
    cleaned = cleaned.strip(".,:;-")

    if not cleaned or cleaned.lower() in _STOP_NAMES:
        return None

    return cleaned


def _extract_items(transcript: str) -> list[Item]:
    items: list[Item] = []
    for match in _ITEM_PATTERN.finditer(transcript):
        qty = float(match.group("qty"))
        unit = match.group("unit").lower()
        name = (match.group("name") or "item").lower()
        if name in _CREDIT_WORDS or name in _PAID_WORDS or name in _FUTURE_WORDS:
            name = "item"
        items.append(
            Item(
                name=name,
                quantity=qty,
                unit=unit,
                confidence=0.95,
            )
        )
    return items


def _extract_due_date(transcript: str) -> str | None:
    match = _DUE_PATTERN.search(transcript)
    return match.group(1) if match else None


def demo_extract_transaction(transcript: str) -> ExtractionResult:
    """
    Deterministic scripted extractor used in demo mode.

    It never calls Whisper, Gemma, or Ollama, and it runs the same
    post-extraction safety checks as the real extractor.
    """
    if not transcript.strip():
        raise ValueError("Transcript cannot be empty.")

    text = transcript.lower()
    customer_name = _extract_customer(transcript)
    items = _extract_items(transcript)
    due_date = _extract_due_date(transcript)
    spoken = _spoken_amounts(transcript)

    if len(spoken) == 1:
        amount_field = AmountField(value=spoken[0], confidence=0.96)
    else:
        amount_field = AmountField(value=None, confidence=0.0)

    has_credit = any(word in text for word in _CREDIT_WORDS)
    has_paid = any(word in text for word in _PAID_WORDS)
    has_future = any(word in text for word in _FUTURE_WORDS)

    ambiguities: list[str] = []
    needs_confirmation = False

    if has_credit and not has_paid:
        tx_type = "credit"
    elif has_paid and not has_credit:
        tx_type = "payment"
    elif has_future and not has_credit and not has_paid:
        # Let _apply_transaction_type_rules convert future-only promises to unknown
        # and attach the standard safety warning.
        tx_type = "payment"
    else:
        tx_type = "unknown"
        needs_confirmation = True
        ambiguities.append("Could not tell if this is credit or payment.")

    if customer_name is None:
        customer_field = CustomerField(value=None, confidence=0.0)
    else:
        customer_field = CustomerField(value=customer_name, confidence=0.95)

    due_field = DueDateField(
        value=due_date,
        confidence=0.90 if due_date else 0.0,
    )

    overall_conf = (
        0.95
        if customer_field.value and amount_field.value is not None and tx_type != "unknown"
        else 0.50
    )

    result = ExtractionResult(
        customer=customer_field,
        items=items,
        amount_inr=amount_field,
        due_date_text=due_field,
        transaction_type=tx_type,
        overall_confidence=overall_conf,
        needs_confirmation=needs_confirmation,
        ambiguities=ambiguities,
    )

    result = _apply_safety_rules(result)
    result = _check_amount_against_transcript(result, transcript)
    result = _apply_transaction_type_rules(result, transcript)
    return result

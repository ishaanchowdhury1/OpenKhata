import sys

import pytest

from app.demo import (
    DEMO_BANNER_TEXT,
    SAMPLE_SENTENCES,
    demo_banner_message,
    demo_extract_transaction,
    is_demo_env,
    resolve_demo_mode,
)


def test_is_demo_env_accepts_truthy_values():
    for val in ("1", "true", "TRUE", "yes", "on"):
        assert is_demo_env({"OPENKHATA_DEMO": val}) is True

    for val in ("", "0", "false", "no"):
        assert is_demo_env({"OPENKHATA_DEMO": val}) is False


def test_resolve_demo_mode_prefers_env_flag():
    called = False

    def checker():
        nonlocal called
        called = True
        return True

    is_demo, reason = resolve_demo_mode(
        ollama_checker=checker,
        env={"OPENKHATA_DEMO": "1"},
    )
    assert (is_demo, reason) == (True, "env")
    assert called is False
    assert DEMO_BANNER_TEXT in demo_banner_message(reason)


def test_resolve_demo_mode_falls_back_when_ollama_unreachable():
    is_demo, reason = resolve_demo_mode(
        ollama_checker=lambda: False,
        env={},
    )
    assert (is_demo, reason) == (True, "ollama_unreachable")
    assert DEMO_BANNER_TEXT in demo_banner_message(reason)


def test_resolve_demo_mode_live_when_ollama_reachable():
    is_demo, reason = resolve_demo_mode(
        ollama_checker=lambda: True,
        env={},
    )
    assert (is_demo, reason) == (False, "live")
    assert demo_banner_message(reason) == ""


def test_demo_extract_credit_sentence():
    result = demo_extract_transaction("Rahul ne 500 ka saman liya")
    assert result.customer.value == "Rahul"
    assert result.amount_inr.value == 500
    assert result.transaction_type == "credit"
    assert result.needs_confirmation is False


def test_demo_extract_payment_sentence():
    result = demo_extract_transaction("Sita paid 200")
    assert result.customer.value == "Sita"
    assert result.amount_inr.value == 200
    assert result.transaction_type == "payment"
    assert result.needs_confirmation is False


def test_demo_extract_ignores_quantity_and_keeps_due_date():
    result = demo_extract_transaction("Amit-er 2 kg rice, 340 baaki, Friday-te dibe")
    assert result.customer.value == "Amit"
    assert result.amount_inr.value == 340
    assert result.transaction_type == "credit"
    assert result.due_date_text.value == "Friday-te"
    assert any(item.name == "rice" and item.quantity == 2.0 for item in result.items)


def test_demo_extract_enforces_two_amounts_safety_rule():
    result = demo_extract_transaction("Neha 150 na 1500 baaki")
    assert result.amount_inr.value is None
    assert result.amount_inr.confidence == 0.0
    assert result.needs_confirmation is True
    assert any("Several numbers" in msg for msg in result.ambiguities)


def test_demo_extract_enforces_future_promise_safety_rule():
    result = demo_extract_transaction("Kiran 400 taka debe")
    assert result.amount_inr.value == 400
    assert result.transaction_type == "unknown"
    assert result.needs_confirmation is True
    assert any("future promise" in msg for msg in result.ambiguities)


def test_demo_extract_rejects_empty_transcript():
    with pytest.raises(ValueError, match="empty"):
        demo_extract_transaction("   ")


def test_demo_extract_flags_unclear_sentence():
    result = demo_extract_transaction("hello world")
    assert result.customer.value is None
    assert result.amount_inr.value is None
    assert result.transaction_type == "unknown"
    assert result.needs_confirmation is True


def test_demo_samples_run_without_heavy_dependencies():
    for sample in SAMPLE_SENTENCES:
        result = demo_extract_transaction(sample)
        assert result is not None

    assert "ollama" not in sys.modules
    assert "torch" not in sys.modules
    assert "whisper" not in sys.modules

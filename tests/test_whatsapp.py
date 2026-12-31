from urllib.parse import parse_qs, urlparse

from app.whatsapp import build_reminder_link, build_reminder_message


def test_message_contains_name_and_formatted_amount():
    msg = build_reminder_message("Ramesh", 12500)
    assert "Ramesh" in msg
    assert "12,500" in msg


def test_link_with_phone_uses_digits_only():
    link = build_reminder_link("Ramesh", 100, phone="+91 98765-43210")
    assert link.startswith("https://wa.me/919876543210?text=")


def test_link_without_phone_has_no_number():
    link = build_reminder_link("Ramesh", 100)
    assert link.startswith("https://wa.me/?text=")


def test_message_is_url_encoded_and_round_trips():
    link = build_reminder_link("Ramesh", 100)
    text = parse_qs(urlparse(link).query)["text"][0]
    assert "Ramesh" in text


def test_link_encodes_special_characters_in_name():
    name = "Sita & Sons (Main) #1?a=b"
    link = build_reminder_link(name, 450, phone="+91 98765 43210")
    raw_query = urlparse(link).query
    assert raw_query.startswith("text=")
    encoded_value = raw_query[len("text="):]
    for raw_char in ("&", "#", "?", "=", " "):
        assert raw_char not in encoded_value

    decoded_text = parse_qs(raw_query)["text"][0]
    assert name in decoded_text


def test_link_encodes_unicode_name_and_round_trips():
    name = "রমেশ দে"
    link = build_reminder_link(name, 340)
    decoded_text = parse_qs(urlparse(link).query)["text"][0]
    assert name in decoded_text


def test_message_formats_very_large_amount():
    msg = build_reminder_message("Ramesh", 10_000_000)
    assert "10,000,000" in msg

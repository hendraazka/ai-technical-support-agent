import pytest

from app.security.masking import mask_sensitive_data


@pytest.mark.parametrize(
    "original, expected",
    [
        ("password=mysecret123", "password=[REDACTED]"),
        (
            "api_key=AIza123456789012345678901234567890123",
            "api_key=[REDACTED]",
        ),
        (
            "Authorization: Bearer abc.def.ghi",
            "Authorization: Bearer [REDACTED]",
        ),
        (
            "Contact admin@example.com",
            "Contact [REDACTED_EMAIL]",
        ),
        (
            "Phone: +6281234567890",
            "Phone: [REDACTED_PHONE]",
        ),
        (
            "Token: eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxMjMifQ.signature",
            "Token: [REDACTED_JWT]",
        ),
    ],
)
def test_sensitive_data_is_masked(original, expected):
    assert mask_sensitive_data(original) == expected


def test_multiple_secrets_are_masked():
    text = "password=secret123 email=admin@example.com"
    result = mask_sensitive_data(text)

    assert "secret123" not in result
    assert "admin@example.com" not in result
    assert "[REDACTED]" in result
    assert "[REDACTED_EMAIL]" in result


def test_normal_text_is_preserved():
    text = "Docker container mengalami connection timeout."
    assert mask_sensitive_data(text) == text


def test_non_string_input_is_returned_unchanged():
    assert mask_sensitive_data(None) is None
    assert mask_sensitive_data(12345) == 12345

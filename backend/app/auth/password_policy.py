"""Password rule (SRS FR1.9): at least 10 characters, and not one of the very common passwords.

One rule on every path that sets a password: sign-up, an administrator creating an account, and an administrator's
reset. The SRS asks for length and for refusing common passwords, not for character classes, so none are required.
Adapted from `5f175c8` on integration/inshal, whose rule (8 characters plus four character classes) differs.
"""
from typing import Optional

MIN_PASSWORD_LENGTH = 10
MAX_PASSWORD_LENGTH = 128

# Very common passwords of 10 or more characters (shorter ones fail on length), compared without regard to case.
# `ovulite2026` is the development password published in this repository, so it is refused wherever a person sets one.
COMMON_PASSWORDS = frozenset({
    "1234567890", "0987654321", "1111111111", "0000000000", "123456789a", "1234567890a", "12345678910",
    "123456789012", "1q2w3e4r5t", "1qaz2wsx3edc", "qwertyuiop", "qwerty1234", "qwerty12345", "qwerty123456",
    "asdfghjkl1", "abcdefghij", "abcd123456", "aaaaaaaaaa", "password12", "password123", "password1234",
    "password1!", "passw0rd123", "p@ssword123", "iloveyou12", "welcome123", "letmein123", "administrator",
    "admin12345", "changeme123", "football123", "monkey12345", "sunshine123", "princess123", "ovulite2026",
})


def password_problem(password: Optional[str]) -> Optional[str]:
    """The reason a password is refused, worded for the person setting it, or None when it is acceptable."""
    if not isinstance(password, str) or len(password) < MIN_PASSWORD_LENGTH:
        return f"Password must be at least {MIN_PASSWORD_LENGTH} characters"
    if len(password) > MAX_PASSWORD_LENGTH:
        return f"Password must be at most {MAX_PASSWORD_LENGTH} characters"
    if password.lower() in COMMON_PASSWORDS:
        return "This password is too common. Choose one that is harder to guess"
    return None

"""Whether outsiders may make accounts (owner, 25 November, DEC-150): no, unless the deployment opens it.

A visitor needs no account: the public results page shows what outsiders may see, and its form reaches the
administrators (`public_inquiries`). With OVULITE_PUBLIC_SIGNUP set to true the sign-up, its approval queue and the viewer's
page work as before (SRS FR1.12, FR1.18, FR7.31); the tests and the QA app set it.
"""
import os

SIGNUP_CLOSED = "Sign-up is closed. Write to us on the results page and we will contact you."
VIEWER_SIGN_IN_CLOSED = "Visitors do not sign in. Our results page is open to everyone, and its form reaches us."


def signup_open() -> bool:
    return os.getenv("OVULITE_PUBLIC_SIGNUP", "").strip().lower() in ("1", "true", "yes")

"""Validation shared by college-domain persistence and registration flows."""

import re


# ASCII DNS host names only.  The service stores the canonical lower-case DNS
# form, avoiding ambiguous URL, path and e-mail inputs.
_DOMAIN_RE = re.compile(
    r"^(?=.{1,253}$)(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}$"
)


def normalize_domain(value: str) -> str:
    domain = value.strip().lower().rstrip(".")
    if not _DOMAIN_RE.fullmatch(domain):
        raise ValueError("Enter a valid email domain, such as college.edu")
    return domain


def email_domain(email: str) -> str:
    # E-mail validation has already ensured one valid @ delimiter.
    return normalize_domain(email.rsplit("@", 1)[1])

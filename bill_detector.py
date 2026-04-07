"""
bill_detector.py
Parses Gmail message payloads and decides whether an email is a bill.
Also extracts: amount, currency, due date, and sender name.
"""

import base64
import re
import logging
from datetime import datetime, timedelta
from email import message_from_bytes
from dateutil import parser as dateutil_parser

from config import (
    BILL_KEYWORDS_SUBJECT,
    BILL_KEYWORDS_BODY,
    TRUSTED_BILL_SENDERS,
    DEFAULT_DAYS_UNTIL_DUE,
)

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Regex patterns
# ---------------------------------------------------------------------------

# Matches amounts like €49,90 / 1.234,56 EUR / USD 99.00 / $ 9.99
AMOUNT_PATTERN = re.compile(
    r"(?:EUR|USD|CHF|GBP|€|\$|£)?\s*"
    r"(\d{1,3}(?:[.,]\d{3})*(?:[.,]\d{1,2})?)"
    r"\s*(?:EUR|USD|CHF|GBP|€|\$|£)?",
    re.IGNORECASE,
)

# Matches due-date phrases in German and English
DUE_DATE_PATTERNS = [
    # German
    re.compile(
        r"(?:fällig(?:keit)?(?:\s*datum)?|zahlbar|zu zahlen)\s*(?:bis|am|:)?\s*"
        r"(\d{1,2}[./]\d{1,2}[./]\d{2,4}|\d{4}-\d{2}-\d{2})",
        re.IGNORECASE,
    ),
    # English
    re.compile(
        r"(?:due\s*(?:date|by|on)|pay\s*by|payment\s*due)\s*:?\s*"
        r"(\d{1,2}[./]\d{1,2}[./]\d{2,4}|\d{4}-\d{2}-\d{2}|"
        r"(?:January|February|March|April|May|June|July|August|September|"
        r"October|November|December)\s+\d{1,2},?\s*\d{4})",
        re.IGNORECASE,
    ),
]

# Currency symbol/code detection
CURRENCY_PATTERN = re.compile(r"\b(EUR|USD|CHF|GBP)\b|([€$£])", re.IGNORECASE)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _decode_body(payload: dict) -> str:
    """Recursively extract plain text from a Gmail message payload."""
    mime_type = payload.get("mimeType", "")
    body_data = payload.get("body", {}).get("data", "")

    if mime_type == "text/plain" and body_data:
        return base64.urlsafe_b64decode(body_data).decode("utf-8", errors="replace")

    if mime_type == "text/html" and body_data:
        html = base64.urlsafe_b64decode(body_data).decode("utf-8", errors="replace")
        # Strip HTML tags for keyword matching
        return re.sub(r"<[^>]+>", " ", html)

    # Multipart: recurse into parts
    for part in payload.get("parts", []):
        text = _decode_body(part)
        if text:
            return text

    return ""


def _header_value(headers: list[dict], name: str) -> str:
    for h in headers:
        if h.get("name", "").lower() == name.lower():
            return h.get("value", "")
    return ""


def _contains_keyword(text: str, keywords: list[str]) -> bool:
    lower = text.lower()
    return any(kw in lower for kw in keywords)


def _extract_amount(text: str) -> tuple[float | None, str | None]:
    """Return (amount_float, currency_str) or (None, None)."""
    currency = None
    m = CURRENCY_PATTERN.search(text)
    if m:
        currency = (m.group(1) or m.group(2)).upper().replace("€", "EUR").replace("$", "USD").replace("£", "GBP")

    for m in AMOUNT_PATTERN.finditer(text):
        raw = m.group(1).replace(".", "").replace(",", ".")
        try:
            amount = float(raw)
            if amount > 0:
                return amount, currency
        except ValueError:
            continue
    return None, currency


def _extract_due_date(text: str) -> datetime | None:
    """Try to parse a due date from the email body."""
    for pattern in DUE_DATE_PATTERNS:
        m = pattern.search(text)
        if m:
            try:
                return dateutil_parser.parse(m.group(1), dayfirst=True)
            except (ValueError, OverflowError):
                continue
    return None


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

class BillInfo:
    """Holds structured information extracted from a bill email."""

    def __init__(
        self,
        subject: str,
        sender: str,
        amount: float | None,
        currency: str | None,
        due_date: datetime,
        email_date: datetime,
        message_id: str,
    ):
        self.subject = subject
        self.sender = sender
        self.amount = amount
        self.currency = currency
        self.due_date = due_date
        self.email_date = email_date
        self.message_id = message_id

    @property
    def amount_str(self) -> str:
        if self.amount is None:
            return "Unknown amount"
        cur = self.currency or "EUR"
        return f"{self.amount:.2f} {cur}"

    @property
    def task_title(self) -> str:
        return f"Pay bill: {self.sender} – {self.amount_str}"

    @property
    def calendar_title(self) -> str:
        return f"Rechnung bezahlen: {self.sender} ({self.amount_str})"

    def __repr__(self) -> str:
        return (
            f"<BillInfo sender={self.sender!r} amount={self.amount_str} "
            f"due={self.due_date.date()}>"
        )


def detect_bill(message: dict) -> BillInfo | None:
    """
    Analyse a Gmail API message object.
    Returns a BillInfo if the email looks like a bill, else None.
    """
    payload = message.get("payload", {})
    headers = payload.get("headers", [])

    subject = _header_value(headers, "Subject")
    sender = _header_value(headers, "From")
    date_str = _header_value(headers, "Date")
    message_id = message.get("id", "")

    # Parse email receive date
    try:
        email_date = dateutil_parser.parse(date_str)
    except (ValueError, OverflowError):
        email_date = datetime.now()

    body = _decode_body(payload)
    full_text = f"{subject}\n{body}"

    # 1. Trusted senders always count as bills
    is_trusted = any(
        ts.strip().lower() in sender.lower()
        for ts in TRUSTED_BILL_SENDERS
        if ts.strip()
    )

    # 2. Keyword matching
    subject_hit = _contains_keyword(subject, BILL_KEYWORDS_SUBJECT)
    body_hit = _contains_keyword(body, BILL_KEYWORDS_BODY)

    if not is_trusted and not subject_hit and not body_hit:
        logger.debug("Not a bill: %s", subject)
        return None

    # 3. Extract financial details
    amount, currency = _extract_amount(full_text)
    due_date = _extract_due_date(full_text)

    if due_date is None:
        # Fall back: assume due DEFAULT_DAYS_UNTIL_DUE days from email date
        due_date = email_date + timedelta(days=DEFAULT_DAYS_UNTIL_DUE)
        logger.info("No due date found in '%s', defaulting to %s", subject, due_date.date())

    # Clean up sender display name
    sender_name = re.sub(r"\s*<[^>]+>", "", sender).strip().strip('"')

    logger.info("Bill detected: %s | due: %s | amount: %s %s", subject, due_date.date(), amount, currency)

    return BillInfo(
        subject=subject,
        sender=sender_name or sender,
        amount=amount,
        currency=currency,
        due_date=due_date,
        email_date=email_date,
        message_id=message_id,
    )

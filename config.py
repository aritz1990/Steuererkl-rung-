import os
import sys
from pathlib import Path
from dotenv import load_dotenv

load_dotenv()

# Google OAuth scopes required
SCOPES = [
    "https://www.googleapis.com/auth/gmail.readonly",
    "https://www.googleapis.com/auth/gmail.modify",   # to mark emails as processed
    "https://www.googleapis.com/auth/tasks",
    "https://www.googleapis.com/auth/calendar",
]

# ---------------------------------------------------------------------------
# Credentials: shared location outside any repository.
# Store once at ~/.config/google-legata/credentials.json and both projects
# (this repo + pitch-deck-processor) will use the same GCP client without
# ever cross-polluting repo contents.
# Override via GOOGLE_CREDENTIALS_FILE env var / .env if needed.
# ---------------------------------------------------------------------------
_DEFAULT_CREDENTIALS = Path.home() / ".config" / "google-legata" / "credentials.json"
CREDENTIALS_FILE = Path(os.getenv("GOOGLE_CREDENTIALS_FILE", str(_DEFAULT_CREDENTIALS)))

# Token file also lives in the shared dir – outside any repository.
# Separate filename from the train ticket token so scopes never clash:
#   bahnticket_token.pickle → gmail.readonly only
#   admin_token.json        → gmail + tasks + calendar
_DEFAULT_TOKEN = Path.home() / ".config" / "google-legata" / "admin_token.json"
TOKEN_FILE = Path(os.getenv("GOOGLE_TOKEN_FILE", str(_DEFAULT_TOKEN)))

# Calendar settings
CALENDAR_REMINDER_EMAIL = "Anna.ritz@legata.cc"
CALENDAR_ID = "primary"                 # Use "primary" or a specific calendar ID
REMINDER_DAYS_BEFORE_DUE = 3           # How many days before due date to set the reminder
DEFAULT_DAYS_UNTIL_DUE = 14            # Assumed due window if no due date found in email

# Google Tasks settings
TASKS_LIST_NAME = "Bill Payments"       # Name of the task list to use / create

# Gmail label applied to emails already processed (prevents duplicates)
PROCESSED_LABEL = "BillAutomated"

# Bill detection keywords (German + English)
BILL_KEYWORDS_SUBJECT = [
    # German
    "rechnung", "mahnung", "zahlungsaufforderung", "fällig", "fälligkeit",
    "zahlung", "gebühr", "beitrag", "abrechnung", "invoice", "kontoauszug",
    # English
    "invoice", "bill", "payment due", "amount due", "statement",
    "please pay", "overdue", "reminder", "payment reminder",
]

BILL_KEYWORDS_BODY = [
    # German
    "zu zahlen bis", "zahlbar bis", "bitte zahlen sie", "gesamtbetrag",
    "rechnungsbetrag", "fälligkeitsdatum", "überweisen sie bitte",
    # English
    "please pay by", "due date", "due by", "total amount due",
    "payment is due", "amount payable", "kindly pay",
]

# Senders to always treat as bills (e.g. your electricity provider)
TRUSTED_BILL_SENDERS: list[str] = os.getenv("TRUSTED_BILL_SENDERS", "").split(",")

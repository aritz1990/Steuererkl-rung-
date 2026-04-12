"""
google_services.py
Thin wrappers around the Gmail, Google Tasks, and Google Calendar APIs.
All authentication is handled here via OAuth2.
"""

import logging
import os
from datetime import datetime, timedelta, timezone

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError

from config import (
    SCOPES,
    CREDENTIALS_FILE,
    TOKEN_FILE,
    CALENDAR_REMINDER_EMAIL,
    CALENDAR_ID,
    REMINDER_DAYS_BEFORE_DUE,
    TASKS_LIST_NAME,
    PROCESSED_LABEL,
)
from bill_detector import BillInfo

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Authentication
# ---------------------------------------------------------------------------

def get_credentials() -> Credentials:
    """Return valid Google OAuth2 credentials, refreshing / prompting as needed."""
    if not CREDENTIALS_FILE.exists():
        raise FileNotFoundError(
            f"\ncredentials.json not found at: {CREDENTIALS_FILE}\n\n"
            "One-time setup:\n"
            "  mkdir -p ~/.config/google-legata\n"
            "  # Download OAuth client JSON from Google Cloud Console and save as:\n"
            f"  # {CREDENTIALS_FILE}\n\n"
            "Alternatively set GOOGLE_CREDENTIALS_FILE=/path/to/credentials.json in .env\n"
            "You can reuse the same credentials.json from your pitch-deck-processor project —\n"
            "this repo keeps its own separate token.json so scopes never clash."
        )

    creds = None
    if TOKEN_FILE.exists():
        creds = Credentials.from_authorized_user_file(str(TOKEN_FILE), SCOPES)

    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        else:
            flow = InstalledAppFlow.from_client_secrets_file(str(CREDENTIALS_FILE), SCOPES)
            creds = flow.run_local_server(port=0)
        TOKEN_FILE.parent.mkdir(parents=True, exist_ok=True)
        with open(TOKEN_FILE, "w") as token:
            token.write(creds.to_json())

    return creds


# ---------------------------------------------------------------------------
# Gmail
# ---------------------------------------------------------------------------

class GmailService:
    def __init__(self, creds: Credentials):
        self._svc = build("gmail", "v1", credentials=creds)

    def get_or_create_label(self, name: str) -> str:
        """Return label ID for *name*, creating it if it doesn't exist."""
        labels = self._svc.users().labels().list(userId="me").execute().get("labels", [])
        for lbl in labels:
            if lbl["name"] == name:
                return lbl["id"]
        created = self._svc.users().labels().create(
            userId="me",
            body={"name": name, "labelListVisibility": "labelShow", "messageListVisibility": "show"},
        ).execute()
        logger.info("Created Gmail label: %s", name)
        return created["id"]

    def fetch_unprocessed_messages(self, processed_label_id: str) -> list[dict]:
        """
        Return full Gmail message objects that:
          - are in the INBOX
          - do NOT carry the processed label yet
        """
        query = f"-label:{PROCESSED_LABEL} in:inbox"
        result = self._svc.users().messages().list(
            userId="me", q=query, maxResults=50
        ).execute()

        messages = []
        for item in result.get("messages", []):
            msg = self._svc.users().messages().get(
                userId="me", id=item["id"], format="full"
            ).execute()
            messages.append(msg)

        logger.info("Fetched %d unprocessed inbox messages", len(messages))
        return messages

    def mark_as_processed(self, message_id: str, processed_label_id: str) -> None:
        """Apply the processed label so we don't handle this email again."""
        self._svc.users().messages().modify(
            userId="me",
            id=message_id,
            body={"addLabelIds": [processed_label_id]},
        ).execute()
        logger.debug("Marked message %s as processed", message_id)


# ---------------------------------------------------------------------------
# Google Tasks
# ---------------------------------------------------------------------------

class TasksService:
    def __init__(self, creds: Credentials):
        self._svc = build("tasks", "v1", credentials=creds)
        self._list_id = self._get_or_create_list(TASKS_LIST_NAME)

    def _get_or_create_list(self, name: str) -> str:
        lists = self._svc.tasklists().list().execute().get("items", [])
        for lst in lists:
            if lst["title"] == name:
                logger.debug("Using existing task list '%s' (id=%s)", name, lst["id"])
                return lst["id"]
        created = self._svc.tasklists().insert(body={"title": name}).execute()
        logger.info("Created task list '%s'", name)
        return created["id"]

    def create_task(self, bill: BillInfo) -> dict:
        """Create a Google Task for the given bill and return the created task dict."""
        due_rfc3339 = bill.due_date.strftime("%Y-%m-%dT00:00:00.000Z")

        notes = (
            f"Sender: {bill.sender}\n"
            f"Amount: {bill.amount_str}\n"
            f"Due date: {bill.due_date.strftime('%d.%m.%Y')}\n"
            f"Email subject: {bill.subject}\n"
            f"Gmail message ID: {bill.message_id}"
        )

        task_body = {
            "title": bill.task_title,
            "notes": notes,
            "due": due_rfc3339,
            "status": "needsAction",
        }

        task = self._svc.tasks().insert(tasklist=self._list_id, body=task_body).execute()
        logger.info("Created task: %s (id=%s)", task["title"], task["id"])
        return task


# ---------------------------------------------------------------------------
# Google Calendar
# ---------------------------------------------------------------------------

class CalendarService:
    def __init__(self, creds: Credentials):
        self._svc = build("calendar", "v3", credentials=creds)

    def create_bill_event(self, bill: BillInfo) -> dict:
        """
        Create an all-day calendar event on the due date.
        - Invites CALENDAR_REMINDER_EMAIL as a required attendee.
        - Adds an email + popup reminder REMINDER_DAYS_BEFORE_DUE days before.
        """
        due = bill.due_date.date()
        reminder_date = due - timedelta(days=REMINDER_DAYS_BEFORE_DUE)
        minutes_before = REMINDER_DAYS_BEFORE_DUE * 24 * 60   # days → minutes

        description = (
            f"Rechnung von: {bill.sender}\n"
            f"Betrag: {bill.amount_str}\n"
            f"Fällig am: {due.strftime('%d.%m.%Y')}\n\n"
            f"E-Mail Betreff: {bill.subject}\n"
            f"Gmail-Nachrichten-ID: {bill.message_id}\n\n"
            f"Bitte die Zahlung rechtzeitig veranlassen."
        )

        event_body = {
            "summary": bill.calendar_title,
            "description": description,
            "start": {"date": due.isoformat()},
            "end": {"date": due.isoformat()},
            "attendees": [
                {"email": CALENDAR_REMINDER_EMAIL, "responseStatus": "needsAction"},
            ],
            "reminders": {
                "useDefault": False,
                "overrides": [
                    {"method": "email", "minutes": minutes_before},
                    {"method": "popup", "minutes": 60 * 9},  # same-day 9 a.m. popup
                ],
            },
            "guestsCanSeeOtherGuests": False,
        }

        event = self._svc.events().insert(
            calendarId=CALENDAR_ID,
            body=event_body,
            sendUpdates="all",   # sends email invite to CALENDAR_REMINDER_EMAIL
        ).execute()

        logger.info(
            "Created calendar event '%s' on %s (id=%s)",
            event["summary"], due, event["id"],
        )
        return event

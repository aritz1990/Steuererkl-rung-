#!/usr/bin/env python3
"""
main.py – Bill Payment Automation
==================================
Monitors your Gmail inbox for incoming bills, then automatically:
  1. Creates a Google Task in the "Bill Payments" list.
  2. Creates an all-day Google Calendar event on the due date
     and invites Anna.ritz@legata.cc as a reminder.

Usage:
    python main.py              # run once
    python main.py --watch 300  # poll every 300 seconds (5 min)
"""

import argparse
import logging
import sys
import time

from googleapiclient.errors import HttpError

from bill_detector import detect_bill
from google_services import (
    CalendarService,
    GmailService,
    TasksService,
    get_credentials,
)
from config import PROCESSED_LABEL

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s  %(levelname)-8s  %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Core processing logic
# ---------------------------------------------------------------------------

def process_inbox(gmail: GmailService, tasks: TasksService, calendar: CalendarService) -> int:
    """
    Scan unprocessed inbox messages, detect bills, and create tasks + events.
    Returns the number of bills processed.
    """
    processed_label_id = gmail.get_or_create_label(PROCESSED_LABEL)
    messages = gmail.fetch_unprocessed_messages(processed_label_id)

    bills_found = 0

    for message in messages:
        bill = detect_bill(message)

        if bill is None:
            # Not a bill – still mark it so we skip it next run
            gmail.mark_as_processed(message["id"], processed_label_id)
            continue

        logger.info("Processing bill: %s", bill)

        try:
            task = tasks.create_task(bill)
            logger.info("  Task created : %s", task.get("title"))
        except HttpError as exc:
            logger.error("  Failed to create task: %s", exc)

        try:
            event = calendar.create_bill_event(bill)
            logger.info("  Event created: %s on %s", event.get("summary"), bill.due_date.date())
        except HttpError as exc:
            logger.error("  Failed to create calendar event: %s", exc)

        gmail.mark_as_processed(message["id"], processed_label_id)
        bills_found += 1

    return bills_found


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

def main() -> None:
    parser = argparse.ArgumentParser(description="Bill payment automation via Gmail → Tasks + Calendar")
    parser.add_argument(
        "--watch",
        metavar="SECONDS",
        type=int,
        default=0,
        help="Poll interval in seconds (0 = run once and exit)",
    )
    args = parser.parse_args()

    logger.info("Authenticating with Google…")
    try:
        creds = get_credentials()
    except Exception as exc:
        logger.critical("Authentication failed: %s", exc)
        sys.exit(1)

    gmail = GmailService(creds)
    tasks = TasksService(creds)
    calendar = CalendarService(creds)

    logger.info("Starting bill automation (watch=%ds)…", args.watch)

    while True:
        try:
            count = process_inbox(gmail, tasks, calendar)
            if count:
                logger.info("Done – %d bill(s) processed this run.", count)
            else:
                logger.info("Done – no new bills found.")
        except HttpError as exc:
            logger.error("Google API error: %s", exc)
        except Exception as exc:
            logger.exception("Unexpected error: %s", exc)

        if args.watch <= 0:
            break

        logger.info("Sleeping %d seconds until next check…", args.watch)
        time.sleep(args.watch)


if __name__ == "__main__":
    main()

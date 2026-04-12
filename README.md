# Bill Payment Automation

Automatically detects bills arriving in your Gmail inbox and:
- Creates a **Google Task** in a dedicated "Bill Payments" list
- Creates a **Google Calendar event** on the due date and sends a reminder invitation to `Anna.ritz@legata.cc`

---

## How it works

```
Gmail inbox
    │
    ▼
bill_detector.py   ← scans subject + body for bill keywords (DE + EN)
    │                 extracts amount, currency, due date
    ▼
google_services.py
    ├── Google Tasks API   → creates task "Pay bill: <Sender> – <Amount>"
    └── Google Calendar API → creates all-day event on due date
                              invites Anna.ritz@legata.cc
```

Already-processed emails are tagged with the Gmail label **BillAutomated** so they are never handled twice.

---

## Credentials strategy — all repos stay clean

Everything Google-related lives in **one shared folder outside all repositories**:

```
~/.config/google-legata/
    credentials.json          ← OAuth client (downloaded once from Google Cloud Console)
    admin_token.json          ← auto-generated on first login (gmail + tasks + calendar)
    bahnticket_token.pickle   ← used by the train ticket extractor (gmail readonly)
```

No tokens, no credentials inside any project folder. Ever.

---

## Setup

### 1. Create the shared folder and add credentials

```bash
mkdir -p ~/.config/google-legata
# Download the OAuth 2.0 Client JSON from Google Cloud Console and save it as:
# ~/.config/google-legata/credentials.json
```

> Google Cloud Console → your project → APIs & Services → Credentials →
> your OAuth 2.0 Client ID → Download JSON → save as above.

### 2. Enable the required APIs

On the same GCP project, make sure these three are enabled
(APIs & Services → Library → search → Enable):

- **Gmail API**
- **Google Tasks API**
- **Google Calendar API**

### 3. Install dependencies

```bash
cd ~/Steuererkl-rung-
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

### 4. Configure environment

```bash
cp .env.example .env
# Optionally add trusted sender addresses in .env
```

### 5. Run

**Run once:**
```bash
python main.py
```

The first run opens a browser window for Google OAuth consent.
After approval, `~/.config/google-legata/admin_token.json` is created and all future runs are silent.

**Run continuously (poll every 5 minutes):**
```bash
python main.py --watch 300
```

---

## Configuration

All settings live in `config.py`:

| Setting | Default | Description |
|---|---|---|
| `CALENDAR_REMINDER_EMAIL` | `Anna.ritz@legata.cc` | Calendar invite recipient |
| `REMINDER_DAYS_BEFORE_DUE` | `3` | Days before due date for email reminder |
| `DEFAULT_DAYS_UNTIL_DUE` | `14` | Fallback if no due date found in email |
| `TASKS_LIST_NAME` | `Bill Payments` | Name of the Google Tasks list |
| `PROCESSED_LABEL` | `BillAutomated` | Gmail label to avoid reprocessing |

To always treat certain senders as bills regardless of keywords, add to `.env`:

```
TRUSTED_BILL_SENDERS=invoices@aws.amazon.com,noreply@telekom.de
```

---

## Automating with cron (Mac)

Run every 10 minutes:
```
*/10 * * * * cd ~/Steuererkl-rung- && .venv/bin/python main.py >> ~/logs/bill-automation.log 2>&1
```

## Automating on Windows (Task Scheduler)

Create a task that runs:
```
C:\path\to\.venv\Scripts\python.exe C:\path\to\main.py
```
on a trigger of your choice (e.g. every 10 minutes).

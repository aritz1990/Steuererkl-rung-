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

## Setup

### 1. Enable Google APIs

1. Go to [Google Cloud Console](https://console.cloud.google.com/).
2. Create a project (or select an existing one).
3. Enable the following APIs:
   - **Gmail API**
   - **Google Tasks API**
   - **Google Calendar API**
4. Go to **APIs & Services → Credentials → Create Credentials → OAuth 2.0 Client IDs**.
5. Choose **Desktop app**, download the JSON file, and save it as `credentials.json` in this folder.

### 2. Install dependencies

```bash
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

### 3. Configure environment

```bash
cp .env.example .env
# Edit .env if you want to add trusted sender addresses
```

### 4. Run

**Run once:**
```bash
python main.py
```

The first run opens a browser window for Google OAuth consent. After you approve, a `token.json` is saved locally and used for all future runs.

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

To add senders that are always treated as bills, set `TRUSTED_BILL_SENDERS` in `.env`:

```
TRUSTED_BILL_SENDERS=invoices@aws.amazon.com,noreply@telekom.de
```

---

## Automating with cron (Linux/Mac)

Run every 10 minutes:
```
*/10 * * * * cd /path/to/bill-automation && .venv/bin/python main.py >> logs/cron.log 2>&1
```

## Automating on Windows (Task Scheduler)

Create a task that runs:
```
C:\path\to\.venv\Scripts\python.exe C:\path\to\main.py
```
on a trigger of your choice (e.g. every 10 minutes).

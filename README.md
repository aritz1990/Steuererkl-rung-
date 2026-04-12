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

### 1. Shared credentials (keep repos clean)

This project shares the **same GCP project** as your `pitch-deck-processor`, but
stores credentials **outside both repositories** so neither is polluted.

```
~/.config/google-legata/
    credentials.json   ← one file, used by both projects
```

Run this once in Terminal:

```bash
mkdir -p ~/.config/google-legata
cp ~/pitch-deck-processor/credentials.json ~/.config/google-legata/credentials.json
```

> If you haven't downloaded `credentials.json` yet: Google Cloud Console →
> select your existing project → **APIs & Services → Credentials →
> your OAuth 2.0 Client ID → Download JSON** → save as above.

Each project keeps its **own separate token file** so OAuth scopes never clash:

| Project | Token file |
|---|---|
| pitch-deck-processor | `~/pitch-deck-processor/bahnticket_token.pickle` |
| This repo (admin) | `~/Steuererkl-rung-/token.json` *(git-ignored)* |

### 2. Enable the two additional APIs

The pitch-deck-processor already has **Gmail API** enabled.
You only need to add these two in [Google Cloud Console](https://console.cloud.google.com/)
on the **same project**:

- **Google Tasks API**
- **Google Calendar API**

Go to: **APIs & Services → Library → search each name → Enable**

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

The first run opens a browser window for Google OAuth consent (Gmail + Tasks + Calendar).
After approval, `token.json` is saved locally and all future runs are silent.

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
*/10 * * * * cd ~/Steuererkl-rung- && .venv/bin/python main.py >> logs/cron.log 2>&1
```

## Automating on Windows (Task Scheduler)

Create a task that runs:
```
C:\path\to\.venv\Scripts\python.exe C:\path\to\main.py
```
on a trigger of your choice (e.g. every 10 minutes).

#!/usr/bin/env python3
"""
Bahnticket-Extraktor – Steuererklärung 2025
============================================
Durchsucht Gmail (Anna.ritz00@gmail.com) und legata.cc (IMAP)
nach Bahnticket-PDFs mit Reisedaten in 2025 und speichert sie
direkt in einen Google Drive Ordner (via Google Drive for Desktop).

Credentials und Token werden außerhalb aller Repos gespeichert:
  ~/.config/google-legata/credentials.json  ← OAuth-Client (einmalig)
  ~/.config/google-legata/bahnticket_token.pickle ← Auto-generiert beim ersten Login
"""

import base64
import hashlib
import imaplib
import io
import os
import re
import pickle
import email
from email.header import decode_header
from pathlib import Path

import pdfplumber
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build

# ── Konfiguration ─────────────────────────────────────────────────────────────

GMAIL_SCOPES = ["https://www.googleapis.com/auth/gmail.readonly"]

# Both files live outside any repository – neither this folder nor
# pitch-deck-processor is polluted with credentials or tokens.
_SHARED_DIR      = Path.home() / ".config" / "google-legata"
CREDENTIALS_FILE = Path(os.getenv("CREDENTIALS_FILE", str(_SHARED_DIR / "credentials.json")))
TOKEN_FILE       = Path(os.getenv("TOKEN_FILE",        str(_SHARED_DIR / "bahnticket_token.pickle")))

# Speicherort: Google Drive for Desktop Pfad
# Setzen per: export BAHN_TICKETS_FOLDER="/Users/.../Google Drive/..."
TICKETS_FOLDER = Path(
    os.getenv(
        "BAHN_TICKETS_FOLDER",
        os.path.expanduser("~/Google Drive/My Drive/Bahntickets 2025"),
    )
)

# IMAP für legata.cc (aus Umgebungsvariablen oder .env)
IMAP_HOST = os.getenv("IMAP_HOST", "mail.legata.cc")
IMAP_PORT = int(os.getenv("IMAP_PORT", "993"))
IMAP_USER = os.getenv("IMAP_USER", "Anna.ritz@legata.cc")
IMAP_PASS = os.getenv("IMAP_PASS", "")

# ── Ticket-Erkennung ──────────────────────────────────────────────────────────

TRAIN_SENDERS = [
    "bahn.de", "deutschebahn.com", "db.de", "oebb.at", "sbb.ch",
    "eurostar.com", "thalys.com", "flixtrain.de", "interrail.eu",
    "raileurope.com", "westbahn.at", "nightjet", "pkp.pl", "trenitalia.com",
    "renfe.com", "sncf.com", "benerail.com",
]

TRAIN_KEYWORDS = [
    "buchungsbestätigung", "buchungsbestaetigung", "fahrkarte", "fahrschein",
    "bahnticket", "zugticket", "db ticket", "bahn ticket", "reisebestätigung",
    "booking confirmation", "train ticket", "your ticket", "ihr ticket",
    "deutsche bahn", "db bahn", "nightjet", "eurocity", "intercity",
    "ice ", "ic ", "ec ", "railjet", "sparpreis", "flexpreis",
]


# ── Hilfsfunktionen ───────────────────────────────────────────────────────────

def decode_header_str(value: str) -> str:
    parts = decode_header(value or "")
    result = []
    for chunk, enc in parts:
        if isinstance(chunk, bytes):
            result.append(chunk.decode(enc or "utf-8", errors="replace"))
        else:
            result.append(str(chunk))
    return " ".join(result)


def is_train_ticket_email(subject: str, sender: str) -> bool:
    s, f = subject.lower(), sender.lower()
    return (
        any(kw in s for kw in TRAIN_KEYWORDS)
        or any(domain in f for domain in TRAIN_SENDERS)
    )


def pdf_contains_2025(pdf_bytes: bytes) -> bool:
    """True wenn das PDF das Jahr 2025 enthält. Bei unlesbaren PDFs: True (sicherer Fallback)."""
    try:
        with pdfplumber.open(io.BytesIO(pdf_bytes)) as pdf:
            for page in pdf.pages:
                text = page.extract_text() or ""
                if re.search(r"\b2025\b", text):
                    return True
        return False
    except Exception as exc:
        print(f"    ⚠  PDF nicht lesbar ({exc}) – wird trotzdem gespeichert")
        return True


def file_hash(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()[:16]


def flatten_parts(parts: list) -> list:
    flat = []
    for p in parts:
        flat.append(p)
        if "parts" in p:
            flat.extend(flatten_parts(p["parts"]))
    return flat


def save_pdf(filename: str, pdf_bytes: bytes) -> bool:
    """Speichert PDF in TICKETS_FOLDER. Gibt False zurück wenn Datei schon existiert."""
    TICKETS_FOLDER.mkdir(parents=True, exist_ok=True)
    dest = TICKETS_FOLDER / filename

    # Dateiname bereinigen
    safe_name = re.sub(r'[<>:"/\\|?*]', "_", filename)
    dest = TICKETS_FOLDER / safe_name

    if dest.exists():
        print(f"    ⤼ Bereits vorhanden: {safe_name}")
        return False

    dest.write_bytes(pdf_bytes)
    print(f"    ✓ Gespeichert: {safe_name}")
    return True


# ── Gmail API ─────────────────────────────────────────────────────────────────

def get_gmail_service():
    """Gmail-Service via OAuth2. Credentials und Token aus ~/.config/google-legata/."""
    if not CREDENTIALS_FILE.exists():
        raise FileNotFoundError(
            f"\ncredentials.json nicht gefunden: {CREDENTIALS_FILE}\n\n"
            "Einmalige Einrichtung:\n"
            "  mkdir -p ~/.config/google-legata\n"
            "  # OAuth-Client-JSON von Google Cloud Console herunterladen und speichern als:\n"
            f"  # {CREDENTIALS_FILE}\n"
        )

    creds = None
    if TOKEN_FILE.exists():
        with open(TOKEN_FILE, "rb") as f:
            creds = pickle.load(f)

    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        else:
            flow = InstalledAppFlow.from_client_secrets_file(
                str(CREDENTIALS_FILE), GMAIL_SCOPES
            )
            creds = flow.run_local_server(port=0)
        TOKEN_FILE.parent.mkdir(parents=True, exist_ok=True)
        with open(TOKEN_FILE, "wb") as f:
            pickle.dump(creds, f)

    return build("gmail", "v1", credentials=creds)


def process_gmail(service, seen_hashes: set) -> int:
    """Extrahiert Bahnticket-PDFs aus Gmail und speichert sie lokal."""
    saved = 0

    # Emails seit 2024 (Vorausbuchungen einschließen)
    query    = "has:attachment filename:pdf after:2024/01/01"
    response = service.users().messages().list(userId="me", q=query, maxResults=500).execute()
    messages = response.get("messages", [])
    print(f"\n[Gmail] {len(messages)} E-Mails mit PDF-Anhängen seit 2024")

    for meta in messages:
        msg = service.users().messages().get(
            userId="me", id=meta["id"], format="full"
        ).execute()

        headers = {h["name"]: h["value"] for h in msg["payload"].get("headers", [])}
        subject = headers.get("Subject", "")
        sender  = headers.get("From", "")

        if not is_train_ticket_email(subject, sender):
            continue

        print(f"\n  → {subject[:70]}")

        for part in flatten_parts(msg["payload"].get("parts", [])):
            filename = part.get("filename", "")
            if not filename.lower().endswith(".pdf"):
                continue

            att_id = part["body"].get("attachmentId")
            if not att_id:
                continue

            att       = service.users().messages().attachments().get(
                userId="me", messageId=meta["id"], id=att_id
            ).execute()
            pdf_bytes = base64.urlsafe_b64decode(att["data"])
            h         = file_hash(pdf_bytes)

            if h in seen_hashes:
                print(f"    ⤼ Duplikat: {filename}")
                continue

            if pdf_contains_2025(pdf_bytes):
                if save_pdf(filename, pdf_bytes):
                    saved += 1
                seen_hashes.add(h)
            else:
                print(f"    ⤼ Kein 2025-Datum: {filename}")

    return saved


# ── IMAP (legata.cc) ──────────────────────────────────────────────────────────

def process_imap(seen_hashes: set) -> int:
    """Extrahiert Bahnticket-PDFs aus legata.cc via IMAP."""
    saved = 0

    if not IMAP_PASS:
        print(
            "\n[IMAP] IMAP_PASS nicht gesetzt – Anna.ritz@legata.cc wird übersprungen.\n"
            "       Bitte in ~/.zshrc eintragen:\n"
            "       export IMAP_PASS='dein-app-passwort'"
        )
        return 0

    try:
        print(f"\n[IMAP] Verbinde mit {IMAP_HOST} als {IMAP_USER} …")
        mail = imaplib.IMAP4_SSL(IMAP_HOST, IMAP_PORT)
        mail.login(IMAP_USER, IMAP_PASS)
        mail.select("INBOX")

        _, data = mail.search(None, 'SINCE "1-Jan-2024"')
        ids     = data[0].split()
        print(f"[IMAP] {len(ids)} E-Mails seit 2024 in INBOX")

        for num in ids:
            _, raw_data = mail.fetch(num, "(RFC822)")
            msg         = email.message_from_bytes(raw_data[0][1])

            subject = decode_header_str(msg.get("Subject", ""))
            sender  = msg.get("From", "")

            if not is_train_ticket_email(subject, sender):
                continue

            print(f"\n  → {subject[:70]}")

            for part in msg.walk():
                ct       = part.get_content_type()
                filename = part.get_filename()
                is_pdf   = ct == "application/pdf" or (
                    filename and filename.lower().endswith(".pdf")
                )
                if not is_pdf:
                    continue

                pdf_bytes = part.get_payload(decode=True)
                if not pdf_bytes:
                    continue

                h = file_hash(pdf_bytes)
                if h in seen_hashes:
                    print(f"    ⤼ Duplikat: {filename}")
                    continue

                safe_filename = filename or f"ticket_{h}.pdf"
                if pdf_contains_2025(pdf_bytes):
                    if save_pdf(safe_filename, pdf_bytes):
                        saved += 1
                    seen_hashes.add(h)
                else:
                    print(f"    ⤼ Kein 2025-Datum: {filename}")

        mail.logout()

    except imaplib.IMAP4.error as exc:
        print(f"\n[IMAP] Login-Fehler: {exc}")
        print("       IMAP_HOST, IMAP_USER und IMAP_PASS in ~/.zshrc prüfen.")
    except Exception as exc:
        print(f"\n[IMAP] Fehler: {exc}")

    return saved


# ── Hauptprogramm ─────────────────────────────────────────────────────────────

def main():
    print("=" * 65)
    print("   Bahnticket-Extraktor  –  Steuererklärung 2025")
    print("=" * 65)
    print(f"\n Speicherort: {TICKETS_FOLDER}")

    seen_hashes: set[str] = set()
    total = 0

    # Gmail
    print("\n[Gmail] Verbinde …")
    try:
        svc   = get_gmail_service()
        total += process_gmail(svc, seen_hashes)
    except FileNotFoundError as exc:
        print(f"\n[Gmail] Übersprungen: {exc}")

    # IMAP legata.cc
    total += process_imap(seen_hashes)

    print(f"\n{'=' * 65}")
    print(f"  Fertig! {total} neue Bahnticket(s) gespeichert.")
    print(f"  Ordner: {TICKETS_FOLDER}")
    print(f"{'=' * 65}\n")


if __name__ == "__main__":
    main()

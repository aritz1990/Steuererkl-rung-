#!/usr/bin/env python3
"""
Bahnticket-Extraktor – Steuererklärung 2025
============================================
Durchsucht zwei E-Mail-Konten nach Bahnticket-PDFs,
prüft ob ein Reisedatum in 2025 enthalten ist und
lädt gefundene Tickets in einen Google Drive Ordner hoch.

Konten:
  • Anna.ritz00@gmail.com  → Gmail API (OAuth2)
  • Anna.ritz@legata.cc    → IMAP (App-Passwort)

Setup: siehe README oder Kommentare unten.
"""

import base64
import hashlib
import imaplib
import io
import os
import re
import email
from email.header import decode_header
from pathlib import Path

import pdfplumber
from dotenv import load_dotenv
from google.auth.transport.requests import Request
from google.oauth2 import service_account
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build
from googleapiclient.http import MediaIoBaseUpload

load_dotenv()

# ── Pfade & Scopes ────────────────────────────────────────────────────────────
CREDENTIALS_DIR   = Path("credentials")
GMAIL_OAUTH_FILE  = CREDENTIALS_DIR / "gmail_oauth_credentials.json"   # OAuth2 Client-ID JSON (aus Google Cloud Console)
GMAIL_TOKEN_FILE  = CREDENTIALS_DIR / "gmail_token.json"               # Wird automatisch erzeugt
DRIVE_SA_FILE     = CREDENTIALS_DIR / "drive_service_account.json"     # Service-Account JSON

GMAIL_SCOPES = ["https://www.googleapis.com/auth/gmail.readonly"]
DRIVE_SCOPES = ["https://www.googleapis.com/auth/drive.file"]

DRIVE_FOLDER_NAME = "Bahntickets 2025"

# ── IMAP-Konfiguration (legata.cc) ────────────────────────────────────────────
# Werte aus .env laden oder Defaults verwenden
IMAP_HOST = os.getenv("IMAP_HOST", "mail.legata.cc")
IMAP_PORT = int(os.getenv("IMAP_PORT", "993"))
IMAP_USER = os.getenv("IMAP_USER", "Anna.ritz@legata.cc")
IMAP_PASS = os.getenv("IMAP_PASS", "")          # App-Passwort in .env eintragen!

# ── Ticket-Erkennung ──────────────────────────────────────────────────────────
# Bekannte Absender von Bahntickets
TRAIN_SENDERS = [
    "bahn.de", "deutschebahn.com", "db.de", "oebb.at", "sbb.ch",
    "eurostar.com", "thalys.com", "flixtrain.de", "interrail.eu",
    "raileurope.com", "westbahn.at", "nightjet", "pkp.pl", "trenitalia.com",
    "renfe.com", "sncf.com", "tgv-lyria.com", "benerail.com",
]

# Schlüsselwörter in E-Mail-Betreff
TRAIN_KEYWORDS = [
    "buchungsbestätigung", "buchungsbestaetigung", "fahrkarte", "fahrschein",
    "bahnticket", "zugticket", "db ticket", "bahn ticket", "reisebestätigung",
    "booking confirmation", "train ticket", "your ticket", "ihr ticket",
    "deutsche bahn", "db bahn", "nightjet", "eurocity", "intercity",
    "ice ", "ic ", "ec ", "railjet", "sparpreis", "flexpreis",
    "streckenticket", "nahverkehr", "fernverkehr",
]


# ── Hilfsfunktionen ───────────────────────────────────────────────────────────

def decode_header_str(value: str) -> str:
    """Dekodiert einen codierten E-Mail-Header (z. B. =?utf-8?...)."""
    parts = decode_header(value or "")
    result = []
    for chunk, enc in parts:
        if isinstance(chunk, bytes):
            result.append(chunk.decode(enc or "utf-8", errors="replace"))
        else:
            result.append(chunk)
    return " ".join(result)


def is_train_ticket_email(subject: str, sender: str) -> bool:
    """Gibt True zurück wenn Betreff oder Absender auf ein Bahnticket hindeuten."""
    s = subject.lower()
    f = sender.lower()
    return (
        any(kw in s for kw in TRAIN_KEYWORDS)
        or any(domain in f for domain in TRAIN_SENDERS)
    )


def pdf_contains_2025(pdf_bytes: bytes) -> bool:
    """
    Gibt True zurück wenn im PDF-Text das Jahr 2025 vorkommt
    (z. B. Reisedatum 15.03.2025 oder 2025-03-15).
    Bei nicht lesbaren PDFs wird True zurückgegeben (sicherer Fallback).
    """
    try:
        with pdfplumber.open(io.BytesIO(pdf_bytes)) as pdf:
            for page in pdf.pages:
                text = page.extract_text() or ""
                if re.search(r"\b2025\b", text):
                    return True
        return False
    except Exception as exc:
        print(f"    ⚠  PDF nicht lesbar ({exc}) – wird trotzdem eingeschlossen")
        return True   # Im Zweifel mitnehmen


def file_hash(data: bytes) -> str:
    """SHA-256-Hash zur Duplikaterkennung."""
    return hashlib.sha256(data).hexdigest()


def flatten_mime_parts(parts: list) -> list:
    """Gibt alle MIME-Parts eines Gmail-Messages rekursiv zurück."""
    flat = []
    for part in parts:
        flat.append(part)
        if "parts" in part:
            flat.extend(flatten_mime_parts(part["parts"]))
    return flat


# ── Google Drive ──────────────────────────────────────────────────────────────

def get_drive_service():
    """Erstellt einen Drive-Service via Service Account."""
    if not DRIVE_SA_FILE.exists():
        raise FileNotFoundError(
            f"Service-Account-Datei nicht gefunden: {DRIVE_SA_FILE}\n"
            "Bitte aus der Google Cloud Console herunterladen und dort ablegen."
        )
    creds = service_account.Credentials.from_service_account_file(
        str(DRIVE_SA_FILE), scopes=DRIVE_SCOPES
    )
    return build("drive", "v3", credentials=creds)


def get_or_create_drive_folder(service, name: str) -> str:
    """Gibt die Folder-ID zurück; legt den Ordner an, falls er nicht existiert."""
    query = (
        f"name='{name}' and "
        "mimeType='application/vnd.google-apps.folder' and "
        "trashed=false"
    )
    resp = service.files().list(q=query, fields="files(id, name)").execute()
    existing = resp.get("files", [])
    if existing:
        print(f"  Drive-Ordner '{name}' existiert bereits (ID: {existing[0]['id']})")
        return existing[0]["id"]

    metadata = {"name": name, "mimeType": "application/vnd.google-apps.folder"}
    folder = service.files().create(body=metadata, fields="id").execute()
    print(f"  Drive-Ordner '{name}' erstellt (ID: {folder['id']})")
    return folder["id"]


def upload_to_drive(service, folder_id: str, filename: str, pdf_bytes: bytes) -> str:
    """Lädt eine PDF-Datei in den angegebenen Drive-Ordner hoch."""
    metadata = {"name": filename, "parents": [folder_id]}
    media    = MediaIoBaseUpload(io.BytesIO(pdf_bytes), mimetype="application/pdf")
    file     = service.files().create(
        body=metadata, media_body=media, fields="id, name"
    ).execute()
    print(f"    ✓ Hochgeladen: {file['name']}  (Drive-ID: {file['id']})")
    return file["id"]


# ── Gmail API ─────────────────────────────────────────────────────────────────

def get_gmail_service():
    """Erstellt einen Gmail-Service via OAuth2 (Browser-Login beim ersten Mal)."""
    if not GMAIL_OAUTH_FILE.exists():
        raise FileNotFoundError(
            f"OAuth2-Client-Credentials nicht gefunden: {GMAIL_OAUTH_FILE}\n"
            "Bitte aus der Google Cloud Console herunterladen (OAuth 2.0 Client-ID,\n"
            "Typ: Desktop-App) und dort ablegen."
        )
    creds = None
    if GMAIL_TOKEN_FILE.exists():
        creds = Credentials.from_authorized_user_file(str(GMAIL_TOKEN_FILE), GMAIL_SCOPES)

    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        else:
            flow = InstalledAppFlow.from_client_secrets_file(
                str(GMAIL_OAUTH_FILE), GMAIL_SCOPES
            )
            creds = flow.run_local_server(port=0)
        CREDENTIALS_DIR.mkdir(parents=True, exist_ok=True)
        GMAIL_TOKEN_FILE.write_text(creds.to_json())

    return build("gmail", "v1", credentials=creds)


def extract_pdfs_gmail(service, uploaded_hashes: set) -> list[tuple[str, bytes]]:
    """Durchsucht Gmail nach Bahnticket-PDFs (ab 2024, damit auch Vorausbuchungen erfasst werden)."""
    results: list[tuple[str, bytes]] = []

    query    = "has:attachment filename:pdf after:2024/01/01"
    response = service.users().messages().list(userId="me", q=query, maxResults=500).execute()
    messages = response.get("messages", [])
    print(f"\n[Gmail] {len(messages)} E-Mails mit PDF-Anhängen seit 2024 gefunden")

    for meta in messages:
        msg = service.users().messages().get(
            userId="me", id=meta["id"], format="full"
        ).execute()

        headers = {h["name"]: h["value"] for h in msg["payload"].get("headers", [])}
        subject = headers.get("Subject", "")
        sender  = headers.get("From", "")

        if not is_train_ticket_email(subject, sender):
            continue

        print(f"  → {subject[:70]}")
        print(f"     Von: {sender[:60]}")

        for part in flatten_mime_parts(msg["payload"].get("parts", [])):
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

            if h in uploaded_hashes:
                print(f"    ⤼ Duplikat übersprungen: {filename}")
                continue

            if pdf_contains_2025(pdf_bytes):
                results.append((filename, pdf_bytes))
                uploaded_hashes.add(h)
                print(f"    ✓ 2025-Datum gefunden: {filename}")
            else:
                print(f"    ⤼ Kein 2025-Datum: {filename}")

    return results


# ── IMAP (legata.cc) ──────────────────────────────────────────────────────────

def extract_pdfs_imap(uploaded_hashes: set) -> list[tuple[str, bytes]]:
    """Durchsucht das IMAP-Konto (legata.cc) nach Bahnticket-PDFs."""
    results: list[tuple[str, bytes]] = []

    if not IMAP_PASS:
        print(
            "\n[IMAP] IMAP_PASS ist nicht gesetzt.\n"
            "       Bitte in der .env-Datei eintragen → Anna.ritz@legata.cc wird übersprungen."
        )
        return results

    try:
        print(f"\n[IMAP] Verbinde mit {IMAP_HOST}:{IMAP_PORT} als {IMAP_USER} …")
        mail = imaplib.IMAP4_SSL(IMAP_HOST, IMAP_PORT)
        mail.login(IMAP_USER, IMAP_PASS)
        mail.select("INBOX")

        # E-Mails seit Anfang 2024 (Vorausbuchungen einschließen)
        _, data = mail.search(None, 'SINCE "1-Jan-2024"')
        msg_ids = data[0].split()
        print(f"[IMAP] {len(msg_ids)} E-Mails seit 2024 in INBOX")

        for num in msg_ids:
            _, raw_data = mail.fetch(num, "(RFC822)")
            raw_email   = raw_data[0][1]
            msg         = email.message_from_bytes(raw_email)

            subject = decode_header_str(msg.get("Subject", ""))
            sender  = msg.get("From", "")

            if not is_train_ticket_email(subject, sender):
                continue

            print(f"  → {subject[:70]}")
            print(f"     Von: {sender[:60]}")

            for part in msg.walk():
                content_type = part.get_content_type()
                filename     = part.get_filename()

                is_pdf = (
                    content_type == "application/pdf"
                    or (filename and filename.lower().endswith(".pdf"))
                )
                if not is_pdf:
                    continue

                pdf_bytes = part.get_payload(decode=True)
                if not pdf_bytes:
                    continue

                h = file_hash(pdf_bytes)
                if h in uploaded_hashes:
                    print(f"    ⤼ Duplikat übersprungen: {filename}")
                    continue

                safe_filename = filename or f"ticket_{h[:8]}.pdf"
                if pdf_contains_2025(pdf_bytes):
                    results.append((safe_filename, pdf_bytes))
                    uploaded_hashes.add(h)
                    print(f"    ✓ 2025-Datum gefunden: {safe_filename}")
                else:
                    print(f"    ⤼ Kein 2025-Datum: {safe_filename}")

        mail.logout()

    except imaplib.IMAP4.error as exc:
        print(f"\n[IMAP] Authentifizierungsfehler: {exc}")
        print("       Bitte IMAP_HOST, IMAP_USER und IMAP_PASS in .env prüfen.")
    except Exception as exc:
        print(f"\n[IMAP] Unerwarteter Fehler: {exc}")

    return results


# ── Hauptprogramm ─────────────────────────────────────────────────────────────

def main():
    print("=" * 65)
    print("   Bahnticket-Extraktor  –  Steuererklärung 2025")
    print("=" * 65)

    CREDENTIALS_DIR.mkdir(parents=True, exist_ok=True)

    # Google Drive vorbereiten
    print("\n[Drive] Verbinde mit Google Drive …")
    drive_svc = get_drive_service()
    folder_id = get_or_create_drive_folder(drive_svc, DRIVE_FOLDER_NAME)

    uploaded_hashes: set[str]              = set()
    all_pdfs:        list[tuple[str, bytes]] = []

    # --- Gmail ---
    print("\n[Gmail] Verbinde mit Gmail API …")
    try:
        gmail_svc  = get_gmail_service()
        gmail_pdfs = extract_pdfs_gmail(gmail_svc, uploaded_hashes)
        all_pdfs.extend(gmail_pdfs)
    except FileNotFoundError as exc:
        print(f"\n[Gmail] Übersprungen: {exc}")

    # --- IMAP legata.cc ---
    imap_pdfs = extract_pdfs_imap(uploaded_hashes)
    all_pdfs.extend(imap_pdfs)

    # --- Upload ---
    print(f"\n[Upload] {len(all_pdfs)} Ticket(s) werden nach Drive hochgeladen …")
    for filename, pdf_bytes in all_pdfs:
        upload_to_drive(drive_svc, folder_id, filename, pdf_bytes)

    print(f"\n{'=' * 65}")
    print(f"  Fertig! {len(all_pdfs)} Bahnticket(s) in '{DRIVE_FOLDER_NAME}' gespeichert.")
    print(f"{'=' * 65}\n")


if __name__ == "__main__":
    main()

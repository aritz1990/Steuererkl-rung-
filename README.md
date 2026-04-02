# Steuererklärung – Bahnticket-Extraktor

Extrahiert automatisch Bahnticket-PDFs aus zwei E-Mail-Konten und lädt sie in Google Drive hoch – gefiltert auf Reisedaten in **2025**.

## Einmalig: Setup (ca. 15 Minuten)

### 1. Python-Abhängigkeiten installieren
```bash
pip install -r requirements.txt
```

### 2. Google Cloud Projekt einrichten
1. Öffne [console.cloud.google.com](https://console.cloud.google.com)
2. Neues Projekt erstellen (z. B. „Steuererklärung")
3. Folgende APIs aktivieren: **Gmail API** und **Google Drive API**

### 3. OAuth2-Credentials für Gmail (Anna.ritz00@gmail.com)
1. Cloud Console → „APIs & Dienste" → „Anmeldedaten"
2. „Anmeldedaten erstellen" → „OAuth-Client-ID" → Typ: **Desktop-App**
3. JSON herunterladen → als `credentials/gmail_oauth_credentials.json` speichern

### 4. Service Account für Google Drive
1. Cloud Console → „Anmeldedaten" → „Dienstkonto erstellen"
2. Schlüssel erstellen (JSON) → als `credentials/drive_service_account.json` speichern
3. **Wichtig:** Den Drive-Ordner „Bahntickets 2025" mit der Service-Account-E-Mail teilen  
   (wird automatisch erstellt – danach im Drive freigeben: Rechtsklick → Freigabe → Service-Account-E-Mail hinzufügen)

### 5. IMAP-Passwort für legata.cc
```bash
cp .env.example .env
# .env öffnen und IMAP_PASS eintragen (App-Passwort des E-Mail-Anbieters)
```
> Falls `mail.legata.cc` nicht der richtige IMAP-Server ist, `IMAP_HOST` in der `.env` anpassen.

## Ausführen
```bash
python extract_tickets.py
```
Beim ersten Start öffnet sich ein Browser-Fenster für den Gmail-Login.  
Anschließend werden alle Bahnticket-PDFs mit einem 2025-Datum in den Drive-Ordner **„Bahntickets 2025"** hochgeladen.
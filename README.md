# Steuererklärung – Bahnticket-Extraktor

Speichert Bahnticket-PDFs aus zwei E-Mail-Konten direkt in einen Google Drive Ordner –
gefiltert auf Reisedaten in **2025**.

## Credentials-Strategie (Repos bleiben sauber)

Alle Google-Dateien landen **außerhalb** aller Repos:

```
~/.config/google-legata/
    credentials.json              ← OAuth-Client (einmalig von Google Cloud Console)
    bahnticket_token.pickle       ← Auto-generiert beim ersten Login
```

Weder dieses Repo noch der pitch-deck-processor enthält jemals Tokens oder Credentials.

## Setup (einmalig)

### 1. Shared-Ordner anlegen und Credentials ablegen

```bash
mkdir -p ~/.config/google-legata
# OAuth-Client-JSON von Google Cloud Console herunterladen und speichern als:
# ~/.config/google-legata/credentials.json
```

> Google Cloud Console → dein Projekt → APIs & Services → Credentials →
> OAuth 2.0 Client ID → JSON herunterladen

### 2. Abhängigkeiten installieren

```bash
cd ~/Steuererkl-rung-
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

### 3. Drive-Ordner Pfad setzen

```bash
echo 'export BAHN_TICKETS_FOLDER="/Users/DEIN_NAME/Library/CloudStorage/GoogleDrive-DEINE_EMAIL/My Drive/Bahntickets 2025"' >> ~/.zshrc
source ~/.zshrc
```

> Tipp: In Finder zu Google Drive navigieren, Ordner erstellen, Rechtsklick → "Pfad kopieren"

### 4. IMAP-Passwort für Anna.ritz@legata.cc

```bash
echo 'export IMAP_PASS="dein-app-passwort"' >> ~/.zshrc
source ~/.zshrc
```

## Ausführen

```bash
cd ~/Steuererkl-rung-
source .venv/bin/activate
python extract_tickets.py
```

Beim ersten Start öffnet sich ein Browser-Fenster für den Gmail-Login.
Das Token wird unter `~/.config/google-legata/bahnticket_token.pickle` gespeichert –
nicht im Repo-Ordner.

## Als geplante Aufgabe einrichten (Mac)

```
# crontab -e
0 8 * * * cd ~/Steuererkl-rung- && .venv/bin/python extract_tickets.py >> ~/logs/bahnticket.log 2>&1
```

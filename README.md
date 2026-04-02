# Steuererklärung – Bahnticket-Extraktor

Speichert Bahnticket-PDFs aus zwei E-Mail-Konten direkt in einen Google Drive Ordner –
gefiltert auf Reisedaten in **2025**. Läuft auf demselben Mac wie der Pitch Deck Processor.

## Setup (einmalig, ~5 Minuten)

### 1. In den Pitch Deck Processor Ordner wechseln und Abhängigkeiten installieren
```bash
cd ~/pitch-deck-processor   # oder wo auch immer der Ordner liegt
./venv/bin/pip install pdfplumber
```

### 2. Dieses Skript dort ablegen
```bash
cp /pfad/zu/extract_tickets.py ~/pitch-deck-processor/
```

### 3. Drive-Ordner Pfad setzen
```bash
echo 'export BAHN_TICKETS_FOLDER="/Users/DEIN_NAME/Library/CloudStorage/GoogleDrive-DEINE_EMAIL/My Drive/Bahntickets 2025"' >> ~/.zshrc
source ~/.zshrc
```
> Tipp: In Finder zu Google Drive navigieren, Ordner erstellen, dann Rechtsklick → "Pfad kopieren"

### 4. IMAP-Passwort für Anna.ritz@legata.cc
```bash
echo 'export IMAP_PASS="dein-app-passwort"' >> ~/.zshrc
source ~/.zshrc
```
> Falls der IMAP-Server nicht `mail.legata.cc` ist: `export IMAP_HOST="richtiger.server.de"` ebenfalls eintragen.

## Ausführen

```bash
cd ~/pitch-deck-processor
./venv/bin/python3 extract_tickets.py
```

Beim ersten Start öffnet sich ein Browser-Fenster für den Gmail-Login (Anna.ritz00@gmail.com).
Danach läuft das Skript durch und speichert alle gefundenen Tickets in den Drive-Ordner.

## Als geplante Aufgabe einrichten

In Claude Code (im pitch-deck-processor Ordner):

> "Erstelle einen scheduled task der `./venv/bin/python3 extract_tickets.py` einmal täglich ausführt"

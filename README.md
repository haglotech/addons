# Haglo Apps für Home Assistant – Haglo Assist (KI-Assistent, Fernzugriff, Backup)

![Version](https://img.shields.io/badge/dynamic/yaml?url=https%3A%2F%2Fraw.githubusercontent.com%2Fhaglotech%2Faddons%2Fmain%2Fhaglo-assist%2Fconfig.yaml&query=%24.version&label=version&color=2e7d32)
![Maintained](https://img.shields.io/maintenance/yes/2026)
![Letzte Änderung](https://img.shields.io/github/last-commit/haglotech/addons?label=letzte%20%C3%84nderung)
![Supports aarch64](https://img.shields.io/badge/aarch64-yes-green)
![Supports amd64](https://img.shields.io/badge/amd64-yes-green)

## Haglo Assist – KI-Assistent für Home Assistant auf Deutsch

**Ohne eigenen OpenAI- oder Claude-Schlüssel, ohne YAML, ohne HACS.** Sag in einem Satz, was du brauchst –
Haglo Assist baut Dashboards und Automationen, richtet Energie und Speicher ein, prüft dein System und
behebt Fehler. Kostenlos starten, auf jedem Home Assistant OS: Raspberry Pi, Home Assistant Green,
Mini-PC oder gebrauchter Thin Client (z. B. Dell Wyse 5070, Fujitsu Futro).

*English: Haglo Assist is an AI assistant app (add-on) for Home Assistant. It builds dashboards and
automations from one sentence, fixes common problems and needs no API key of your own. The interface is
German. [Short English summary below.](#english)*

- **Dashboards:** baut ein eigenes „Haglo Dashboard“ und ändert auf Wunsch auch deine bestehenden.
  Vor jeder Änderung wird eine Version gesichert, die du wiederherstellen kannst.
  Mit dabei: die MANGFALL-Karten (Energiefluss, Zisterne, Raumklima, Batterien, Türen und Fenster, Mähroboter)
  in einem Design – Haglo Assist richtet sie selbst ein, ohne HACS.
- **Automationen, Skripte, Szenen:** „Wenn sich im Flur etwas bewegt, mach das Licht an.“ Du siehst
  erst einen Vorschlag und bestätigst ihn.
- **Energie:** „FENECON verbinden 192.168.178.48“ bindet FENECON- und OpenEMS-Speicher ein,
  „Energie-Dashboard einrichten“ trägt Netzbezug, Einspeisung, Solar und Batterie ein.
- **Reparieren:** „Prüfe mein System“ findet hängende Integrationen und Fehler und behebt sie nach deiner Bestätigung.
- **Schalten und fragen:** „Mach im Wohnzimmer das Licht aus“ oder „Wie warm ist es im Bad?“
- **Assist PRO (9,99 €/Monat, 6,99 € mit Hub von Haglo):** dazu Fernzugriff ohne Portfreigabe (Server in Deutschland),
  verschlüsseltes Cloud-Backup (10 GB, EU) und der Wächter, der nachts nach deinem System schaut.
- Free für alle. Bei Geräten von Haglo ist Lite mindestens 12 Monate inklusive.

### Was ist anders als bei anderen KI-Integrationen?

| | Haglo Assist | Typische LLM-Integration (HACS/Marketplace) |
|---|---|---|
| Eigener API-Schlüssel (OpenAI, Anthropic, Gemini) oder lokales Ollama nötig | nein | ja |
| Einrichtung | Repository hinzufügen, installieren, fertig | Schlüssel besorgen, Modell wählen, Prompt einstellen |
| Sprache | Deutsch, für Einsteiger geschrieben | meist Englisch |
| Sicherung vor jeder Änderung, Rückgängig | ja | je nach Projekt |
| Fernzugriff und Cloud-Backup | mit Assist PRO | nein |
| Läuft auf | Home Assistant OS / Supervised | meist jede Installation |

Wer ein eigenes Sprachmodell lokal betreiben will, ist mit einer offenen LLM-Integration gut bedient.
Haglo Assist ist für alle, die einfach wollen, dass es funktioniert.

### Installation

Voraussetzung: Home Assistant OS oder Supervised.

Hinweis: In neueren Home-Assistant-Versionen heißen Add-ons **Apps**. Der Weg ist derselbe.

1. **Einstellungen → Apps** (früher „Add-ons“) **→ App Store → ⋮ → Repositories**
2. Diese Adresse eintragen und hinzufügen:
   `https://github.com/haglotech/addons`
3. Im Store **Haglo Assist** auswählen → **Installieren** → **Starten**.
4. „In Seitenleiste anzeigen“ einschalten – links erscheint **Haglo Assist**.

[![Repository zu Home Assistant hinzufügen](https://my.home-assistant.io/badges/supervisor_add_addon_repository.svg)](https://my.home-assistant.io/redirect/supervisor_add_addon_repository/?repository_url=https%3A%2F%2Fgithub.com%2Fhaglotech%2Faddons)

### Häufige Fragen

**Brauche ich einen OpenAI- oder ChatGPT-Schlüssel?** Nein. Die KI läuft über den Haglo-Server, du brauchst kein eigenes Konto bei einem KI-Anbieter.

**Ich habe nur einen Mini-PC oder Thin Client gekauft und Home Assistant selbst installiert. Geht das?**
Ja. Haglo Assist läuft auf jedem Home Assistant OS oder Supervised, egal auf welcher Hardware – Dell Wyse 5070,
Fujitsu Futro, HP t630, Intel NUC, Raspberry Pi 4/5 oder Home Assistant Green. Installation wie oben, Start kostenlos.

**Läuft es mit Home Assistant Container (Docker)?** Nein, dort gibt es keinen App-Store für Add-ons.

**Ist Haglo Assist ein offizielles Angebot von Home Assistant?** Nein. Haglo ist ein unabhängiger Anbieter
aus Schechen in Bayern und nicht mit der Open Home Foundation oder Nabu Casa verbunden.

**Was kostet es?** Free kostenlos, Assist PRO 9,99 € im Monat (6,99 € mit einem Hub von Haglo), monatlich in der App kündbar.
Details: [haglotech.com/pages/haglo-assist](https://haglotech.com/pages/haglo-assist)

**Was ist mit Fernzugriff und Backup?** Gibt es mit Assist PRO, siehe [haglotech.com/pages/haglo-assist](https://haglotech.com/pages/haglo-assist).

<a id="english"></a>
### English

Haglo Assist is an AI assistant app (formerly "add-on") for Home Assistant OS and Supervised.
Describe what you want in one sentence and it builds dashboards, automations, scripts and scenes,
sets up the energy dashboard and FENECON/OpenEMS batteries, checks your system and fixes problems
after you confirm. Every change is backed up first and can be undone. **No OpenAI, Anthropic or Gemini
API key needed** – the AI runs through the Haglo server. The interface and answers are German.
Free to start; Assist PRO (EUR 9.99/month, EUR 6.99 with a Haglo hub) adds remote access without port forwarding (server in Germany),
encrypted cloud backup (10 GB, EU) and a nightly system watchdog.

Install: Settings → Apps → App Store → ⋮ → Repositories → add `https://github.com/haglotech/addons` →
Haglo Assist → Install → Start.

### Datenschutz

Zum Erstellen eines Dashboards überträgt das Add-on Gerätenamen, Räume, Gerätetypen
und Einheiten an den Haglo-Server (`api.haglotech.com`) und von dort an unseren
KI-Dienstleister Anthropic. Messwerte, Zustände und Verlaufsdaten werden nur übertragen, wenn du einer einzelnen Frage dazu zustimmst. Um den Kauf bei Haglo zu
bestätigen, werden Seriennummer und Netzwerkadresse des Geräts an Haglo gesendet – erst nach deiner
Zustimmung. Vorher werden keine Daten aus deinem Zuhause übertragen.
Frühere Dashboard-Versionen bleiben nur lokal auf deinem Gerät.

Aktuelle Werte einzelner Geräte (für Fragen wie „Wie warm ist es im Bad?“), der Aufbau eigener
Dashboards und eigene Automationen werden nur übertragen, wenn du dem in der App ausdrücklich zustimmst.
Details: [Datenschutzerklärung](https://haglotech.com/pages/haglo-assist-datenschutz) ·
[Nutzungsbedingungen](https://haglotech.com/pages/haglo-assist-bedingungen)

### Hilfe

info@haglotech.com

### Lizenz

Die App ist Open Source unter der [Apache-Lizenz 2.0](LICENSE). Die Namen „Haglo“ und „Haglo Assist“
und die Logos bleiben Kennzeichen von Haglo, siehe [NOTICE](NOTICE). Der Dienst hinter der App ist
nicht Teil dieser Software.

## Haglo Stick-Erkennung

Läuft still im Hintergrund, ohne Oberfläche. Steckt ein Funkstick, prüft sie einmal die Firmware:
Bei einem **Thread-Stick** (OpenThread RCP) richtet sie OpenThread Border Router und Matter Server ein,
danach genügt ein Klick auf „Entdeckt: OpenThread Border Router“. Bei einem **Zigbee-Stick** ändert sie nichts.
Sie sendet keine Daten.


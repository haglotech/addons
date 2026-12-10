# Haglo Assist

![Version](https://img.shields.io/badge/dynamic/yaml?url=https%3A%2F%2Fraw.githubusercontent.com%2Fhaglotech%2Faddons%2Fmain%2Fhaglo-assist%2Fconfig.yaml&query=%24.version&label=version&color=2e7d32)
![Version](https://img.shields.io/badge/version-1.2.1-blue)
![Maintained](https://img.shields.io/maintenance/yes/2026)
![Letzte Änderung](https://img.shields.io/github/last-commit/haglotech/addons?label=letzte%20%C3%84nderung)
![Supports aarch64](https://img.shields.io/badge/aarch64-yes-green)
![Supports amd64](https://img.shields.io/badge/amd64-yes-green)

Sag in einem Satz, was du brauchst – Haglo Assist baut Dashboards und Automationen und schaltet
deine Geräte. Auf Deutsch, ohne YAML.

- **Dashboards:** baut ein eigenes „Haglo Dashboard“ und ändert auf Wunsch auch deine bestehenden.
  Vor jeder Änderung wird eine Version gesichert, die du wiederherstellen kannst.
  Mit dabei: die MANGFALL-Karten (Energiefluss, Zisterne, Raumklima, Batterien, Türen und Fenster, Mähroboter)
  in einem Design – Haglo Assist richtet sie selbst ein, ohne HACS.
- **Automationen, Skripte, Szenen:** „Wenn sich im Flur etwas bewegt, mach das Licht an.“ Du siehst
  erst einen Vorschlag und bestätigst ihn.
- **Energie:** „FENECON verbinden 192.168.178.48“ bindet FENECON- und OpenEMS-Speicher ohne HACS ein,
  „Energie-Dashboard einrichten“ trägt Netzbezug, Einspeisung, Solar und Batterie ein – mit Rückfrage, wenn
  mehrere Zähler in Frage kommen. Läuft komplett auf deinem Gerät.
- **Schalten und fragen:** „Mach im Wohnzimmer das Licht aus“ oder „Wie warm ist es im Bad?“
- Free für alle. Bei Geräten von Haglo ist Lite mindestens 12 Monate inklusive.

Zum Erstellen eines Dashboards werden Gerätenamen, Räume, Gerätetypen, Einheiten und die Integration je Gerät
an den Haglo-Server und von dort an unseren KI-Dienstleister Anthropic übertragen.
Messwerte, Zustände und Verlaufsdaten werden nur übertragen, wenn du einer einzelnen Frage dazu zustimmst. Um den Kauf bei Haglo zu
bestätigen, werden Seriennummer und Netzwerkadresse des Geräts an Haglo gesendet – erst nach deiner
Zustimmung. Vorher werden keine Daten aus deinem Zuhause übertragen; die App meldet sich nur mit einer
zufälligen Kennung beim Haglo-Server an.
Frühere Dashboard-Versionen bleiben nur lokal auf deinem Gerät.

Aktuelle Werte einzelner Geräte (für Fragen wie „Wie warm ist es im Bad?“), der Aufbau eigener
Dashboards und eigene Automationen werden nur übertragen, wenn du dem in der App ausdrücklich zustimmst.
Soll Haglo Assist die Einstellungen einer Integration ändern, werden die Namen deiner Integrationen und die
Einstellungen der betroffenen Integration übertragen – ebenfalls erst nach deiner Zustimmung, und ohne
Passwörter, Schlüssel oder andere Zugangsdaten.
Bei Fehlern kann Haglo Assist die Fehlerprotokolle von Home Assistant lesen – nur nach deiner Zustimmung; Passwörter,
Schlüssel, E-Mail-Adressen und öffentliche IP-Adressen werden vorher geschwärzt.
Für Reparaturen kann Haglo Assist Konfigurationsdateien (z. B. configuration.yaml) lesen und nach deiner Bestätigung ändern –
nur nach deiner Zustimmung, secrets.yaml nie, mit Sicherung und anschließender Prüfung der Konfiguration.

[Datenschutz](https://haglotech.com/pages/haglo-assist-datenschutz) ·
[Nutzungsbedingungen](https://haglotech.com/pages/haglo-assist-bedingungen)

Lizenz: Apache-2.0. Mitgelieferte Open-Source-Bausteine und ihre Lizenzen:
[THIRD-PARTY-LICENSES.txt](app/static/vendor/THIRD-PARTY-LICENSES.txt), Schrift Work Sans: [OFL](app/static/fonts/OFL-LICENSE.txt).

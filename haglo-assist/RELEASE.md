# Haglo Assist ausrollen

Ein Merge auf `main` geht per Auto-Update an **alle** Hubs. Deshalb gilt vor jedem Merge, ohne Ausnahme:

1. **Tests grün** – laufen bei jedem PR automatisch (GitHub Actions „Haglo Assist Tests“), lokal:
   `python -m pytest haglo-assist/tests` und `node --test haglo-assist/tests/cards.test.mjs`.
   Dazu gehört der Vertragstest `tests/test_backend_vertrag.py`: Er baut die Anfrage an den Haglo-Server über den
   echten Weg im ungünstigsten Fall und prüft sie gegen `app/backend_vertrag.py` (was der Server annimmt).
2. **Code ins Add-on „Haglo Assist Dev“ auf Jonas' Hub** (Terminal-Add-on, Dateien von
   `raw.githubusercontent.com/haglotech/addons/<commit>/haglo-assist/app/...` nach `/addons/haglo-assist-dev/app/`),
   dann `ha apps restart local_haglo-assist-dev`.
3. **Live-Check mit echter Cloud-Anfrage**: `tools/live_check.js` im Browser auf dem Hub ausführen. Nur bei
   `BESTANDEN` weiter. Ein Test ohne Cloud-Anfrage (nur lokale Wege) zählt nicht.
4. **Jonas' OK** zum Ausrollen, dann mergen.
5. **Nach dem Merge**: Add-on auf Jonas' Hub aktualisieren und eine echte Cloud-Anfrage im echten Add-on prüfen.

Ändert sich, was die App an den Server schickt (neue Felder, mehr Text), zuerst die Grenze am Dev-Hub messen und in
`app/backend_vertrag.py` eintragen. Hintergrund: Am 04.12.2026 schickte 1.1.0 sieben statt höchstens drei Hinweise,
und jede Cloud-Anfrage auf allen Hubs scheiterte mit „Ungültige Anfrage“ – die Tests prüften damals nur den eigenen
Code, und der Hub-Test lief nur über lokale Wege.

# HAGLO Stimme – lokale Sprachsteuerung für Home Assistant (Prototyp)

Status: Prototyp, nur für Jonas' eigenen Hub. Nicht in Haglo Assist, nicht an Kunden.

## Kette

```
Mikrofon (z. B. Home Assistant Voice PE)
  → Weckwort (auf dem Gerät, microWakeWord)
  → Spracherkennung (Wyoming: Whisper / Speech-to-Phrase / später Qwen-ASR)
  → HA-eigene Befehle zuerst ("Befehle lokal bevorzugen" in der Sprachassistent-Einstellung)
  → sonst HAGLO Stimme → Haglo Frija (llama.cpp, auf dem Hub) → Schalten in HA
  → Sprachausgabe (Piper, deutsche Stimme)
```

## Teile

- `custom_components/haglo_stimme/` – Konversations-Agent für HA.
  - Prompt, Geräteliste und Werkzeug genau wie beim Training von Frija 1 (HomeCommand-Bench-Format).
  - Nur Geräte, die für Assist freigegeben sind.
  - Sicherheitsregel hart im Code: Schlösser nie auf, Garage/Tor/Tür nie auf, Alarm nie aus (egal was das Modell will).
  - Aufrufe nur auf Geräte der Liste und passende Domäne. Erfundene entity_id wird auf ein Gerät abgebildet, wenn genau eins passt.
  - Sagt Frija nichts, kommt ein kurzer Bestätigungssatz ("Okay, Stehlampe aus.").
  - Vorwärmen: Ändert sich ein Gerät, rechnet der Frija-Dienst die Geräteliste 3 s später schon vor. Ein Satz muss dann nur noch ~20 Tokens rechnen.
  - Rückfragen: Verlauf 5 Min. je Gespräch, Satz mit "?" hält das Mikrofon offen.
- `../haglo-frija/` – App für den Hub: llama.cpp-Server (offizielles Image, wählt CPU-Variante selbst, auch ohne AVX2), lädt die Modelldatei beim ersten Start von Hugging Face nach /data. Port 8099, intern erreichbar als `http://local-haglo-frija:8099/v1`.

## Einrichten am Hub (lokale App)

1. Ordner `haglo-frija` nach `/addons/haglo_frija` kopieren, in den Apps "Nach Updates suchen", "Haglo Frija" installieren und starten (Download ~800 MB).
2. Ordner `custom_components/haglo_stimme` nach `/homeassistant/custom_components/`, HA neu starten.
3. Einstellungen › Geräte & Dienste › Integration hinzufügen › "HAGLO Stimme", Adresse `http://local-haglo-frija:8099/v1`.
4. Einstellungen › Sprachassistenten › neuer Assistent: Gesprächsagent "HAGLO Stimme", "Befehle lokal bevorzugen" an, Sprache-zu-Text und Text-zu-Sprache wählen.

## Messwerte (Cloud, 23.12.2026)

Siehe Thread. Kurz: Prozessoren ohne AVX2 (Wyse 5070, Fujitsu S930) sind 2,5–5× langsamer; Q4_0-Datei dort gut doppelt so schnell wie Q8_0.

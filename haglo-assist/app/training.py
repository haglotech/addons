"""Gespräche freigeben, damit Haglo Assist besser wird.

Grundsätze (DSGVO Art. 6 Abs. 1 a, Art. 7):
- Eigene Einwilligung, getrennt von den Nutzungsbedingungen, nie vorausgewählt, keine Nachteile bei Nein.
- Gefragt wird im passenden Moment (nach einer Antwort, die geholfen hat, oder bei Daumen hoch/runter),
  aber nicht aufdringlich: höchstens einmal am Tag, nach drei Mal Nein nicht mehr von selbst.
- Gespeichert werden nur Frage, Antwort, Art und Bewertung. Vorher werden Namen von Personen, Adressen,
  E-Mail, Telefonnummern, IP- und MAC-Adressen, Koordinaten und Zugangsdaten entfernt.
- Keine Hub-ID, keine Seriennummer: nur eine zufällige Kennung, die beim Widerruf neu gewürfelt wird.
- Widerruf jederzeit mit einem Knopf: Einstellung aus, alle gespeicherten Gespräche gelöscht.
- Nach 12 Monaten wird automatisch gelöscht.
"""

import json
import re
import secrets
import time
from pathlib import Path

DIR = Path("/data/training")
QUEUE = DIR / "freigaben.jsonl"
KEEP_DAYS = 365
ASK_EVERY = 24 * 3600          # höchstens einmal am Tag von selbst fragen
MAX_DECLINES = 3               # nach dreimal Nein nicht mehr von selbst fragen
TEXT_MAX = 4000

# ---------------------------------------------------------------- Einstellung (in prefs.json)
# prefs["training"] = {"mode": None|"always"|"off", "cid": <zufällig>, "asked": ts, "declines": n, "since": ts}


def state(prefs: dict) -> dict:
    t = prefs.get("training")
    return dict(t) if isinstance(t, dict) else {}


def mode(prefs: dict) -> str | None:
    return state(prefs).get("mode")


def should_ask(prefs: dict, now: float | None = None) -> bool:
    """Darf die App von selbst fragen (Zeile unter einer hilfreichen Antwort)?"""
    t, now = state(prefs), now or time.time()
    if t.get("mode") in ("always", "off"):
        return False
    if int(t.get("declines") or 0) >= MAX_DECLINES:
        return False
    return now - float(t.get("asked") or 0) >= ASK_EVERY


def set_mode(prefs: dict, new: str | None) -> dict:
    t = state(prefs)
    if new == "always":
        t.setdefault("cid", secrets.token_hex(8))
        t["since"] = t.get("since") or int(time.time())
    t["mode"] = new
    prefs["training"] = t
    return prefs


def note_asked(prefs: dict, declined: bool = False) -> dict:
    t = state(prefs)
    t["asked"] = int(time.time())
    if declined:
        t["declines"] = int(t.get("declines") or 0) + 1
    prefs["training"] = t
    return prefs


def contributor(prefs: dict) -> str:
    t = state(prefs)
    if not t.get("cid"):
        t["cid"] = secrets.token_hex(8)
        prefs["training"] = t
    return t["cid"]


# ---------------------------------------------------------------- Persönliches entfernen
PATTERNS = [
    # Zugangsdaten
    (re.compile(r"(?i)(bearer\s+|(?:access_token|token|api[_-]?key|apikey|password|passwort|passwd|secret|pin)[\"']?\s*[:=]\s*[\"']?)([^\s'\",;&]+)"), r"\1[geschwärzt]"),
    (re.compile(r"(?i)(://)[^/\s:@]+:[^/\s@]+@"), r"\1[Zugang]@"),
    (re.compile(r"\b(?=[A-Za-z0-9_\-]*\d)(?=[A-Za-z0-9_\-]*[A-Za-z])[A-Za-z0-9_\-]{28,}\b"), "[Schlüssel]"),
    # Kontakt
    (re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+"), "[E-Mail]"),
    (re.compile(r"(?<![\w.])(?:\+|00)\d{1,3}[\s/-]?\(?\d{2,5}\)?[\s/-]?\d{3,}[\s/-]?\d{0,6}\b"), "[Telefon]"),
    (re.compile(r"(?<![\w.])0\d{2,5}[\s/-]\d{3,}(?:[\s-]\d{1,6})?\b"), "[Telefon]"),
    # Netz
    (re.compile(r"(?i)\bhttps?://[^\s/]+"), "[Adresse]"),
    (re.compile(r"\b\d{1,3}(?:\.\d{1,3}){3}(?::\d+)?\b"), "[IP]"),
    (re.compile(r"(?i)\b[0-9a-f]{2}(?:[:-][0-9a-f]{2}){5}\b"), "[MAC]"),
    (re.compile(r"(?i)\b(?:[0-9a-f]{1,4}:){4,7}[0-9a-f]{1,4}\b"), "[IP]"),
    # Ort
    (re.compile(r"-?\b\d{1,3}\.\d{4,},\s*-?\d{1,3}\.\d{4,}\b"), "[Koordinaten]"),
    (re.compile(r"\b[A-ZÄÖÜ][\wäöüß\-]*(?:straße|strasse|str\.|weg|gasse|platz|allee|ring|damm|ufer|steig|pfad)\s+\d+\s?[a-z]?\b"), "[Adresse]"),
    (re.compile(r"\b(?:[A-ZÄÖÜ][\wäöüß]+\s){1,2}(?:Straße|Strasse|Str\.|Weg|Gasse|Platz|Allee|Ring)\s+\d+\s?[a-z]?\b"), "[Adresse]"),
    (re.compile(r"\b\d{5}\s+[A-ZÄÖÜ][\wäöüß\-]+(?:\s(?:am|an der|im|bei)\s[A-ZÄÖÜ][\wäöüß\-]+)?"), "[Ort]"),
]

# Wörter, die in Gerätenamen oft vorkommen, aber keine Person sind
NOT_A_NAME = {"home", "zuhause", "haus", "wohnung", "küche", "kueche", "bad", "flur", "garten", "büro", "buero",
              "schlafzimmer", "wohnzimmer", "kinderzimmer", "keller", "garage", "admin", "haglo", "assist", "user",
              "supervisor", "homeassistant", "home assistant", "test", "gast"}


def name_terms(names) -> list[str]:
    """Aus Personen-/Nutzernamen die Wörter, die entfernt werden: ganzer Name, Vor- und Nachname,
    und die Schreibweise in Entitäts-IDs (jonas_handy)."""
    out = set()
    for n in names or []:
        n = str(n or "").strip()
        if not n:
            continue
        parts = [p for p in re.split(r"[\s_.\-]+", n) if len(p) >= 3 and p.lower() not in NOT_A_NAME]
        if n.lower() not in NOT_A_NAME and len(n) >= 3:
            out.add(n)
        out.update(parts)
    return sorted(out, key=len, reverse=True)


def anonymize(text: str, names=(), places=()) -> str:
    """Entfernt Persönliches. names: Personen (HA-Personen, Nutzer). places: Ortsname, eigene Adressen."""
    text = str(text or "")
    for p in sorted({str(x).strip() for x in places or [] if str(x or "").strip() and len(str(x).strip()) >= 3}, key=len, reverse=True):
        text = re.sub(re.escape(p), "[Ort]", text, flags=re.I)
    for pat, sub in PATTERNS:
        text = pat.sub(sub, text)
    for n in name_terms(names):
        esc = re.escape(n)
        # „Jonas“, „jonas_handy“, „Jonas'“, „Jonas’ Handy“ – aber nicht „Jonasstraße“ als Teil eines längeren Worts
        text = re.sub(rf"(?i)(?<![A-Za-zÄÖÜäöüß]){esc}(?=$|[^A-Za-zÄÖÜäöüß])", "[Name]", text)
    return text


# ---------------------------------------------------------------- Ablage
def _read() -> list[dict]:
    try:
        return [json.loads(x) for x in QUEUE.read_text().splitlines() if x.strip()]
    except Exception:
        return []


def _write(items: list[dict]) -> None:
    DIR.mkdir(parents=True, exist_ok=True)
    tmp = QUEUE.with_suffix(".tmp")
    tmp.write_text("".join(json.dumps(i, ensure_ascii=False) + "\n" for i in items))
    tmp.replace(QUEUE)


def prune(now: float | None = None) -> int:
    """Löscht, was älter als 12 Monate ist. Gibt die Zahl der gelöschten Einträge zurück."""
    now = now or time.time()
    items = _read()
    keep = [i for i in items if now - float(i.get("ts") or 0) < KEEP_DAYS * 86400]
    if len(keep) != len(items):
        _write(keep)
    return len(items) - len(keep)


def record(entry: dict, cid: str, rating: str | None, version: str, names=(), places=()) -> dict:
    """Ein Gespräch (ein Verlaufseintrag) in freigabefähiger Form – ohne Persönliches."""
    route = entry.get("route") or {}
    return {
        "sid": secrets.token_hex(6),                    # zufällig, nur zum gezielten Löschen
        "cid": cid,                                    # zufällige Kennung, keine Hub-ID
        "ts": int(time.time()),
        "tag": time.strftime("%Y-%m-%d"),
        "src": str(entry.get("id") or ""),             # bleibt lokal, damit ein Gespräch nur einmal drin ist
        "art": entry.get("kind"),
        "weg": "lokal" if entry.get("local") else (route.get("via") or "cloud"),
        "frage": anonymize(entry.get("wish") or "", names, places)[:TEXT_MAX],
        "antwort": anonymize(entry.get("text") or "", names, places)[:TEXT_MAX],
        "schritte": [anonymize(s.get("title") or "", names, places)[:200] for s in (entry.get("steps") or [])][:20],
        "fehlgeschlagen": any(s.get("failed") for s in (entry.get("steps") or [])),
        "rueckgaengig": bool(entry.get("undone")),
        "bewertung": rating,
        "version": version,
        "upload": "wartet",
    }


def add(rec: dict) -> bool:
    """Legt ab. Dasselbe Gespräch nur einmal – eine spätere Bewertung ersetzt die frühere."""
    items = [i for i in _read() if not (rec.get("src") and i.get("src") == rec["src"])]
    items.append(rec)
    _write(items)
    return True


def items() -> list[dict]:
    return _read()


def shared_ids() -> set:
    return {i.get("src") for i in _read() if i.get("src")}


def delete_all() -> int:
    n = len(_read())
    try:
        QUEUE.unlink()
    except FileNotFoundError:
        pass
    return n


def delete_one(sid: str) -> bool:
    items_ = _read()
    keep = [i for i in items_ if i.get("sid") != sid]
    if len(keep) == len(items_):
        return False
    _write(keep)
    return True


def public(rec: dict) -> dict:
    """So sieht der Nutzer, was gespeichert ist (ohne interne Felder)."""
    return {k: rec.get(k) for k in ("sid", "tag", "art", "weg", "frage", "antwort", "schritte", "bewertung", "upload")}

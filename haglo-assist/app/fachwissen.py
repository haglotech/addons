"""Fachwissen von Haglo Assist, das ohne KI auskommt.

Manche Aufgaben kommen bei Kunden immer wieder und brauchen feste Fakten statt einer Vermutung der KI:
- HACS gibt es ab Home Assistant 2026.11 nicht mehr, dafür den eingebauten Marketplace.
- Ein FENECON-/OpenEMS-Speicher lässt sich ohne HACS über seine REST-Schnittstelle anbinden
  (FEMS-App „REST/JSON-Lesezugriff“, laut FENECON im Lieferumfang; Port 80, Benutzer beliebig, z. B. „x“,
  Passwort des Gast-Zugangs „user“): http://<IP>/rest/channel/_sum/<Kanal>.
- Das Energie-Dashboard wird über energy/save_prefs eingetragen – mit Rückfrage, welcher Zähler was misst.

Hier steht nur Logik ohne Netzwerk (gut testbar). Die Abläufe mit Home Assistant stehen in server.py.
"""

import re

# ---------------------------------------------------------------- Erkennen, worum es geht
FENECON = re.compile(r"fenecon|openems|\bfems\b", re.I)
HACS = re.compile(r"\bhacs\b|market\s?place|marktplatz", re.I)
ENERGIE = re.compile(r"energie[\s-]*(dashboard|übersicht|uebersicht|verteilung|einstellung)|netzbezug|einspeis|"
                     r"stromquellen|energy[\s-]*dashboard", re.I)
ENERGIE_TUN = re.compile(r"einricht|richte|trag|mach|bau|konfigur|eintrag|hinzufüg|hinzufueg|anleg|einstell|zuordn|richtig|falsch|setz|"
                         r"verbind|ändern|aendern|fehlt|leer|geht nicht|funktioniert nicht|zeigt nichts|aufnehm|übernehm", re.I)
FRAGE_WERT = re.compile(r"^\s*(wie\s?viel|wieviel|was\s+(zeigt|sagt|ist)|wie\s+hoch|wie\s+voll|zeig\s+mir\s+den)", re.I)
ALS_START = re.compile(r"als\s+(meine\s+|die\s+)?startseite|zur\s+startseite\s+machen|startseite\s+(festlegen|setzen|machen)", re.I)
START_ZURUECK = re.compile(r"(alte|bisherige|vorherige|ursprüngliche|urspruengliche)\s+startseite|startseite\s+zurück|"
                           r"räume[\w\s-]*(weg|verschwunden|fehl|zurück|wieder)|raeume[\w\s-]*(weg|verschwunden|zurueck)", re.I)
# „Ich habe die Übersicht gelöscht, bitte wieder hinzufügen“ – auch mit Tippfehlern („geööscjht“, „ewieder“)
WIEDER = re.compile(r"wieder|zurück|zurueck|herstell|restore", re.I)
DASH_WORT = re.compile(r"übersicht|uebersicht|dashboard|startseite|hauptseite|karten|reiter|unterseite|ansicht", re.I)
WEG = re.compile(r"l[öo]e?sch|gel[öo]|ge[öo]{1,2}s|\bweg\b|verschwunden|entfernt|verloren|kaputt|wieder\s*her|"
                 r"zurück\s*hol|zurueck\s*hol|zurückbring|fehl", re.I)
IP = re.compile(r"(?<![\d.])(?:\d{1,3}\.){3}\d{1,3}(?![\d.])")
NUR_ADRESSE = re.compile(r"^\s*(?:https?://)?(?:\d{1,3}\.){3}\d{1,3}(?:/\d{1,2})?(?::\d+)?(?:/\S*)?\s*$", re.I)


# ---------------------------------------------------------------- Fragen zu Haglo Assist selbst (Persona-Test 10.12.2026)
# Die Cloud-KI kannte die eigenen Funktionen nicht und schickte Kunden zu Home Assistant Cloud (fremdes Abo).
# Diese Fragen beantwortet Haglo Assist deshalb selbst – aus dem echten Zustand der Module, ohne Kontingent.
FRAGE = re.compile(r"\?|^\s*(wie|wo|was|wann|warum|wieso|weshalb|kann|geht|gibt|ist|sind|hab|habe|brauch|muss|soll|welche|wer)\b|"
                   r"erklär|erklaer|zeig mir wie|hilf", re.I)
P_SPRACHE = re.compile(r"\b(in|mit|über|ueber|zu|für|fuer)\s+(die\s+|der\s+)?(alexa|google\s?home|google\s+assistant|apple\s?home|homekit|siri|echo)\b|"
                       r"(alexa|google\s?home|apple\s?home|homekit|siri)\s*(verbind|einricht|kopp|anbind|steuer|hinzufüg|hinzufueg|einbind|nutzen|sprech|sagen)|"
                       r"sprachsteuerung|sprachassistent|per\s+sprache", re.I)
P_FERN = re.compile(r"von\s+unterwegs|fernzugriff|fernzugang|von\s+au(ß|ss)en|aus\s+der\s+ferne|unterwegs\s+(zugreif|steuer|sehen|nutzen|erreich)|"
                    r"außerhalb\s+(des|vom)\s+(wlan|heimnetz|hause)|ausserhalb\s+(des|vom)\s+(wlan|heimnetz|hause)|home\.haglotech|remote[\s-]?zugriff", re.I)
P_ABO = re.compile(r"kündig|kuendig|abo\b|abonnement|was\s+kostet|kosten\s+(von|für|fuer)|preis\s+(von|für|fuer)|assist\s+pro|\bpro\s+plan|"
                   r"upgrade|vertrag|rechnung|zahlung|bezahl", re.I)
P_BACKUP = re.compile(r"backup|sicherung|gesichert|sichern", re.I)
P_BACKUP_FRAGE = re.compile(r"wo\s+(liegen|sind|werden|liegt)|cloud|kündig|kuendig|wie\s+viel\s+(platz|speicher)|wie\s+gro(ß|ss)|"
                            r"verschlüssel|verschluessel|was\s+passiert|automatisch|wie\s+oft|wiederherstell", re.I)
P_DATEN = re.compile(r"datenschutz|dsgvo|welche\s+daten|meine\s+daten|daten\s+(schick|send|übertrag|uebertrag|speicher)|was\s+(schickst|sendest)", re.I)
P_NABU = re.compile(r"nabu\s?casa|home\s?assistant\s+(cloud|link)\b|\bha[\s-]cloud", re.I)
P_WAECHTER = re.compile(r"\bwächter|\bwaechter", re.I)
P_KOENNEN = re.compile(r"^\s*(was\s+(kannst|machst)\s+du|wer\s+bist\s+du|was\s+ist\s+haglo\s+assist|wofür\s+bist\s+du|wofuer\s+bist\s+du|"
                       r"was\s+kann\s+(ich\s+mit\s+dir|haglo\s+assist)|hilfe\s*$)", re.I)
P_HUB_LED = re.compile(r"(?=.*\b(mein\s+gerät|mein\s+geraet|das\s+gerät|das\s+geraet|hub|haglo|box|kasten|server|thin\s?client|mini[\s-]?pc)\b)"
                       r"(?=.*(blinkt|leuchtet|lämpchen|laempchen|\bled\b|kaputt|defekt|startet\s+nicht|geht\s+nicht\s+(mehr\s+)?an|tot\b))", re.I | re.S)


def produkt(wish: str) -> str | None:
    """Fragen zu Haglo Assist selbst: "sprache", "fern", "abo", "backup", "daten", "waechter", "koennen", "hub", "nabu" oder None.
    Nur echte Fragen – ein Befehl wie „Schalte die Alexa-Steckdose aus“ bleibt beim Schnellweg."""
    w = wish.strip()
    if P_KOENNEN.search(w):
        return "koennen"
    if not FRAGE.search(w):
        return None
    if P_HUB_LED.search(w):
        return "hub"
    if P_NABU.search(w):
        return "nabu"
    if P_WAECHTER.search(w):
        return "waechter"
    if P_SPRACHE.search(w):
        return "sprache"
    if P_FERN.search(w):
        return "fern"
    if P_DATEN.search(w):
        return "daten"
    if P_BACKUP.search(w) and P_BACKUP_FRAGE.search(w):
        return "backup"
    if P_ABO.search(w):
        return "abo"
    return None


PREISE = "Lite 2,99 € im Monat (29 € im Jahr), PRO 6,99 € (69 €), MAX 12,99 € (129 €)"
KUENDIGEN_URL = "https://api.haglotech.com/kuendigen"


def produkt_text(thema: str, m: dict) -> str:
    """Antwort aus dem echten Zustand der Module (m wie /api/modules). Links „#karte:<id>“ öffnen die Karte in der App."""
    plan = (m.get("plan") or {})
    pname = plan.get("plan_name") or "Free"
    r, v, b = m.get("remote") or {}, m.get("voice") or {}, m.get("backup") or {}
    if thema == "sprache":
        if v.get("paired"):
            apps = ", ".join(v.get("apps") or []) or "deiner Sprach-App"
            st = f"Die Sprachsteuerung ist schon mit {apps} gekoppelt. Welche Geräte Alexa & Co. sehen, wählst du in der Karte aus."
        elif v.get("enabled"):
            st = "Die Sprachsteuerung ist eingeschaltet, aber noch nicht gekoppelt. Öffne die Karte und scanne den QR-Code mit deiner App."
        else:
            st = "Schalte sie in der Karte Sprachsteuerung ein und scanne danach den QR-Code mit deiner App."
        return ("Das geht direkt mit Haglo Assist, ohne zusätzliches Abo: Alexa, Google Home und Apple Home verbinden sich über "
                "**Matter** lokal in deinem Heimnetz. " + st +
                "\n\nSo geht es: In der Alexa-, Google-Home- oder Apple-Home-App „Gerät hinzufügen“ → „Matter“ wählen und den QR-Code "
                "aus der Karte scannen. Danach zum Beispiel: „Alexa, schalte das Licht im Wohnzimmer an“."
                "\n\n[Sprachsteuerung öffnen](#karte:voice)")
    if thema == "fern":
        if r.get("allowed") and r.get("connected") and r.get("url"):
            st = f"Bei dir ist er eingeschaltet und verbunden. Deine Adresse: {r['url']} – im Browser oder in der Home-Assistant-App eintragen."
        elif r.get("allowed"):
            st = "Er ist in deinem Plan enthalten. Schalte ihn in der Karte Fernzugriff ein, dann bekommst du deine feste Adresse."
        else:
            st = f"Er ist in Assist PRO und MAX enthalten (du hast gerade {pname}). In der Karte siehst du, wie du ihn freischaltest."
        return ("Von unterwegs kommst du mit dem **Fernzugriff von Haglo Assist** an dein Zuhause: eine feste Adresse "
                "(…home.haglotech.com), verschlüsselt über unseren Server in Deutschland, ohne Portfreigabe am Router. " + st +
                "\n\n[Fernzugriff öffnen](#karte:remote)")
    if thema == "backup":
        lim = {"lite": "1 GB", "pro": "10 GB", "max": "25 GB"}.get(str(plan.get("level") or ""), "")
        cloud_on = bool((b.get("settings") or {}).get("cloud_target"))
        st = ("Bei dir ist das Cloud-Backup eingeschaltet." if cloud_on else
              "Bei dir landen die Sicherungen gerade nur auf dem Hub. Das Cloud-Backup schaltest du in der Karte Backups ein – "
              "es geht nie von allein an.")
        return ("Deine Sicherungen liegen immer auf dem Hub. Mit dem **Cloud-Backup** kommt zusätzlich eine verschlüsselte Kopie "
                "außer Haus, gespeichert in der EU." + (f" In deinem Plan hast du {lim} Platz; ist er voll, fällt die älteste "
                "Cloud-Sicherung weg." if lim else " Lite hat 1 GB, PRO 10 GB, MAX 25 GB.") + " " + st +
                "\n\nEndet dein Plan, bleiben die Cloud-Sicherungen noch 30 Tage zum Herunterladen, danach werden sie gelöscht. "
                "Die Sicherungen auf dem Hub bleiben immer.\n\n[Backups öffnen](#karte:backup)")
    if thema == "abo":
        sub = plan.get("subscription") or {}
        if sub.get("active"):
            st = (f"Du hast {pname}" + (" – gekündigt zum Ende des Zeitraums." if sub.get("cancel_at_period_end") else ".") +
                  " Wechseln oder kündigen kannst du jederzeit in der Kachel „Plan“ unter „Abo verwalten“.")
        else:
            st = f"Du nutzt gerade {pname}, ohne Abo."
        return (f"Die Pläne von Haglo Assist: {PREISE}. PRO enthält Fernzugriff, Cloud-Backup (10 GB), den Wächter und mehr KI. "
                + st + f"\n\nKündigen geht jederzeit zum Ende des bezahlten Zeitraums – in der App unter „Abo verwalten“ oder "
                f"ohne Anmeldung über [Verträge hier kündigen]({KUENDIGEN_URL}). Die Sicherungen bleiben danach 30 Tage abrufbar."
                "\n\n[Plan & Abo öffnen](#karte:plan)")
    if thema == "daten":
        return ("Was an den Haglo-Server geht: Nur wenn du die Cloud-KI fragst, schickt Haglo Assist deinen Wunsch und die dafür "
                "nötigen Geräte (Namen, Räume, Zustände). Passwörter und Schlüssel werden vorher geschwärzt, Kamerabilder nie geschickt. Viele Fragen beantwortet Haglo "
                "Assist direkt auf dem Hub, dann geht gar nichts raus. Cloud-Backups sind verschlüsselt und liegen in der EU, "
                "der Fernzugriff läuft verschlüsselt über unseren Server in Deutschland."
                "\n\nAlle Einzelheiten stehen in den [Datenschutzhinweisen](https://haglotech.com/pages/haglo-assist-datenschutz).")
    if thema == "waechter":
        return ("Der **Wächter** von Haglo Assist (ab PRO) schaut jede Nacht um 4:40 Uhr nach deinem System: Geräte, die offline "
                "sind, schwache Batterien, Integrationen, die nicht starten, offene Meldungen und Updates. Was sich sicher beheben "
                "lässt – eine hängende Integration neu laden –, behebt er selbst. Er schaltet nie Geräte."
                "\n\nAuf Wunsch schickt er dir eine Push-Nachricht aufs Handy bei Wasser-, Rauch-, Gas- oder CO-Alarm. "
                "App-Updates spielt er sicher ein: vorher gesichert, und geht danach etwas kaputt, wird automatisch zurückgesetzt."
                "\n\n[Wächter öffnen](#karte:waechter)")
    if thema == "nabu":
        fern = "ist bei dir schon dabei" if r.get("allowed") else f"gibt es ab PRO (du hast gerade {pname})"
        return ("Nein, ein Abo bei Home Assistant Cloud (Nabu Casa) brauchst du nicht. Was es dort gibt, bringt Haglo Assist mit:"
                f"\n\n- **Fernzugriff** von unterwegs über unseren Server in Deutschland – {fern}"
                "\n- **Cloud-Backup**, verschlüsselt in der EU (Lite 1 GB, PRO 10 GB, MAX 25 GB)"
                "\n- **Sprachsteuerung** für Alexa, Google Home und Apple Home über Matter, lokal und ohne Abo"
                "\n\nDazu kommen der KI-Assistent auf Deutsch und ab PRO der Wächter, der nachts nach deinem System schaut."
                "\n\n[Plan & Abo öffnen](#karte:plan)")
    if thema == "hub":
        return ("Blinkt oder leuchtet etwas am Haglo-Hub selbst, ist das meist kein Defekt: Beim Start dauert es etwa eine Minute, "
                "bis Home Assistant da ist – in der Zeit bitte nicht den Strom ziehen. Geht danach http://homeassistant.local nicht "
                "auf, prüfe das LAN-Kabel direkt am Router und starte den Hub einmal neu (Netzteil 10 Sekunden ab)."
                "\n\nHilft das nicht, schreib uns kurz an info@haglotech.com – mit einem Foto vom Gerät. Wir melden uns schnell.")
    # koennen
    return ("Ich bin **Haglo Assist** und kümmere mich um dein Home Assistant – auf Deutsch, ohne Technik-Kenntnisse:"
            "\n\n- **Fragen beantworten:** „Wie warm ist es im Bad?“, „Wie voll ist der Speicher?“, „Wie wird das Wetter morgen?“"
            "\n- **Schalten:** „Schalte das Licht im Flur aus“"
            "\n- **Bauen:** Dashboards und Automationen, z. B. „Wenn ich gehe, alle Lichter aus“"
            "\n- **Aufräumen:** „Prüfe mein System“ findet Probleme und behebt sie nach deinem OK"
            "\n\nDazu in der Übersicht: Sprachsteuerung für Alexa, Google Home und Apple Home, Backups, Updates und Reparaturen. "
            f"Mit PRO außerdem Fernzugriff von unterwegs, Cloud-Backup und der Wächter. Du hast gerade {pname}.")


def welches(wish: str, dialog: list | None = None, wartet: str | None = None) -> str | None:
    """Welches Fachmodul zuständig ist: "fenecon", "energie", "hacs", "startseite", "startseite_zurueck",
    "wiederherstellen" oder None."""
    text = " ".join([wish] + [str(d.get("antwort", "")) for d in dialog or [] if isinstance(d, dict)])
    fragen = [str(d.get("frage", "")) for d in dialog or [] if isinstance(d, dict)]
    if any(f in FRAGEN_FENECON for f in fragen):
        return "fenecon"
    if any(f in FRAGEN_ENERGIE.values() for f in fragen):
        return "energie"
    if dialog:
        return None                 # Rückfragen der KI gehören der KI
    if ALS_START.search(wish):
        return "startseite"
    if START_ZURUECK.search(wish):
        return "startseite_zurueck"
    if WIEDER.search(wish) and DASH_WORT.search(wish) and WEG.search(wish):
        return "wiederherstellen"
    if FENECON.search(text) and not FRAGE_WERT.search(wish):
        return "fenecon"
    if wartet == "fenecon" and NUR_ADRESSE.match(wish):
        return "fenecon"            # Antwort auf „Wie lautet die IP-Adresse deines FENECON-Systems?“
    if ENERGIE.search(wish) and ENERGIE_TUN.search(wish) and not FRAGE_WERT.search(wish):
        return "energie"
    if HACS.search(wish):
        return "hacs"
    return None


def adresse(wish: str, dialog: list | None = None) -> str | None:
    for text in [wish] + [str(d.get("antwort", "")) for d in dialog or [] if isinstance(d, dict)]:
        m = IP.search(text)
        if m:
            return m.group(0)
    return None


# ---------------------------------------------------------------- Home-Assistant-Version
def version_tuple(v: str | None) -> tuple[int, int]:
    m = re.match(r"(\d{4})\.(\d{1,2})", str(v or ""))
    return (int(m.group(1)), int(m.group(2))) if m else (0, 0)


def hat_marketplace(v: str | None) -> bool:
    """Ab Home Assistant 2026.11 ist HACS als „Marketplace“ eingebaut; HACS selbst lässt sich nicht mehr installieren."""
    return version_tuple(v) >= (2026, 11)


MARKETPLACE_WEG = ("Öffne in Home Assistant **Einstellungen → Marketplace**. Der Punkt ist nur für Administratoren sichtbar "
                   "und steht nicht in der Seitenleiste. Beim ersten Öffnen erscheint ein Hinweis – dort „Ich bin mir der "
                   "Risiken bewusst und stimme zu“ bestätigen, sonst lässt sich nichts installieren. Danach oben suchen und "
                   "„Installieren“ wählen. Ein Terminal brauchst du dafür nicht.")


def hacs_text(version: str | None, wish: str, admin: bool | None) -> str:
    """Ehrliche Antwort auf „HACS installieren / über HACS herunterladen“ – ohne erfundene Menüpunkte."""
    v = version or "unbekannt"
    if hat_marketplace(version):
        text = (f"HACS gibt es seit Home Assistant 2026.11 nicht mehr – es ist jetzt fest eingebaut und heißt **Marketplace**. "
                f"Dein Home Assistant hat Version {v}, du brauchst HACS also nicht zu installieren (der alte Befehl im Terminal "
                f"bricht genau deshalb mit einer Fehlermeldung ab).\n\n{MARKETPLACE_WEG}")
        if admin is False:
            text += ("\n\nDu bist gerade nicht als Administrator angemeldet – deshalb siehst du den Marketplace nicht. "
                     "Melde dich mit dem Konto an, das du beim Einrichten angelegt hast.")
    else:
        text = (f"Dein Home Assistant hat Version {v}. Ab Version 2026.11 ist HACS fest eingebaut (Einstellungen → Marketplace), "
                f"dann brauchst du kein Terminal und keinen Code mehr. Am einfachsten ist deshalb, Home Assistant zu aktualisieren.")
    if FENECON.search(wish):
        text += ("\n\nFür dein FENECON-System brauchst du übrigens gar nichts herunterzuladen: Ich verbinde es direkt über "
                 "seine eingebaute Schnittstelle. Schreib einfach: **FENECON verbinden** und die IP-Adresse, z. B. "
                 "„FENECON verbinden 192.168.178.48“.")
    return text


# ---------------------------------------------------------------- FENECON / OpenEMS über REST
FENECON_USER = "x"
FENECON_PASSWORT = "user"           # Gast-Zugang des FEMS, nur lesen (FENECON-Doku „REST/JSON-Lesezugriff“)
FENECON_DATEI = "packages/haglo_fenecon.yaml"
FRAGE_FENECON_PASSWORT = "Welches Passwort hat der lokale Zugang deines FENECON-Systems?"
FRAGEN_FENECON = {FRAGE_FENECON_PASSWORT}

# Kanal → (Name in Home Assistant, unique_id, Art, Energie-Rolle)
FENECON_KANAELE = [
    ("GridBuyActiveEnergy", "FENECON Netzbezug", "haglo_fenecon_netzbezug", "energie", "netzbezug"),
    ("GridSellActiveEnergy", "FENECON Einspeisung", "haglo_fenecon_einspeisung", "energie", "einspeisung"),
    ("ProductionActiveEnergy", "FENECON PV-Erzeugung", "haglo_fenecon_pv_erzeugung", "energie", "solar"),
    ("EssDcChargeEnergy", "FENECON Batterie geladen", "haglo_fenecon_batterie_geladen", "energie", "batterie_laden"),
    ("EssDcDischargeEnergy", "FENECON Batterie entladen", "haglo_fenecon_batterie_entladen", "energie", "batterie_entladen"),
    ("ConsumptionActiveEnergy", "FENECON Hausverbrauch", "haglo_fenecon_hausverbrauch", "energie", None),
    ("EssSoc", "FENECON Batterie Ladestand", "haglo_fenecon_batterie_ladestand", "prozent", None),
    ("GridActivePower", "FENECON Netz Leistung", "haglo_fenecon_netz_leistung", "leistung", None),
    ("ProductionActivePower", "FENECON PV Leistung", "haglo_fenecon_pv_leistung", "leistung", None),
    ("ConsumptionActivePower", "FENECON Hausverbrauch Leistung", "haglo_fenecon_haus_leistung", "leistung", None),
    ("EssDischargePower", "FENECON Batterie Leistung", "haglo_fenecon_batterie_leistung", "leistung", None),
]

ART = {
    "energie": ("Wh", "energy", "total_increasing", 120),
    "leistung": ("W", "power", "measurement", 15),
    "prozent": ("%", "battery", "measurement", 60),
}


def fenecon_url(host: str, kanal: str) -> str:
    return f"http://{host}/rest/channel/_sum/{kanal}"


def fenecon_wert(data) -> float | None:
    """Antwort der FEMS-REST-Schnittstelle: {"address": "_sum/EssSoc", "unit": "%", "value": 99}."""
    if not isinstance(data, dict) or "value" not in data:
        return None
    v = data.get("value")
    return float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else None


def fenecon_paket(host: str, kanaele: list[str], passwort: str = FENECON_PASSWORT) -> str:
    """packages/haglo_fenecon.yaml: je Kanal ein REST-Sensor (eingebaute Integration „RESTful“, kein HACS nötig)."""
    pw = passwort.replace("\\", "\\\\").replace('"', '\\"')
    lines = ["# Angelegt von Haglo Assist: FENECON/OpenEMS über die REST-Schnittstelle des FEMS (nur lesen).",
             "# Entfernen: Datei löschen und Home Assistant neu starten – oder in Haglo Assist „Rückgängig“.",
             "rest:"]
    for kanal, name, uid, art, _ in FENECON_KANAELE:
        if kanal not in kanaele:
            continue
        unit, dc, sc, scan = ART[art]
        lines += [f"  - resource: {fenecon_url(host, kanal)}",
                  "    authentication: basic",
                  f"    username: {FENECON_USER}",
                  f'    password: "{pw}"',
                  f"    scan_interval: {scan}",
                  "    timeout: 10",
                  "    sensor:",
                  f'      - name: "{name}"',
                  f"        unique_id: {uid}",
                  '        value_template: "{{ value_json.value }}"',
                  f'        unit_of_measurement: "{unit}"',
                  f"        device_class: {dc}",
                  f"        state_class: {sc}"]
    return "\n".join(lines) + "\n"


def fenecon_rollen(kanaele: list[str]) -> dict[str, str]:
    """Energie-Rollen für das Energie-Dashboard, als Verweis auf die unique_id („uid:…“) – die Entität entsteht erst nach dem Neustart."""
    out = {rolle: f"uid:{uid}" for kanal, _, uid, _, rolle in FENECON_KANAELE if rolle and kanal in kanaele}
    if not ("batterie_laden" in out and "batterie_entladen" in out):
        out.pop("batterie_laden", None)
        out.pop("batterie_entladen", None)
    return out


def fenecon_frage_ip() -> str:
    return ("Ich verbinde dein FENECON-System direkt über seine eingebaute Schnittstelle – ohne HACS, ohne Terminal. "
            "Dafür brauche ich nur seine IP-Adresse im Heimnetz. Du findest sie in der Fritzbox unter **Heimnetz → Netzwerk** "
            "(das Gerät heißt meist „fems…“). Schreib sie mir einfach hierher, z. B. **192.168.178.48**.")


def fenecon_ohne_rest(host: str, status: int | None) -> str:
    if status is None:
        return (f"Unter {host} antwortet gerade nichts. Ist das FENECON-System eingeschaltet und im selben Netz wie dein "
                f"Home Assistant? Prüfe die Adresse in der Fritzbox unter Heimnetz → Netzwerk und schreib sie mir noch einmal.")
    return (f"Unter {host} antwortet zwar ein Gerät, aber nicht die Daten-Schnittstelle des FENECON-Systems "
            f"(Antwort {status}). Dafür braucht das FEMS die App „REST/JSON-Lesezugriff“ – laut FENECON gehört sie zum "
            f"Lieferumfang, muss aber eingeschaltet sein. Bitte deinen Installateur oder den FENECON-Service, sie zu "
            f"aktivieren. Danach schreib mir einfach noch einmal „FENECON verbinden {host}“.")


# ---------------------------------------------------------------- Energie-Dashboard
ROLLEN = ["netzbezug", "einspeisung", "solar", "batterie_laden", "batterie_entladen"]
ROLLEN_NAME = {"netzbezug": "Netzbezug", "einspeisung": "Einspeisung", "solar": "Solar-Erzeugung",
               "batterie_laden": "Batterie geladen", "batterie_entladen": "Batterie entladen"}
FRAGEN_ENERGIE = {
    "netzbezug": "Welcher Zähler misst den Strom, den du aus dem Netz beziehst (Netzbezug)?",
    "einspeisung": "Welcher Zähler misst den Strom, den du ins Netz einspeist?",
    "solar": "Welcher Zähler misst, was deine Solaranlage erzeugt?",
    "batterie_laden": "Welcher Zähler misst, was in deine Batterie geladen wird?",
    "batterie_entladen": "Welcher Zähler misst, was aus deiner Batterie entladen wird?",
}
KEINER = "Keiner davon"

_WORTE = {
    "netzbezug": r"bezug|import|from[_ ]?grid|grid[_ ]?(buy|import|consum)|consumed|purchase|netz[_ ]?verbrauch|"
                 r"total[_ ]?active[_ ]?energy$|energy[_ ]?consumption|zaehlerstand[_ ]?bezug|1[._]8[._]0",
    "einspeisung": r"einspeis|export|returned|return[_ ]?to|to[_ ]?grid|grid[_ ]?(sell|export|feed)|feed[_ ]?in|"
                   r"rücklief|ruecklief|2[._]8[._]0",
    "solar": r"solar|\bpv\b|pv[_ ]|photovolt|production|produktion|erzeug|yield|ertrag|inverter|wechselrichter",
    "batterie_laden": r"(batter|akku|speicher|\bess|ess\d|storage).*(charge|lade|geladen)|(charge|lade|geladen).*(batter|akku|speicher|storage)",
    "batterie_entladen": r"(batter|akku|speicher|\bess|ess\d|storage).*(discharge|entlad)|(discharge|entlad).*(batter|akku|speicher|storage)",
}
_GEGEN = {
    "netzbezug": r"einspeis|export|returned|to[_ ]?grid|sell|feed|solar|\bpv\b|production|batter|akku|charge|lade",
    "einspeisung": r"bezug|import|from[_ ]?grid|purchase|batter|akku|charge",
    "solar": r"batter|akku|charge|grid|netz|export|import|bezug|einspeis",
    "batterie_laden": r"discharge|entlad",
    "batterie_entladen": r"(?<!dis)charge(?!.*discharge)|geladen",
}


def ist_energiezaehler(st: dict) -> bool:
    a = st.get("attributes") or {}
    return (str(st.get("entity_id", "")).startswith("sensor.") and a.get("device_class") == "energy"
            and a.get("state_class") in ("total", "total_increasing")
            and str(a.get("unit_of_measurement", "")) in ("Wh", "kWh", "MWh", "GJ", "MJ"))


def kandidaten(states: list[dict], rolle: str) -> list[dict]:
    """Energiezähler, die zu der Rolle passen – nach Namen und Kennung, bester zuerst."""
    out = []
    for st in states:
        if not ist_energiezaehler(st):
            continue
        name = str((st.get("attributes") or {}).get("friendly_name") or "")
        text = (st["entity_id"] + " " + name).lower()
        if re.search(_WORTE[rolle], text) and not re.search(_GEGEN[rolle], text):
            out.append(st)
    return out


def zaehler_text(st: dict) -> str:
    """Eine Auswahl in der Rückfrage: Name, aktueller Wert und Kennung – so lassen sich gleich benannte Zähler
    (z. B. drei Phasen eines Shelly) auseinanderhalten."""
    a = st.get("attributes") or {}
    name = str(a.get("friendly_name") or st.get("entity_id"))
    wert = st.get("state")
    try:
        wert = f"{float(wert):,.1f}".replace(",", " ").replace(".", ",")
    except (TypeError, ValueError):
        pass
    return f"{name} ({wert} {a.get('unit_of_measurement', '')}) · {st.get('entity_id')}"


GRID_ROLLEN = ("netzbezug", "einspeisung")


def gewaehlt(dialog: list | None, rolle: str, states: list[dict]) -> list[str] | None:
    """Antwort auf die Rückfrage zu einer Rolle: Liste der entity_ids ([] für „keiner“), None für „noch nicht gefragt“."""
    for d in dialog or []:
        if isinstance(d, dict) and d.get("frage") == FRAGEN_ENERGIE[rolle]:
            antwort = str(d.get("antwort", ""))
            if KEINER.lower() in antwort.lower() or "entscheide du" in antwort.lower():
                return []
            ids = [st["entity_id"] for st in states if ist_energiezaehler(st)
                   and re.search(rf"(?<![\w.]){re.escape(st['entity_id'])}(?![\w])", antwort)]
            if not ids:             # nur der Name, ohne Kennung
                ids = [st["entity_id"] for st in states if ist_energiezaehler(st)
                       and str((st.get("attributes") or {}).get("friendly_name") or "").lower() in antwort.lower()
                       and (st.get("attributes") or {}).get("friendly_name")][:1]
            return ids if rolle in GRID_ROLLEN else ids[:1]
    return None


def gewuenschte_rollen(wish: str) -> list[str]:
    """Nennt der Wunsch einzelne Rollen („Einspeisung fehlt“), nur diese – sonst alle."""
    w = wish.lower()
    rollen = [r for r, pat in (("netzbezug", r"netzbezug|bezug|aus dem netz"), ("einspeisung", r"einspeis"),
                               ("solar", r"solar|\bpv\b|photovolt|erzeugung"),
                               ("batterie_laden", r"batterie|akku|speicher"), ("batterie_entladen", r"batterie|akku|speicher"))
              if re.search(pat, w)]
    return rollen or list(ROLLEN)


def einheitlich(prefs: dict | None, version: str | None) -> bool:
    """Welches Format das Energie-Dashboard hat. Neuere Home-Assistant-Versionen speichern jede Netz-Verbindung
    flach (stat_energy_from / stat_energy_to, mehrere Netz-Quellen erlaubt), ältere als eine Netz-Quelle mit
    flow_from/flow_to-Listen. Entscheidend ist, was schon gespeichert ist; ohne Netz-Quelle die Version."""
    for src in (prefs or {}).get("energy_sources") or []:
        if src.get("type") == "grid":
            if "flow_from" in src or "flow_to" in src:
                return False
            return True
    return version_tuple(version) >= (2025, 12) or version_tuple(version) == (0, 0)


def belegte_rollen(prefs: dict | None) -> dict[str, list[str] | str]:
    """Was im Energie-Dashboard schon eingetragen ist. Netzbezug/Einspeisung als Liste, sonst der erste Zähler."""
    out: dict = {}
    for src in (prefs or {}).get("energy_sources") or []:
        t = src.get("type")
        if t == "grid":
            for f in src.get("flow_from") or []:
                out.setdefault("netzbezug", []).append(f.get("stat_energy_from"))
            for f in src.get("flow_to") or []:
                out.setdefault("einspeisung", []).append(f.get("stat_energy_to"))
            if src.get("stat_energy_from"):
                out.setdefault("netzbezug", []).append(src["stat_energy_from"])
            if src.get("stat_energy_to"):
                out.setdefault("einspeisung", []).append(src["stat_energy_to"])
        elif t == "solar":
            out.setdefault("solar", src.get("stat_energy_from"))
        elif t == "battery":
            out.setdefault("batterie_entladen", src.get("stat_energy_from"))
            out.setdefault("batterie_laden", src.get("stat_energy_to"))
    return {k: ([x for x in v if x] if isinstance(v, list) else v) for k, v in out.items() if v and (not isinstance(v, list) or any(v))}


def liste(wert) -> list[str]:
    if not wert:
        return []
    return [str(x) for x in wert if x] if isinstance(wert, (list, tuple)) else [str(wert)]


def erster(wert) -> str | None:
    l = liste(wert)
    return l[0] if l else None


def _netz_neu(von: str | None = None, nach: str | None = None) -> dict:
    return {"type": "grid", "stat_energy_from": von, "stat_energy_to": nach, "stat_cost": None, "entity_energy_price": None,
            "number_energy_price": None, "stat_compensation": None, "entity_energy_price_export": None,
            "number_energy_price_export": None, "cost_adjustment_day": 0.0}


def _netz_leer(src: dict) -> bool:
    return not (src.get("stat_energy_from") or src.get("stat_energy_to") or src.get("stat_rate") or src.get("power_config"))


def _netz_eintragen(sources: list[dict], feld: str, ids: list[str]) -> None:
    """Flaches Format: jeden Zähler in eine Netz-Verbindung – zuerst in freie Plätze bestehender Verbindungen
    (z. B. Einspeisung zur Verbindung, die nur Netzbezug hat), sonst in eine neue. Jeder Zähler nur einmal."""
    benutzt = {x.get(f) for x in sources if x.get("type") == "grid" for f in ("stat_energy_from", "stat_energy_to")}
    for eid in ids:
        if eid in benutzt:
            continue
        frei = next((x for x in sources if x.get("type") == "grid" and not x.get(feld)), None)
        if frei is not None:
            frei[feld] = eid
        else:
            pos = max([i for i, x in enumerate(sources) if x.get("type") == "grid"], default=-1) + 1
            sources.insert(pos, _netz_neu(**({"von": eid} if feld == "stat_energy_from" else {"nach": eid})))
        benutzt.add(eid)


def neue_prefs(alt: dict | None, rollen: dict, flach: bool = True) -> dict:
    """Trägt die Zähler ins Energie-Dashboard ein, ohne Bestehendes zu verlieren: Unbekannte Felder und andere
    Quellen bleiben, nichts wird doppelt eingetragen, Solar und Batterie nur, wenn noch nicht da."""
    sources = [dict(s) for s in (alt or {}).get("energy_sources") or [] if isinstance(s, dict)]
    if flach:
        _netz_eintragen(sources, "stat_energy_from", liste(rollen.get("netzbezug")))
        _netz_eintragen(sources, "stat_energy_to", liste(rollen.get("einspeisung")))
    elif rollen.get("netzbezug") or rollen.get("einspeisung"):
        grid = next((s for s in sources if s.get("type") == "grid"), None)
        if grid is None:
            grid = {"type": "grid", "flow_from": [], "flow_to": [], "cost_adjustment_day": 0.0}
            sources.insert(0, grid)
        grid["flow_from"] = [dict(f) for f in grid.get("flow_from") or []]
        grid["flow_to"] = [dict(f) for f in grid.get("flow_to") or []]
        grid.setdefault("cost_adjustment_day", 0.0)
        for eid in liste(rollen.get("netzbezug")):
            if not any(f.get("stat_energy_from") == eid for f in grid["flow_from"]):
                grid["flow_from"].append({"stat_energy_from": eid, "stat_cost": None,
                                          "entity_energy_price": None, "number_energy_price": None})
        for eid in liste(rollen.get("einspeisung")):
            if not any(f.get("stat_energy_to") == eid for f in grid["flow_to"]):
                grid["flow_to"].append({"stat_energy_to": eid, "stat_compensation": None,
                                        "entity_energy_price": None, "number_energy_price": None})
    solar, laden, entladen = erster(rollen.get("solar")), erster(rollen.get("batterie_laden")), erster(rollen.get("batterie_entladen"))
    if solar and not any(s.get("type") == "solar" and s.get("stat_energy_from") == solar for s in sources):
        sources.append({"type": "solar", "stat_energy_from": solar, "config_entry_solar_forecast": None})
    if laden and entladen and not any(s.get("type") == "battery" and s.get("stat_energy_from") == entladen for s in sources):
        sources.append({"type": "battery", "stat_energy_from": entladen, "stat_energy_to": laden})
    return {"energy_sources": sources}


def ersetze_rolle(alt: dict | None, rolle: str, neu, flach: bool = True) -> dict:
    """Ersetzt bei einer falsch eingetragenen Rolle die bisherigen Zähler (z. B. „Einspeisung ist falsch“).
    Preise und Kosten-Einstellungen bleiben erhalten."""
    prefs = {"energy_sources": [dict(s) for s in (alt or {}).get("energy_sources") or [] if isinstance(s, dict)]}
    ids = liste(neu)
    if not ids:
        return prefs
    src = prefs["energy_sources"]
    if rolle in GRID_ROLLEN and flach and not any("flow_from" in s or "flow_to" in s for s in src if s.get("type") == "grid"):
        feld = "stat_energy_from" if rolle == "netzbezug" else "stat_energy_to"
        for s in src:
            if s.get("type") == "grid":
                s[feld] = None
        _netz_eintragen(src, feld, ids)
        prefs["energy_sources"] = [s for s in src if s.get("type") != "grid" or not _netz_leer(s)]
        return prefs
    for s in src:
        if s.get("type") == "grid" and rolle == "netzbezug" and s.get("flow_from"):
            vorlage = dict(s["flow_from"][0])
            s["flow_from"] = [{**vorlage, "stat_energy_from": eid, **({"stat_cost": None} if i else {})} for i, eid in enumerate(ids)]
            return prefs
        if s.get("type") == "grid" and rolle == "einspeisung" and s.get("flow_to"):
            vorlage = dict(s["flow_to"][0])
            s["flow_to"] = [{**vorlage, "stat_energy_to": eid, **({"stat_compensation": None} if i else {})} for i, eid in enumerate(ids)]
            return prefs
        if s.get("type") == "solar" and rolle == "solar":
            s["stat_energy_from"] = ids[0]
            return prefs
        if s.get("type") == "battery" and rolle in ("batterie_laden", "batterie_entladen"):
            s["stat_energy_to" if rolle == "batterie_laden" else "stat_energy_from"] = ids[0]
            return prefs
    return neue_prefs(prefs, {rolle: ids}, flach)


KORRIGIEREN = re.compile(r"falsch|vertauscht|verwechselt|ändern|aendern|korrigier|stimmt nicht|neu zuordnen|anders", re.I)


# ---------------------------------------------------------------- Regeln für die KI (gehen als Hinweise mit)
# Der Haglo-Server nimmt höchstens 3 Hinweise je Anfrage an und kürzt jeden auf 400 Zeichen. Mehr Hinweise
# lehnt er mit „Ungültige Anfrage“ ab (so in 1.1.0 passiert: jede Cloud-Anfrage scheiterte).
from backend_vertrag import MAX_HINTS as MAX_HINWEISE, MAX_HINT_LEN as MAX_HINWEIS_LAENGE  # noqa: E402


def regeln(version: str | None, haglo: bool, wish: str) -> list[str]:
    """Feste Regeln und Fakten, die jede Anfrage an die KI mitbekommt – gegen erfundene Menüpunkte und englische Anleitungen.
    Wichtigstes zuerst: Was nicht mehr in die Hinweise passt, fällt hinten weg (siehe hinweise_packen)."""
    out = ["Antworte ausschließlich auf Deutsch, ohne englische Anleitungen (z. B. hacs.xyz), mit den deutschen Bezeichnungen "
           "aus Home Assistant. Nenne nur Menüpunkte, die es sicher gibt, sonst sag ehrlich, dass du unsicher bist. "
           "Verlange keine Terminal-Befehle."]
    if FENECON.search(wish) or ENERGIE.search(wish) or re.search(r"\bpv\b|solar|speicher|batterie|wallbox|wärmepumpe", wish, re.I):
        out.append("Haglo Assist kann FENECON/OpenEMS ohne HACS anbinden (Nutzer schreibt „FENECON verbinden <IP-Adresse>“) und "
                   "das Energie-Dashboard eintragen („Energie-Dashboard einrichten“). Schlage diese Sätze vor statt Anleitungen. "
                   "Zähler nur bei eindeutigem Namen zuordnen, sonst nachfragen.")
    if re.search(r"unterwegs|fern|remote|alexa|google|apple|homekit|siri|sprach|backup|sicherung|abo\b|kündig|kuendig|kosten|"
                 r"preis|cloud|nabu|wächter|waechter|datenschutz|daten", wish, re.I):
        out.append("Nie Home Assistant Cloud empfehlen: Fernzugriff, Cloud-Backup, Alexa/Google/Apple (Matter) und Wächter "
                   "sind Karten in Haglo Assist, Abo in der Kachel Plan.")
    out.append("Die Startseite (auch die automatische mit Räumen) nie ungefragt ersetzen: Gebaut wird in „Mein Zuhause“, "
               "Startseite erst nach „als Startseite festlegen“.")
    if hat_marketplace(version):
        out.append(f"Home Assistant {version}: HACS gibt es nicht mehr. Ersatz: Einstellungen → Marketplace (nur Admins, nicht "
                   f"in der Seitenleiste; beim ersten Öffnen „Ich bin mir der Risiken bewusst und stimme zu“ bestätigen).")
    elif version:
        out.append(f"Home Assistant {version}: Der Marketplace kommt erst mit 2026.11. Statt HACS per Terminal das Update "
                   f"von Home Assistant empfehlen (als Reparaturschritt).")
    if haglo:
        out.append("Haglo-Hub: Home Assistant ist im Heimnetz unter http://homeassistant.local erreichbar, ohne Port – "
                   "niemals :8123 nennen.")
    return out


def hinweise_packen(texte: list[str], anzahl: int = MAX_HINWEISE, laenge: int = MAX_HINWEIS_LAENGE) -> list[str]:
    """Fasst Hinweise so zusammen, dass der Server sie annimmt: höchstens `anzahl` Einträge mit je höchstens `laenge`
    Zeichen. Reihenfolge = Wichtigkeit; ein Hinweis wird nie zerschnitten, was keinen Platz mehr hat, fällt weg."""
    faecher: list[str] = []
    for t in texte:
        t = " ".join(str(t or "").split())
        if not t:
            continue
        if len(t) > laenge:
            t = t[:laenge - 1].rstrip() + "…"
        for i, f in enumerate(faecher):
            if len(f) + 1 + len(t) <= laenge:
                faecher[i] = f + " " + t
                break
        else:
            if len(faecher) < anzahl:
                faecher.append(t)
    return faecher

"""Was der Haglo-Server (api.haglotech.com) annimmt – der „Vertrag“ zwischen App und Server.

Der Server lehnt Anfragen außerhalb dieser Grenzen mit HTTP 400 „Ungültige Anfrage“ ab. Das ist am 04.12.2026
passiert: 1.1.0 schickte bis zu 7 Hinweise, der Server nimmt höchstens 3 – jede Cloud-Anfrage auf allen Hubs
scheiterte. Deshalb geht jede Anfrage an /v1/generate vor dem Senden durch `pruefen`/`einhalten`.

Neue Felder oder Grenzen hier eintragen, sobald sie am Server gemessen sind (Ablauf: haglo-assist/RELEASE.md)."""

MAX_HINTS = 3               # mehr → 400 „Ungültige Anfrage“ (gemessen am Dev-Hub, 04.12.2026)
MAX_HINT_LEN = 400          # längere Hinweise kürzt der Server selbst


def pruefen(path: str, body: dict | None) -> list[str]:
    """Verstöße einer Anfrage gegen den Vertrag, als lesbare Sätze. Leere Liste = in Ordnung."""
    if path != "/v1/generate" or not isinstance(body, dict):
        return []
    out = []
    hints = body.get("hints")
    if hints is not None:
        if not isinstance(hints, list) or not all(isinstance(h, str) for h in hints):
            out.append("hints muss eine Liste von Texten sein")
        else:
            if len(hints) > MAX_HINTS:
                out.append(f"{len(hints)} Hinweise, der Server nimmt höchstens {MAX_HINTS}")
            if any(len(h) > MAX_HINT_LEN for h in hints):
                out.append(f"Hinweis länger als {MAX_HINT_LEN} Zeichen")
    if not str(body.get("wish") or "").strip():
        out.append("wish fehlt")
    return out


def einhalten(path: str, body: dict | None) -> dict | None:
    """Letzte Sicherung vor dem Senden: bringt die Anfrage in die Grenzen, statt sie scheitern zu lassen."""
    if path != "/v1/generate" or not isinstance(body, dict) or not pruefen(path, body):
        return body
    import fachwissen as fw
    hints = body.get("hints")
    if isinstance(hints, list):
        body = {**body, "hints": fw.hinweise_packen([str(h) for h in hints], MAX_HINTS, MAX_HINT_LEN)}
    return body

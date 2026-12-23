"""Energie-Fragen beantwortet Home Assistant selbst, nicht das Modell.

Zahlen wie „heute verbraucht“ stehen nicht in der Geräteliste; ein kleines Modell erfindet sie sonst.
Darum: Frage erkennen, Werte aus dem Energie-Dashboard (Statistik) holen, Satz bauen. Fehlt das
Dashboard, sagt die Antwort das.
"""

from __future__ import annotations

import re
from datetime import datetime, timedelta
from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util

_ASK = re.compile(r"\b(wie ?viel|wieviel|was|how much)\b", re.I)
_ENERGY = re.compile(r"(energie|strom|kwh|kilowatt|verbrauch|verbraucht|benötigt|gebraucht|bezogen|eingespeist|"
                     r"erzeugt|solar|pv|energy|electricity|consum)", re.I)
_SWITCH = re.compile(r"\b(mach|schalt|stell|dreh|setz|turn|switch|set)\w*", re.I)


def is_energy_question(text: str) -> bool:
    return bool(_ENERGY.search(text) and (_ASK.search(text) or text.strip().endswith("?"))
                and not _SWITCH.search(text))


def _period(text: str) -> tuple[datetime, datetime, str, str]:
    now = dt_util.now()
    day = dt_util.start_of_local_day(now)
    t = text.lower()
    if "gestern" in t or "yesterday" in t:
        return day - timedelta(days=1), day, "gestern", "yesterday"
    if "woche" in t or "week" in t:
        start = day - timedelta(days=day.weekday())
        return start, now, "diese Woche", "this week"
    if "monat" in t or "month" in t:
        return day.replace(day=1), now, "diesen Monat", "this month"
    if "jahr" in t or "year" in t:
        return day.replace(month=1, day=1), now, "dieses Jahr", "this year"
    return day, now, "heute bisher", "so far today"


def _ids(src: dict[str, Any], key_from: str, flow: str) -> list[str]:
    """Statistik-IDs einer Quelle, alte (flow_from=[…]) und neue Form (stat_energy_from direkt)."""
    out = []
    if src.get(key_from):
        out.append(src[key_from])
    for f in src.get(flow) or []:
        if f.get(key_from):
            out.append(f[key_from])
    return out


async def _change(hass: HomeAssistant, sid: str, start: datetime, end: datetime) -> float | None:
    from homeassistant.components.recorder import get_instance
    from homeassistant.components.recorder.statistics import statistic_during_period
    res = await get_instance(hass).async_add_executor_job(
        statistic_during_period, hass, start, end, sid, {"change"}, {"energy": "kWh"})
    val = res.get("change")
    return None if val is None else float(val)


async def answer(hass: HomeAssistant, text: str, lang: str) -> dict[str, Any] | None:
    """Antwort auf eine Energie-Frage oder None (dann geht der Satz normal an Frija)."""
    if not is_energy_question(text):
        return None
    de = lang == "de"
    try:
        from homeassistant.components.energy.data import async_get_manager
        prefs = (await async_get_manager(hass)).data
    except Exception:  # noqa: BLE001
        prefs = None
    if not prefs or not prefs.get("energy_sources"):
        return {"speech": "Dazu habe ich keine Zahlen. Das Energie-Dashboard ist in Home Assistant nicht eingerichtet."
                if de else "I have no numbers for that. The energy dashboard is not set up.", "facts": {}}
    start, end, label_de, label_en = _period(text)
    sums = {"grid_in": 0.0, "grid_out": 0.0, "solar": 0.0, "bat_out": 0.0, "bat_in": 0.0}
    seen = False
    for src in prefs["energy_sources"]:
        typ = src.get("type")
        pairs = []
        if typ == "grid":
            pairs = [("grid_in", i) for i in _ids(src, "stat_energy_from", "flow_from")] + \
                    [("grid_out", i) for i in _ids(src, "stat_energy_to", "flow_to")]
        elif typ == "solar":
            pairs = [("solar", i) for i in _ids(src, "stat_energy_from", "")]
        elif typ == "battery":
            pairs = [("bat_out", i) for i in _ids(src, "stat_energy_from", "")] + \
                    [("bat_in", i) for i in _ids(src, "stat_energy_to", "")]
        for key, sid in pairs:
            val = await _change(hass, sid, start, end)
            if val is not None:
                seen = True
                sums[key] += val
    if not seen:
        return {"speech": f"Für {label_de} liegen noch keine Energiewerte vor." if de
                else f"There are no energy numbers for {label_en} yet.", "facts": sums}
    used = sums["grid_in"] - sums["grid_out"] + sums["solar"] + sums["bat_out"] - sums["bat_in"]

    def kwh(v: float) -> str:
        s = f"{v:.1f}"
        return (s.replace(".", ",") if de else s) + " kWh"

    t = text.lower()
    if de:
        if "eingespeist" in t:
            speech = f"Eingespeist habt ihr {label_de} {kwh(sums['grid_out'])}."
        elif any(w in t for w in ("erzeugt", "solar", "pv")):
            speech = f"Die Solaranlage hat {label_de} {kwh(sums['solar'])} erzeugt."
        else:
            speech = f"Verbraucht habt ihr {label_de} {kwh(used)}, davon {kwh(sums['grid_in'])} aus dem Netz."
            if sums["solar"] > 0.05:
                speech = speech[:-1] + f" und {kwh(sums['solar'])} von der Solaranlage."
    else:
        speech = f"You used {kwh(used)} {label_en}, {kwh(sums['grid_in'])} of it from the grid."
    return {"speech": speech, "facts": {k: round(v, 3) for k, v in sums.items()} | {"used": round(used, 3)}}

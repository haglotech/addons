// Pflicht-Check vor jedem Ausrollen von Haglo Assist (siehe RELEASE.md).
// Läuft im Browser auf dem Test-Hub (Home Assistant geöffnet, als Admin angemeldet), z. B. in der Konsole.
// Schickt echte Anfragen über das Add-on „Haglo Assist Dev“ an den Haglo-Server – mit Wünschen, die möglichst
// viele Hinweise auslösen – und meldet BESTANDEN nur, wenn jede Anfrage durchgeht. Es werden nur Fragen gestellt,
// am Hub wird nichts verändert; der Modus der App wird danach zurückgestellt.
(async () => {
  const hass = document.querySelector("home-assistant").hass;
  const info = await hass.callWS({ type: "supervisor/api", endpoint: "/addons/local_haglo-assist-dev/info", method: "get" });
  const base = info.ingress_url;
  const post = async (p, b) => { const r = await fetch(base + p, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(b) });
    return { status: r.status, data: await r.json().catch(() => ({})) }; };
  const before = (await (await fetch(base + "api/status")).json()).prefs?.mode || "auto";
  const wishes = [
    "Wie viel Strom liefert die PV-Anlage gerade und wie voll ist der Speicher? Antworte in einem Satz.",
    "Was ist unter 192.168.178.48 und 192.168.178.50 erreichbar? Antworte kurz, ändere nichts.",
    "Welche Dashboards habe ich? Nur aufzählen, nichts ändern.",
  ];
  const results = [];
  try {
    await post("api/prefs", { mode: "cloud" });
    for (const wish of wishes) {
      const r = await post("api/generate", { wish, dialog: [] });
      const ok = r.status === 200 && r.data.ok && !r.data.local;
      results.push({ ok, status: r.status, wish: wish.slice(0, 40), antwort: String(r.data.answer || r.data.error || Object.keys(r.data)).slice(0, 80) });
    }
  } finally {
    await post("api/prefs", { mode: before });
  }
  const passed = results.every((r) => r.ok);
  return JSON.stringify({ ergebnis: passed ? "BESTANDEN" : "DURCHGEFALLEN", version: info.version, results }, null, 1);
})();

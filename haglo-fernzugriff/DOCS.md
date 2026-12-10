# Haglo Fernzugriff

Erreiche dein Home Assistant von unterwegs unter einer festen Adresse wie
`https://ab3cd4ef5g.home.haglotech.com` – ohne Portfreigabe am Router, ohne VPN.
Die Server stehen in Deutschland. Angemeldet wirst du wie zu Hause mit deinem Home-Assistant-Benutzer.

## Einschalten

1. Unter **Konfiguration** „einverstanden“ einschalten (Zustimmung zu den
   [Nutzungsbedingungen](https://haglotech.com/pages/haglo-assist-bedingungen) und der
   [Datenschutzerklärung](https://haglotech.com/pages/haglo-assist-datenschutz)).
2. App starten. Die Adresse erscheint als Hinweis in Home Assistant und im Protokoll.
3. In der Home-Assistant-App am Handy die Adresse als „Externe URL“ eintragen.

Enthalten in **Assist PRO** (6,99 € im Monat). Auf Haglo-Geräten zählt das Abo von Haglo Assist auf demselben Gerät.

## Backup in der Haglo Cloud

Mit Assist PRO legt die App zusätzlich die Integration **Haglo Cloud** an. Danach Home Assistant einmal neu
starten: Unter **Einstellungen → System → Backups** erscheint „Haglo Cloud“ als Speicherort. Home Assistant
verschlüsselt jedes Backup selbst, bevor es den Hub verlässt; gespeichert wird in einem Rechenzentrum in der EU.
Aufbewahrt werden die letzten 3 Stände, zusammen höchstens 5 GB.

## Was übertragen wird

Seriennummer und MAC-Adresse des Geräts (um es als Haglo-Gerät zu erkennen) und eine zufällige Kennung.
Der Verkehr zwischen Handy und Home Assistant läuft verschlüsselt über den Haglo-Server; er wird dort
weder gespeichert noch ausgewertet.

**Tipp:** Schalte in deinem Home-Assistant-Profil die Zwei-Faktor-Anmeldung ein.

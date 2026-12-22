# Änderungen

## Nächste Version

- Energiefluss-Karte: Lädt der Speicher, während Strom aus dem Netz kommt, zeigt sie jetzt richtig, dass die Sonne den Speicher lädt und das Netz das Haus versorgt (vorher: „Sonne deckt das Haus, Speicher lädt aus dem Netz“)
- Verlauf in der Energiefluss-Karte mit Skala und Werten: Antippen zeigt Uhrzeit und Wert, der Speicher zeigt seinen Ladestand, Netz und Speicher nennen Bezug/Einspeisung bzw. Laden/Entladen. Linie und Tageswerte reichen immer bis jetzt, auch wenn der gespeicherte Verlauf hinterherhinkt
- Energiefluss-Karte genauer: Speist der Speicher ins Netz ein, ist das jetzt zu sehen. Liefern Sonne und Speicher gemeinsam, nennt der Satz beide. Ein nachlaufender Haus-Sensor zeigt keinen Netzbezug mehr, während eingespeist wird. Die Flussanimation springt bei neuen Messwerten nicht mehr

## 1.2.5

- Aufgeräumt auf dem Handy: Kopfzeile, Fenster und Knöpfe passen jetzt auf jedes Display, auch im dunklen Design. Der wichtigste Knopf bleibt beim Scrollen sichtbar, und Fenster schließen sich mit dem Kreuz, einem Tipp daneben oder der Esc-Taste
- „Jetzt aktualisieren“ und „Nach Updates suchen“ funktionieren wieder. Home Assistant lehnt den bisherigen Weg inzwischen ab, die Anzeige wartete dann 15 Minuten, ohne dass etwas passierte. Klappt ein Update nicht, steht der Grund jetzt sofort da
- „Zuletzt gesichert“ zählt nur noch ganze Sicherungen. Die kleine Sicherung, die Home Assistant vor dem automatischen Update einer App anlegt, zählte mit. Stellst du so eine wieder her, geht jetzt genau diese App zurück statt einer Fehlermeldung
- Updates bleiben dran, bis sie wirklich fertig sind. Firmware von Thermostaten und Lampen läuft per Funk und dauert je Gerät etwa eine halbe Stunde. Bisher stand nach ein paar Sekunden „nicht installiert“ da, obwohl die Übertragung lief. Jetzt siehst du die Prozent, und Firmware kommt ganz zuletzt, damit kein Neustart sie abbricht
- Läuft gerade eine Sicherung, warten Updates darauf, statt mit „Backup manager busy“ zu scheitern. Startet Home Assistant oder der ganze Hub dabei neu, geht es danach von selbst weiter
- Updates aus dem Marketplace gehen jetzt. Home Assistant erlaubt sie nur angemeldeten Benutzern, Haglo Assist ruft sie darum unter deinem Benutzer auf. Braucht eine neue Fassung einen Neustart, steht der Knopf gleich darunter
- Klappt ein Update nicht, steht der Grund auf Deutsch da und was du tun kannst. „Noch einmal versuchen“ nimmt nur, was offen ist. Gleiche Namen sind unterscheidbar (Heizung Bad, Heizung Büro), und Beispiel-Einträge der Demo-Integration tauchen nicht mehr auf
- Reparaturen: Jeder Punkt lässt sich ausblenden, auch Integrationen und Meldungen von Home Assistant. Bei Integrationen steht, warum sie nicht starten und was hilft (z. B. „Unter 192.168.0.20 antwortet kein Gerät“), dazu „Neu laden“, „Öffnen“ und „Entfernen“. Neu laden geht auch, während Updates laufen
- „Einmal neu starten“ steht nur noch in der Übersicht, wenn die Haglo Cloud wirklich noch nicht läuft. Bringt ein Update nur eine neue Fassung mit, reicht der nächste Neustart, und das steht unter Backups
- Wenig Speicher auf dem Hub: Du siehst, wie viel die Sicherungen belegen, und kommst mit einem Tipp dorthin. Unter Backups stehen jetzt auch ältere Sicherungen zum Löschen. Ist genug Platz da, verschwindet die Meldung sofort
- Reparaturen: Ein Tipp auf den Namen öffnet das Gerät in Home Assistant. Was absichtlich aus ist (z. B. die Lichterkette im Sommer), blendest du aus. Dann zählt es weder in der Übersicht noch beim Wächter, und du kannst es jederzeit wieder anzeigen
- Automationen, die Haglo Assist gebaut hat, schaltest du direkt in der Liste ein und aus oder öffnest sie zum Bearbeiten
- Updates: Firmware deiner Geräte steht getrennt von den Apps, mit „Alle auswählen“ und „Keine auswählen“ und einem Link zu den Neuerungen. Updates, die Home Assistant nicht selbst einspielen kann, stehen extra
- Backups: Hast du in Home Assistant eigene Tage oder „21 Tage lang behalten“ eingestellt, bleibt das beim Speichern erhalten. Bisher stellte Haglo Assist es auf täglich um
- Braucht Home Assistant einen Neustart, startest du ihn direkt aus der Übersicht. Vorher wird die Konfiguration geprüft, bei Fehlern startet nichts neu
- Rückfragen, Löschen und Kopieren gehen jetzt auch in der Home-Assistant-App und unter http://homeassistant.local. Bisher passierte dort bei manchen Knöpfen einfach nichts
- Längere Wünsche siehst du beim Tippen ganz: Das Eingabefeld wächst mit, Umschalt und Eingabe macht eine neue Zeile. Klappt etwas nicht, schickt „Noch einmal versuchen“ denselben Wunsch noch einmal
- Ist der Haglo-Server oder Home Assistant kurz nicht erreichbar, steht das jetzt da. Bisher erschien „Kostenlos starten“, obwohl du längst zugestimmt hast, oder „Alles in Ordnung“ ohne echte Prüfung. Startet Home Assistant gerade, sagt die Übersicht das und lädt sich danach selbst neu
- Meldungen von Home Assistant stehen immer mit deutschem Titel da, Fehler ohne englische Kürzel davor. Schritte im Verlauf sind auf Deutsch („auf 22 °C gestellt“ statt „set temperature“)
- Dashboards bauen klappt auch mit älteren Fassungen von Home Assistant. Bisher erschien dort „Unknown command“, obwohl die Seite schon gespeichert war
- Hat die automatische Sicherung nicht geklappt, steht „Jetzt sichern“ direkt bei der Meldung. Der Wächter zählt nur noch, was gerade wirklich offen ist
- Cloud-Sicherung: Reißt die Internetverbindung beim Hochladen kurz ab, versucht es der Hub von selbst noch bis zu zweimal. Bisher gab er sofort auf, und die Sicherung blieb nur auf dem Hub. Gilt ab dem nächsten Neustart von Home Assistant
- Nach dem Neustart verschwindet „Einmal neu starten“ gleich statt erst nach einer halben Stunde
- Neuigkeiten und Hinweise öffnen sich höchstens einmal je Besuch von selbst und nie, während du gerade etwas tust. Aufgeklappte Einstellungen und Häkchen bleiben stehen, wenn sich die Anzeige aktualisiert

## 1.2.4

- Neue Nutzungsbedingungen: Wer früher schon zugestimmt hat, sieht jetzt den Hinweis mit „Zustimmen“ (oder „Später“). Bisher fehlte er, und Cloud-Backup sowie Fernzugriff liefen bei diesen Hubs ins Leere („automatische Sicherung fehlgeschlagen“). Chat und KI laufen auch ohne neue Zustimmung weiter; die Fehlermeldung der Sicherung sagt jetzt, wo man zustimmt
- Updates einspielen ohne Umweg über den Chat: „Einspielen“ zeigt alle offenen Updates mit Häkchen, dann laufen sie direkt am Hub nacheinander, Home Assistant selbst zuletzt. Ohne Obergrenze, mit Stand je Zeile, und es läuft weiter, auch wenn du die Seite schließt
- Integrationen, die nicht starten, lädst du unter Reparaturen mit einem Tipp neu („Neu laden“ bzw. „Alle neu laden“). Erst wenn das nicht hilft, sucht Haglo Assist im Chat nach der Ursache
- Neu im ⋯-Menü: „Nach Updates suchen“. Ist eine neue Version von Haglo Assist da, aktualisiert „Jetzt aktualisieren“ die App direkt (mit Sicherung vorher), statt nur die App-Seite in Home Assistant zu öffnen
- Statt „Das hat nicht geklappt: Ungültige Antwort“ steht jetzt da, was los ist: Haglo Assist startet gerade neu (z. B. nach einem Update), es dauert länger, oder die Anmeldung ist abgelaufen. Kam die Anfrage wegen eines Neustarts gar nicht an, schickt Haglo Assist sie nach dem Neustart einmal selbst noch einmal
- Der Wächter prüft jetzt wirklich jede Nacht. Hing das Neuladen einer Integration (z. B. ein Repeater, der nicht antwortet), brach die ganze Prüfung ab, die Karte blieb auf „Passt ab heute Nacht auf“ und alle 10 Minuten startete ein neuer Versuch. Jetzt scheitert nur dieser eine Punkt, und nach drei Fehlversuchen ist für die Nacht Ruhe
- Backups: Kommen die Sicherungen nicht mehr in der Haglo Cloud an, siehst du das jetzt oben in der Übersicht mit einem Knopf zum neu Hochladen. „Zuletzt gesichert“ zählt nur noch ganze Sicherungen, nicht die kleinen Sicherungen vor einem App-Update
- „Jetzt sichern“ nutzt die Einstellungen der automatischen Sicherung. Damit gilt auch dieselbe Aufbewahrung, und Sicherungen von Hand sammeln sich nicht mehr, bis der Speicher voll ist
- Reparaturen: Meldungen von Home Assistant stehen in Klartext da (z. B. „Wenig freier Speicherplatz auf dem Hub“). Dienste wie die Unwetterwarnungen und Handys zählen nicht mehr als „nicht erreichbare Geräte“, und nichts wird doppelt gezählt
- Ruhigeres Protokoll: kein „[Backup] bereit“ mehr alle 30 Minuten, Fehler mit Grund, und die harmlosen roten Zeilen „work connection pool is full“ vom Fernzugriff sind weg
- Der Haglo-Server sieht jetzt die richtige Version der App (bis 1.2.3 meldete jede App „1.2.0“)

## 1.2.3

- Behoben: Der Fernzugriff ging immer nur bei einem Hub gleichzeitig. Alle anderen sahen „The page you requested was not found“. Jeder Hub hat jetzt einen eigenen Tunnel

## 1.2.2

- „Brauche ich Nabu Casa?“ beantwortet Haglo Assist jetzt selbst: was es davon schon mitbringt (Fernzugriff, Cloud-Backup, Sprachsteuerung)
- „Wann ist Strom heute am günstigsten?“ nennt jetzt die günstigste Stunde aus deinem dynamischen Tarif (heute und, wenn schon bekannt, morgen), direkt auf deinem Gerät
- „Wie voll ist mein Speicher?“ klappt auch, wenn der Speicher zwei Ladestand-Werte meldet, und verwechselt ihn nicht mehr mit den Batterien der Heizungsthermostate
- Reparaturen: Schlägt das Neuladen einer Integration fehl, werden die übrigen Punkte trotzdem erledigt (vorher brach alles beim ersten Fehler ab)
- Reparaturen zeigen im Verlauf nur noch, was du angetippt hast („Repariere: …“), ohne interne Kennungen. Bei bekannten Ursachen steht statt der englischen Meldung von Home Assistant, was du tun kannst. Die Fehlermeldung erscheint nicht mehr doppelt

## 1.2.1

- Haglo Assist kennt sich jetzt selbst: Fragen wie „Wie bekomme ich meine Lampen in Alexa?“, „Wie komme ich von unterwegs drauf?“, „Was kostet PRO und wie kündige ich?“, „Wo liegen meine Backups?“, „Welche Daten schickst du?“ oder „Was ist der Wächter?“ beantwortet es direkt auf deinem Gerät, mit deinem echten Stand und einem Knopf, der die passende Karte öffnet. Kostet kein Kontingent
- Behoben: Bei solchen Fragen hat die Cloud-KI auf Home Assistant Cloud verwiesen, ein fremdes Abo. Das passiert nicht mehr
- „Wie voll ist mein Speicher?“ nennt jetzt den Ladestand in Prozent statt der Leistung. Fragen wie „Reicht er bis morgen früh?“ gehen an die Cloud, weil sie Nachdenken brauchen
- Blinkt oder leuchtet etwas am Haglo-Hub, erklärt Haglo Assist, was normal ist und was du tun kannst

## 1.2.0

- Neu: Haglo Assist ist jetzt eine eigene App mit Übersicht und Karten für Fernzugriff, Backups, Sprache, Updates, Reparaturen, Wächter und Abo. Der Chat ist ein Teil davon
- Neu in Assist PRO: Fernzugriff. Dein Home Assistant ist unterwegs unter einer eigenen Adresse erreichbar (ID.home.haglotech.com), verschlüsselt über unseren Server in Deutschland. Ein- und ausschalten in der Karte Fernzugriff
- Neu: Cloud-Backup. Deine Sicherungen landen auf Wunsch zusätzlich verschlüsselt in der Cloud (EU). Lite 1 GB, PRO 10 GB, MAX 25 GB. Wird der Platz knapp, fällt die älteste Sicherung weg. Das Cloud-Backup schaltest du selbst ein, es geht nie von allein an. Nach dem Ende eines Plans bleiben die Sicherungen 30 Tage zum Herunterladen
- Neu in Assist PRO: der Wächter. Er schaut nachts nach deinem System, startet hängende Integrationen neu und meldet nur, was neu ist. Auf Wunsch kommt eine Push-Nachricht bei Wasser-, Rauch-, Gas- oder CO-Alarm. App-Updates laufen sicher: Vorher wird gesichert, und geht danach etwas kaputt, wird automatisch zurückgesetzt
- Reparaturen und „Prüfe mein System“ zeigen jetzt dieselbe Liste. Jeder Punkt hat einen eigenen Knopf „Beheben“
- „Neu laden“ meldet nur noch Erfolg, wenn die Integration danach wirklich läuft. Sonst steht da ehrlich, was fehlt und was du tun kannst
- Wetter: „Wie wird das Wetter morgen?“ beantwortet Haglo Assist direkt auf deinem Gerät
- Größenangaben bei Backups wie in Home Assistant
- Behoben: Nach einem Neustart konnte die Sprachsteuerung (Matter) in einer Startschleife hängen bleiben
- Behoben: Bereits installierte Updates wurden noch einmal angeboten, und manche Fehler hießen nur „Unbekannter Fehler“

## 1.1.2

- Mehr Sicherheit: Jede Anfrage an den Haglo-Server wird vor dem Senden gegen dessen Grenzen geprüft und notfalls angepasst. Ein Fehler wie in 1.1.0 („Ungültige Anfrage“ bei jeder Cloud-Anfrage) kann so nicht mehr bei dir ankommen

## 1.1.1

- Behoben: Seit 1.1.0 kam bei jeder Anfrage an die Cloud „Das hat nicht geklappt: Ungültige Anfrage.“ Haglo Assist schickte mehr Hinweise mit, als der Haglo-Server annimmt. Jetzt werden sie passend zusammengefasst – Cloud-Anfragen klappen wieder
- Neu: „Ich habe die Übersicht gelöscht, bitte wieder hinzufügen“ holt den zuletzt gesicherten Stand selbst zurück – das ganze Dashboard, oder nur die fehlenden Reiter, wenn das Dashboard noch da ist. Das läuft auf deinem Gerät, kostet kein Kontingent und lässt sich rückgängig machen
- Haglo Assist merkt sich jetzt auch den Stand nach jeder Änderung, damit beim Wiederherstellen nichts von deiner letzten Änderung fehlt

## 1.1.0

- Neu: FENECON- und OpenEMS-Speicher ohne HACS einbinden. Schreib „FENECON verbinden“ und die IP-Adresse – Haglo Assist prüft die eingebaute Schnittstelle des Speichers (REST/JSON-Lesezugriff), zeigt Ladestand, PV und Netz zur Kontrolle, legt nach deiner Bestätigung eine eigene Datei an (packages/haglo_fenecon.yaml), startet Home Assistant neu und trägt danach das Energie-Dashboard ein. Am Speicher wird nichts verändert
- Neu: „Energie-Dashboard einrichten“ trägt Netzbezug, Einspeisung, Solar und Batterie selbst ein. Sind mehrere Zähler möglich (z. B. die Phasen eines Shelly), fragt Haglo Assist nach und zeigt den aktuellen Zählerstand – damit nichts verwechselt wird. Bereits Eingetragenes bleibt; „… ist falsch“ ersetzt gezielt einen Zähler
- HACS: Seit Home Assistant 2026.11 ist HACS als Marketplace eingebaut. Haglo Assist sagt dir genau, wo er ist (Einstellungen → Marketplace, nur für Administratoren), statt eine englische Anleitung oder Terminal-Befehle zu schicken. Auf älteren Versionen bietet es das Update von Home Assistant an
- Deine Startseite bleibt deine: Die automatische Übersicht mit den Räumen wird nicht mehr ersetzt, und Haglo Assist stellt die Startseite nicht mehr ungefragt um. Gebaut wird in „Mein Zuhause“ – „Mein Zuhause als Startseite festlegen“ macht es zur Startseite, „alte Startseite zurück“ holt die vorherige wieder
- Antworten nur auf Deutsch, ohne erfundene Menüpunkte; auf Haglo-Geräten immer die Adresse http://homeassistant.local (ohne Port)
- Diese Aufgaben laufen komplett auf deinem Gerät: Es werden keine Daten an den Haglo-Server geschickt, und es kostet kein Kontingent

## 1.0.0

- Haglo Assist ist fertig: Version 1.0 – keine Beta mehr
- Neu: MANGFALL-Karten sind mit dabei – sechsundzwanzig Dashboard-Karten in einem Design: Energiefluss (PV, Speicher, Netz), Energieverlauf (Tag, Woche, Monat, Jahr), Zisterne und Tank in sechs Formen, Raumklima, Batterien, Türen und Fenster, Mähroboter, Saugroboter, Müllabfuhr, Wetter, Anwesenheit, Lichter, dynamischer Strompreis, E-Auto, Heizung, Wasserwaage für FLAT, Haus auf einen Blick mit Begrüßung und Hinweisen, Rollläden, Sicherheit mit Alarmanlage, Schlössern und Meldern, Kameras, Musik, Schnellaktionen, Verbraucher mit „Waschmaschine fertig“, Luftqualität, Termine und Haus-Check. Jede Zahl lässt sich antippen und zeigt ihren Verlauf direkt in der Karte. Haglo Assist richtet sie selbst ein, ohne HACS, hell und dunkel
- Haglo Assist nimmt diese Karten bevorzugt, wenn sie zu deinem Wunsch und deinen Geräten passen – sonst wie bisher die Karten von Home Assistant
- Hast du die MANGFALL-Karten schon selbst installiert, bleibt deine Installation unverändert
- Gab es den Ordner www in deiner Konfiguration noch nicht, erscheinen die Karten nach einem Neustart von Home Assistant

## 0.27.5

- Neu: Zusatzkarten aus HACS im Dashboard. Ist eine Karte auf deinem Home Assistant installiert, baut Haglo Assist sie ein – zum Beispiel ein Energiefluss-Diagramm mit der Power Flow Card Plus (PV, Netz, Batterie, Haus und einzelne Verbraucher wie die Wärmepumpe), dazu mini-graph-card und apexcharts-card
- Fehlt die gewünschte Karte noch, erklärt Haglo Assist die Installation Schritt für Schritt und baut sie danach ein
- Ohne Zusatzkarte: Ist das Energie-Dashboard eingerichtet, gibt es die eingebaute Energiefluss-Karte von Home Assistant als Alternative
- „Lösche alle Benachrichtigungen“ räumt die Benachrichtigungen in Home Assistant auf

## 0.27.4

- Geräte werden nie doppelt eingebunden: Steht ein Gerät schon in der Konfiguration oder ist es über eine Integration eingerichtet, legt Haglo Assist nichts an und sagt dir, wo es bereits steht.

## 0.27.3

- Neu: Geräte ohne eigene Integration einbinden, z. B. Stromzähler-Leseköpfe wie den everHome EcoTracker. Haglo Assist fragt das Gerät nach deiner Zustimmung einmal im Heimnetz ab, legt eine eigene Datei an (packages/haglo_….yaml), prüft die Konfiguration und startet Home Assistant neu. Bei Fehlern wird alles zurückgenommen, und über „Rückgängig“ verschwindet die Datei wieder.

## 0.27.2

- Behoben: Seit 0.27.0 reagierte die App nicht mehr auf Eingaben (Fehler in der Oberfläche)

## 0.27.1

- Behoben: Bei bereits eingerichtetem Home Assistant wurde die Ersteinrichtung der App bei jedem Start wiederholt
- Protokoll aufgeräumt (keine Warnungen mehr bei jedem Befehl)

## 0.27.0

- Drei Stufen unter dem Eingabefeld: **Auto** (erst direkt auf dem Hub, sonst Cloud), **Lokal** (nie Cloud) und **Cloud** –
  ob die Cloud-KI schnell oder gründlich arbeitet, wählt Haglo Assist selbst
- Viel mehr direkt auf dem Hub, sofort und ohne Kontingent: Schalten (auch mehrere Geräte in einem Satz), Statusfragen
  („Ist der Schreibtisch an?“), Messwerte („Was zieht der Speicher?“), heller/dunkler, wärmer/kälter, Farben, Musik,
  Saugroboter, Rollläden im Raum
- Timer direkt auf dem Hub: „in 10 Minuten Licht aus“, „Schreibtisch für 5 Minuten an“, „um 8 Uhr Kaffeemaschine an“,
  „morgen früh um 7 …“ – lassen sich rückgängig machen und überstehen einen Neustart
- Einfache Automationen und Dashboards direkt auf dem Hub: „jeden Abend um halb 8 Rollläden runter“, „bei Sonnenuntergang
  Licht an“, „wenn im Flur Bewegung ist, Licht an“, „Dashboard für die Küche“ – Automationen erst nach „Ja“
- Sicherheit: Wünsche mit Zeitangabe oder Bedingung, verneinte Befehle („nicht ausschalten“) sowie Umbenennen, Löschen und
  Einrichten schalten nie sofort etwas
- Cloud-Limit erreicht? Alles, was direkt auf dem Hub läuft, geht trotzdem weiter
- Neu: Haglo Assist als Assistent in Home Assistant – unter Einstellungen → Sprachassistenten als Konversationsagent wählbar
  (Sprache, Companion-App). Die App legt dafür die Integration „Haglo Assist“ an; nach einem Neustart von Home Assistant
  richtet sie sich selbst ein. Rückfragen beantwortet man mit „Ja“ oder „Nein“
- Neue Version verfügbar? Die App zeigt die Neuerungen und führt mit einem Tipp zur Aktualisierung
- Neue Nutzungsbedingungen oder Datenschutzerklärung: Die App fragt beim Öffnen nach der Zustimmung
- Oberfläche aufgeräumt: Versionen im Menü „⋯“ oben rechts, Vorschlagsknöpfe entfernt, kurze Hinweise

## 0.26.2

- Voreinstellung ist jetzt „Schnell“; „Präzise“ denkt gründlicher nach, verbraucht etwas mehr und dauert etwas länger

## 0.26.1

- Handy: Die Zeile unter dem Eingabefeld passt wieder in die Breite (Verlauf, Automationen und Versionen als Symbole)

## 0.26.0

- Neu: Schalter „Schnell“ / „Präzise“ unter dem Eingabefeld. Schnell antwortet zügig und verbraucht wenig, Präzise denkt gründlicher
  (Voreinstellung)
- Mehr Kontingent in allen Plänen

## 0.25.0

- Neu: Haglo Assist legt auf Wunsch ein eigenes Dashboard mit Eintrag in der Seitenleiste an („eigener Reiter in der Seitenleiste nur mit Schaltern“) – „Rückgängig“ löscht es wieder
- Behoben: Eine neue Ansicht auf der Startseite wurde als „Reiter in der Seitenleiste“ bezeichnet

## 0.24.0

- Neu: Haglo Assist spielt Updates ein („mach alle Updates“) – nach deiner Bestätigung, wo möglich mit Sicherung vorher,
  im Hintergrund nacheinander; Home Assistant selbst und Haglo Assist kommen zuletzt, weil danach neu gestartet wird

## 0.23.7

- Die kleine Zeile nach einer Zustimmung zeigt richtig an, ob einmal oder immer erlaubt wurde

## 0.23.6

- Erteilte Zustimmungen schrumpfen im Gespräch zu einer kleinen Zeile („✓ Konfigurationsdateien – erlaubt“) statt als große Karte stehen zu bleiben

## 0.23.5

- Klappt eine Reparatur nicht, bietet Haglo Assist die anderen Wege direkt als Knopf an (z. B. „Stattdessen: Entfernen“ oder „Hinweis ausblenden“)

## 0.23.4

- Fehlt der App noch der Zugriff auf die Konfigurationsdateien, erklärt Haglo Assist, wie man ihn per Update bekommt

## 0.23.3

- Beim Bestätigen einer Reparatur, Einstellung oder Aktion zeigt der Knopf sofort „Wird repariert …“ bzw. „Wird gespeichert …“
- Dauert eine Reparatur länger als 90 Sekunden (z. B. weil ein Netzwerkspeicher nicht antwortet), sagt die App das, statt still zu warten

## 0.23.2

- Reparaturen sind verständlich beschriftet („Netzwerkspeicher-Gerät ausgefallen beheben: Neu laden“) statt mit technischen Namen
- Links in Erklärungen erscheinen als Knöpfe statt als Text in eckigen Klammern
- Klappt eine Reparatur nicht (z. B. weil das NAS weiter nicht erreichbar ist), sagt die App das deutlich und warum

## 0.23.1

- Behoben: Folgte auf die Systemmeldungen ein Reparaturvorschlag, brach die App mit „'config'“ ab
- Behoben: Bei manchen Integrationen brach das Lesen der Einstellungen ab
- Während Home Assistant neu startet, erscheint jetzt ein verständlicher Hinweis statt einer technischen Meldung
- Haglo Assist fragt bei sehr offenen Wünschen („mach was Schönes“) erst nach und öffnet Türschlösser per Aufschließen

## 0.23.0

- Neu: Haglo Assist erledigt Reparaturen selbst – nach deiner Bestätigung: Hinweise ausblenden, die eingebaute Reparatur
  von Home Assistant ausführen (z. B. Netzwerkspeicher neu verbinden oder entfernen) und Einträge in der configuration.yaml
  anpassen oder entfernen. Vor jeder YAML-Änderung wird gesichert und danach die Konfiguration geprüft; bei Fehlern wird
  automatisch der alte Stand wiederhergestellt
- Die App braucht dafür Zugriff auf den Konfigurationsordner von Home Assistant; die Datei secrets.yaml liest sie nie

## 0.22.1

- Haglo Assist weiß jetzt, aus welcher Integration ein Gerät stammt – und kann z. B. sagen, ob met.no doppelt eingerichtet ist
- Knöpfe zu Integrationen und Apps zeigen deren Symbol
- Behoben: Eine Rückfrage wie „Wieso nicht?“ wurde als Zustimmung verstanden und änderte die Startseite
- Einstellungen einer Integration (z. B. Adaptive Lighting) werden dauerhaft gespeichert statt über einen Dienst,
  der nur bis zum nächsten Neustart wirkt; genannte Lampen werden der Integration zugeordnet

## 0.22.0

- Neu: Haglo Assist liest bei Fehlern die Fehlerprotokolle von Home Assistant – erst nach deiner Zustimmung,
  Passwörter, Schlüssel und E-Mail-Adressen werden vorher geschwärzt – und sagt, was zu tun ist
- Neu: Einfache Reparaturen führt Haglo Assist nach Bestätigung selbst aus: Integration neu laden oder
  einschalten, Home Assistant neu starten (mit vorheriger Prüfung der Konfiguration)

## 0.21.0

- Neu: Haglo Assist kann die Einstellungen einer Integration ändern („Stell Adaptive Lighting so ein, dass …“).
  Die Einstellungen werden erst nach deiner Zustimmung gelesen, Zugangsdaten nie übertragen, und gespeichert wird
  erst, wenn du die angezeigte Änderung bestätigst. Geht bei Integrationen mit einem einfachen Einstellungs-Formular

## 0.20.5

- Ein Gespräch endet erst nach 5 Minuten, in denen du nichts tust – nicht mehr 5 Minuten nach der letzten
  Nachricht. Wer liest, tippt oder scrollt, bleibt im Gespräch

## 0.20.4

- Behoben: 0.20.3 startete nicht

## 0.20.3

- Behoben: Auf neuen Home-Assistant-Versionen blieb die Startseite scheinbar unverändert, obwohl Haglo Assist sie
  gebaut hatte. Home Assistant öffnete weiter sein eingebautes „Home“. Jetzt wird die gebaute Übersicht zur
  Startseite; „Rückgängig“ stellt das wieder zurück

## 0.20.2

- Auf Geräten von Haglo: neue Begrüßung, die auf einen Blick zeigt, dass Lite 12 Monate dabei ist
- Baut Haglo Assist deine Startseite, steht dort oben eine schmale Karte mit dem Hinweis und einem Knopf zu Haglo Assist

## 0.20.1

- Fragen über einen Zeitraum („Wie viel habe ich diesen Monat erzeugt?“): Haglo Assist liest dafür die
  Langzeitdaten aus Home Assistant – jedes Mal erst nach deiner Zustimmung
- „Beratung buchen“ ist vorerst aus der App entfernt

## 0.20.0

- „Gibt es Probleme?“: Haglo Assist sieht nach offenen Reparaturhinweisen, Updates und gestoppten Apps
  und sagt, was zu tun ist – nach deiner Zustimmung

## 0.19.9

- Öffnest du Haglo Assist innerhalb von 5 Minuten wieder, steht das laufende Gespräch noch da.
  Danach wechselt die App zurück zur aufgeräumten Startansicht

## 0.19.8

- Unter der Eingabe steht, wie lange sich Haglo Assist das Gespräch noch merkt; ein Klick darauf beginnt ein neues

## 0.19.7

- Ein Gespräch endet nach 5 Minuten ohne Nachricht: Eine Linie „Neues Gespräch“ zeigt, ab wo Haglo Assist
  sich nichts mehr merkt

## 0.19.6

- Erledigtes wird anschaulich gezeigt: je Gerät eine Zeile mit Symbol (eingeschaltet, umbenannt, Raum)
  und Link direkt zum Gerät

## 0.19.5

- Geräte lassen sich einem Raum zuordnen („Ordne die Kaffeemaschine der Küche zu“); fehlt der Raum, wird er angelegt
- Mehreres in einem Satz: „Benenne sie um und schalte sie ein“ wird in einem Schritt erledigt

## 0.19.4

- Nennst du eine Adresse im Heimnetz (z. B. 192.168.1.50), sieht Haglo Assist selbst nach, welches
  Gerät das ist, statt nachzufragen

## 0.19.3

- Oben rechts steht jetzt „Feedback“ statt „Beratung buchen“: Schreib uns direkt aus der App

## 0.19.2

- Haglo Assist merkt sich die letzten Nachrichten des laufenden Gesprächs: „Benenn es um“ bezieht sich
  auf das Gerät von eben
- Geräte und Entitäten lassen sich umbenennen
- Gerät verbinden: wartet jetzt auf die echten Entitäten des Geräts, nicht auf den Netzwerk-Eintrag vom Router

## 0.19.1

- Gerät verbinden: Läuft MQTT schon, kennt die App aber die Zugangsdaten nicht, fragt sie danach,
  statt die Installation von Mosquitto vorzuschlagen

## 0.19.0

- Neues Gerät verbinden: Nenn die Adresse eines Tasmota- oder Shelly-Geräts („Füge die Steckdose unter
  192.168.1.50 als Kühlschrank hinzu“) – Haglo Assist prüft es im Heimnetz und verbindet es nach deiner
  Bestätigung mit Home Assistant
- Dafür fragt die App Home Assistant nach dem MQTT-Dienst (neue Berechtigung „MQTT“)

## 0.18.9

- Handy: kein seitliches Scrollen mehr, flacherer Kopf und Fuß, mehr Platz für das Gespräch

## 0.18.8

- Hilfe beim Einrichten: Haglo Assist erklärt, wie du ein Gerät oder eine Integration hinzufügst, und
  führt dich mit Knöpfen direkt zur richtigen Seite in Home Assistant

## 0.18.7

- Nach einer beantworteten Rückfrage bleiben im Gespräch nur Frage und Antwort stehen
- Neutraler Wartetext („Ich überlege …“)

## 0.18.6

- Behoben: Bei einer selbst gestalteten Startseite endete jede Anfrage mit „Ungültige Antwort“
- Fragen, Schalten und Automationen gehen jetzt auch ohne Freigabe des eigenen Dashboards; gefragt wird
  nur noch, wenn der Wunsch wirklich das Dashboard betrifft

## 0.18.5

- Eigene Nutzungsbedingungen und Datenschutzhinweise für Haglo Assist verlinkt
- Die Hub-ID steht jetzt unter „Plan & Abo“ (für Auskunft oder Löschung deiner Daten)

## 0.18.4

- Diagramme im hellen Modus in neutralen Farben

## 0.18.3

- Haglo Assist ist als Beta gekennzeichnet

## 0.18.2

- Neues Symbol in der Seitenleiste und grünes Haglo-H als App-Symbol

## 0.18.1

- Neues App-Symbol mit dem Haglo-H; auch in der Seitenleiste steht jetzt ein H

## 0.18.0

- Keine Dashboard-Auswahl mehr: Haglo Assist arbeitet einfach an deiner Startseite. Meinst du ein
  anderes Dashboard, nenn es im Satz beim Namen, zum Beispiel „im Dashboard Technik …“.
- Ist die Startseite noch automatisch erzeugt, baut Haglo Assist sie neu. „Rückgängig“ bringt die
  automatische Ansicht zurück. Hast du sie selbst gestaltet, fragt die App einmal nach.
- Im Gespräch steht die Uhrzeit jetzt unter der Nachricht
- Antworten werden formatiert angezeigt: fett, Listen, Tabellen, Code und Diagramme

## 0.16.2

- Aufgeräumte Leiste unter der Eingabe: links das Dashboard, rechts Verlauf, Automationen und Versionen

## 0.16.1

- Beim Öffnen ist die Oberfläche immer leer und aufgeräumt. Der Gesprächsfaden erscheint mit deiner
  ersten Nachricht, Früheres steht eingeklappt darüber oder unter „Verlauf“

## 0.16.0

- Neue Oberfläche als ein Gesprächsfaden: deine Wünsche und die Antworten untereinander, die Eingabe
  steht fest unten
- Jede Änderung hat ihr eigenes „Rückgängig“ – auch später noch
- Ältere Einträge klappen sich ein. Mit „Neu beginnen“ leerst du den Faden, deine Dashboards,
  Automationen und Versionen bleiben erhalten

## 0.15.2

- Geräte von Haglo zeigen schon beim ersten Start, dass Lite inklusive ist – ohne dass dafür vor
  deiner Zustimmung etwas übertragen wird

## 0.15.0

- Begrüßung auf Haglo-Geräten: Dank für den Kauf, kurze Einführung und der Hinweis auf das inklusive Lite
- Auf vorinstallierten Geräten steht Haglo Assist direkt unter „Übersicht“, öffnet sich beim ersten
  Start und meldet sich mit einer Willkommens-Nachricht

## 0.14.0

- Geräte schalten: „Mach im Wohnzimmer das Licht aus“ wird sofort ausgeführt. Bei Schlössern, Toren
  und Alarmanlagen fragt Haglo Assist vorher nach.
- Fragen beantworten: „Wie warm ist es im Bad?“ Dafür werden aktuelle Werte nur nach deiner
  Zustimmung übertragen, und nur die der betroffenen Geräte.
- Automationen, Skripte, Szenen und Helfer in normaler Sprache anlegen und ändern. Alles wird erst
  als Vorschlag gezeigt und nach deiner Bestätigung angelegt.
- Eigene Dashboards bearbeiten: Auswahl direkt unter dem Eingabefeld.
- Eigene Automationen ändern, wenn du es unter „Automationen“ erlaubst. Die bisherige Fassung wird gesichert.

## 0.13.0

- Verlauf: Unter „Zuletzt“ steht, was Haglo Assist für dich gemacht hat. Getipptes und offene
  Rückfragen bleiben erhalten, wenn du die Seite verlässt und zurückkommst. Der Verlauf liegt nur
  auf deinem Gerät.
- Läuft noch eine Anfrage, während du weg warst, zeigt die App das an und wartet auf das Ergebnis.
- Zum Ausprobieren: Automationen in normaler Sprache anlegen (Option „automations“ in der
  Konfiguration). Jede Automation wird erst als Vorschlag gezeigt und nach deiner Bestätigung angelegt.

## 0.12.6

- Beim ersten Start erscheint Haglo Assist von selbst in der Seitenleiste, automatische Updates sind an

## 0.12.5

- „Kostenlos starten“ oben rechts ist jetzt ein Knopf und öffnet direkt die Zustimmung

## 0.12.4

- Neues Symbol in der Seitenleiste

## 0.12.1

- Der Hinweis zum inklusiven Plan lässt sich mit × dauerhaft ausblenden

## 0.12.0

- Ruhigerer, neutraler Hintergrund – Grün nur noch als Akzent
- Auf Haglo-Geräten ist Lite mindestens 12 Monate inklusive. Die App zeigt das direkt an,
  mit dem Datum, bis zu dem es mindestens gilt. Eine gesonderte Testphase gibt es nicht mehr.

## 0.11.0

- Nutzungslimits: ein 5-Stunden-Limit und ein Wochenlimit, angezeigt in Prozent.
  Kleine Änderungen verbrauchen weniger als große Dashboards.

## 0.10.0

- Neue Pläne: Free für alle, dazu Lite, Pro und Max. Auf Haglo-Geräten ist Lite mindestens 12 Monate inklusive.
- Nutzungslimits laufen jetzt in einem Zeitfenster von einigen Stunden und pro Woche und füllen sich
  von selbst wieder auf. „Plan & Abo“ zeigt den Verbrauch und wann es weitergeht.
- Zum Ausprobieren: eigene Dashboards bearbeiten (Option „own_dashboards“ in der Konfiguration)

## 0.9.0

- Versionen: Vor jeder Änderung wird dein Dashboard lokal gesichert. Unter „Versionen“ stellst du
  jeden der letzten 30 Stände wieder her. Die Versionen verlassen dein Gerät nicht.
- Die 30-Tage-Testphase gibt es auf von Haglo ausgelieferten Geräten, auf anderer Hardware startet
  die App im kostenlosen Plan. Seriennummer und Netzwerkadresse werden dafür erst nach deiner
  Zustimmung übertragen.
- Neues Symbol in der Seitenleiste
- Zum Ausprobieren: Eingabeleiste direkt im Dashboard (Option „dashboard_bar“ in der Konfiguration)

## 0.8.0

- Rückfragen mit Auswahl: Ist ein Wunsch noch unklar, fragt Haglo Assist kurz nach, statt zu raten.
  Rückfragen zählen nicht als Änderung.
- „Beratung buchen“, AGB und Datenschutz funktionieren auch, wenn der Server gerade nicht erreichbar ist

## 0.7.0

- „Plan & Abo“ direkt in der App: Pläne ansehen, monatlich oder jährlich wählen
- Bezahlen, Abo verwalten und Kündigen laufen vollständig über Stripe
- Integration direkt in der App anfragen

## 0.6.1

- Oberfläche überarbeitet: Schriftzug „HAGLO ASSIST“, mittige Anordnung, Vorschläge mit Symbolen
- Anzeige oben rechts zeigt Plan und verbleibende Änderungen und führt zu „Plan & Abo“
- Neues Symbol in der Seitenleiste und neues App-Icon

## 0.6.0

- Kein API-Schlüssel mehr in der App: Die KI läuft über den Haglo-Server
- Testphase, Zustimmung und Pläne werden zentral verwaltet

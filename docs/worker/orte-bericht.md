---
routine: orte-bericht
skript: scripts/orte_bericht.py
modell: nein
meldeziel: @@{FIXDIENST_TICKET}
wecken: ja
---

# Orte-Bericht — Neues ganz oben

Vergleicht die oberste Ebene jeder Zone aus der Orts-Liste mit dem bestaetigten
Stand. Neue Zonen beginnen als Bestand; abwesende Zonen behalten ihren Stand.
Der Bericht loescht, verschiebt und benennt nichts um. Geschrieben werden nur
`orte_schnappschuss.json` und `orte_funde.json` ueber `ablage_zustand`.

Empfaenger ist der Fixdienst #@@{FIXDIENST_TICKET} (Dauer-Ticket; @@{EIGENTUEMER_NAME} am 2026-12-30, Chat #5943):
Er ordnet jeden Fund einem Ticket zu und gibt dort Bescheid. Nur Haeufungen und
Ungeklaertes gehen an den Manager #@@{MANAGER_TICKET}. Vorher war es #4125, das geschlossen wird.

Der Starter kommentiert neue Faelle am Ticket #@@{FIXDIENST_TICKET}, danach legt er seinen
Bericht samt `staende.schnappschuss` ab. Erst diese zurueckgereichte Kennung
bestaetigt den Kandidaten. Gescheiterter Versand bestaetigt nichts.
`--nur-pruefen` und `--trocken` schreiben nichts und erhalten den empfangenen
Stand samt Faellen, weil der Starter auch Prueflaeufe ablegt. Fehlt der Beleg
zum empfangenen Stand, bricht der Prueflauf mit „Vergleichsstand verloren“ ab;
der normale Lauf meldet den Verlust vor allen Funden und erfasst den Bestand neu.
Der Verlust-Text nennt frueher gemeldete Faelle, die auf der Tafel von Hand
zu schliessen sind.
Gesperrte Ablagedateien brechen vor dem Schreiben mit Exit 1 ab.
Handlaeufe ohne `--stand` erhalten bis zu 10 Kandidaten, bis einer bestaetigt
ist. Bei mehr bleiben der aelteste und die neun neuesten; die Zahl des
entfallenen Belegs steht im Bericht (Quelle: Nachbesserungsauftrag Runde 5).
Offene Funde samt Verursacher bleiben erhalten, auch nach ihrem Verschwinden:
aus lesbaren Zonen als „schon wieder weg“, bei fehlender Zone bis zur Rueckkehr.
Ein inzwischen gelisteter offener Fund traegt den aktuellen Listen-Status.
Bei neuer Anlagezeit steht nur der neue Fund im Bericht. Nachgereichte Gruende
zaehlen erst ab Beginn seines Zeitfensters, nicht aus einem frueheren Eintrag.
Warnpfade auf nicht erreichbaren Laufwerken heissen „nicht pruefbar“.

Einmal-Faelle werden im naechsten bestaetigten Lauf ueber `schliessen`
geschlossen. Laufend gepruefte Lesefehler und „nicht geregelt“ bleiben bis zur
Behebung offen. Unveraenderte Lesefehler erzeugen keine taegliche Meldung;
geaenderte Anzahl und Wiederkehr nach Behebung gelten als neu.
Mitschrift-Lesefehler zaehlen als Einmalfall je Meldung und Tag mit Anzahl,
nicht als Dauerzustand. Beim Versandfehler kommen sie mit dem Fund wieder,
auch ohne erneute Suche. Ihr Schliessen bedeutet keine Behebung.
Prueflaeufe schliessen nichts.

Verursacher: zuerst Orts-Protokoll, dann Claude-Mitschriften, sonst
„unbekannt“ mit Besitzer-Konto. Genau eine Sitzung mit höchstens einem Helfer
wird genannt; der Helfer nur, wenn alle Treffer von ihm stammen.
Bei Treffern aus Hauptsitzung und Helfer steht nur die Sitzung da.
Mehrere Sitzungen oder Helfer ergeben „unbekannt“.
Ein Warnungs-Vermerk ohne Sitzung laesst die Mitschrift-Suche zum Zug kommen.
Keine Befehlstexte werden ausgegeben oder abgelegt.
Lesefehler der Mitschriften-Profile werden gezaehlt; die anderen Wurzeln
werden weiter gelesen.
Codex-, pi-, OpenCode- und agy-Mitschriften werden nicht gelesen.
Eintraege, die zwischen zwei Laeufen kommen und verschwinden, bleiben ohne
Warnungs-Vermerk unsichtbar.

Grenzen: 50 Meldungen je Lauf, Rest bleibt unbestaetigt; Fund-Historie 35 Tage;
Zeitfenster 10 Minuten vor bis 1 Minute nach Anlage, bei verschobenen alten
Eintraegen zwischen den Schnappschuessen. Quelle: Hauptplan W-C, jeweils
⚠ BAUCH; Konsequenz: spaete Aufrufe bleiben unbekannt.
Zusaetzlich begrenzt das Zeichenbudget die Auswahl unter 65536 Zeichen
einschliesslich Starter-Fallliste und Merkmal. Anzeigefelder enden nach
512 Zeichen sichtbar mit `[gekuerzt]`; 4096 Zeichen bleiben als Reserve
fuer Kopf und Zahlen (⚠ BAUCH, Runde-5-Auftrag). Mindestens ein Fall geht
durch, der Rest steht als Zahl da. Die Ablage erhaelt die vollstaendigen Daten.
Gelistete Namen aus dem bestaetigten Bestand bleiben bei neuer Anlagezeit still.

Takt `50 6 * * *`, Europe/Berlin, nach dem geplanten Ende von Orte-Räumen:
05:30 plus 62 min (Lauf ohne fällige Messdaten) plus rund 16 min Löschen (am 2026-12-29 gemessen: scharfer Lauf 2.271 s gegen Zählung 1.305 s) = 06:48.
Dauert das Räumen doch länger, kommt Neues spätestens im nächsten Tageslauf.
Eingeschaltet seit 2026-12-27 auf @@{EIGENTUEMER_NAME}' Wort (#5429); `seit: 2027-01-02`
(erster erwarteter Termin zur neuen Uhrzeit), Orca-Wecker `KS-Worker-orte-bericht`, keine
Windows-Aufgabe. Rueckweg: `aktiv: false` und Wecker aus. Start mit
`--abgekoppelt`, weil der direkte Start bei orte-raeumen in allen
Wecker-Läufen vom 2026-12-16 bis 2026-12-26 gescheitert ist (meist „kind tot“
oder „ergebnis ausgeblieben“), abgekoppelte Routinen wie newsfeed laufen durch.
Den Orca-Wecker legt der Router an.

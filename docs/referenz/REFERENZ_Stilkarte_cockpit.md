# Stilkarte · Cockpit

## Zweck
Das Cockpit zeigt auf einen Blick, wie es steht und was zu tun ist, mit erreichbaren Einzelheiten und korrigierbaren Eingaben.

## Farben
Name · Wert · Bedeutung (Entwurf A):
- bg · #0a0e14 · Hintergrund; panel · #121820 · Tafel; panel2 · #161e28 · Eingabebereich.
- line · #243040 · Trennung; soft · #1b2531 · leise Trennung; track · #1d2733 · Balkengrund.
- text · #d5dde7 · Text; muted · #8fa0b4 · Nebeninformation; link · #6cb0ff · Verweis.
- info · #5aa9ff · Hauptaktion/Fokus; ok · #3fcf6e · positive Änderung; warn · #f0b43c · offen; bad · #ff7d78 · Fehler.
- feld · #0e141b · Eingabe; rand · #5d6f85 · Eingaberand; #f2f6fa · große Kennzahl; #08111d · Text auf Hauptknopf.
- #f0b43c66 · offener Hinweisrand; #22303f / #3d5167 · Rückmeldung/Hülle; #eef3f8 · Meldungstext; #8cc4ff · Rücknahme.
Für Neues gelten muted/bad aus A statt #8394a8/#ff5d57 der Startseite; deren CSS bleibt unverändert.

## Schrift und Maße
Inter, „Segoe UI“, system-ui, sans-serif; tabellarische Ziffern.
A: Grundtext 14px/1,5; Nebentext 12,5px; Zeilentitel 15px/600; Abschnitt 16px/600; Kennzahl 60px/1,1, Gewicht 650.
A-Rahmen: max. 1080px, seitlich 24px; oberer Bereich 32px Abstand; Zeilen mind. 44px hoch, 18px Spaltenabstand.
Tafel: 12px Rundung, 1px Rand; Eingabebereich: 10px Rundung, 14px/16px Innenabstand.

## Bausteine
- Kopf: „← Zur Übersicht“, Bereich/Seitenname, Menü „Alle Seiten“, Nachbarn und Stand; Kennzahlen vor der Liste.
- Liste: Suche, Reihenfolge und Ansicht; Gruppen beim Laden offen, Volltexte einzeln oder alle auf/zu; Umsortieren erhält Suche und offene Einträge.
- Kurzzeile: aktuelle Kurzfassung, sonst Rohtext mit „Rohtext“ bzw. „Kurzfassung veraltet“; Volltext auf Klick, nichts geht verloren.
- Volltext: aufklappbar in der Zeile oder Fenster `fenster-rahmen` mit Titel, Kurztext, aufklappbarem Langtext und Schließen.
- Tafel aus A: ruhige Fläche mit Rand; Zeile mit Name, Balken, Wert und Aktion; Eingabe öffnet darunter.
- Hauptknopf aus A: blau, mind. 36px hoch, 6px/14px Innenabstand, 8px Rundung; leiser Knopf: Nebenfarbe, mind. 32px, 4px/8px, 6px Rundung.
- Feld aus A: 36px hoch, 8px Rundung, 1px Rand; Zahlen rechtsbündig, Zahlenfeld 112px breit; Fokus blau, Fehler rot mit Fehlertext.
- Offener Hinweis aus A: sichtbar über der Liste, Frage und Handlung zusammen, Warnrand statt versteckter Aufgabe.
- Rückmeldung aus A: sichtbar unten mit „Rückgängig“; Änderung an der Kennzahl, frühere Eingaben aufklappbar.

## So nicht
Keine Textwand statt Kurzzeile und Klick; keine Farbe ohne zusätzliche Bedeutungshilfe, keine gleich lauten Hauptaktionen, kein Abschneiden ohne Volltextzugang; Ansichten B/C sind nicht gewählt.

## Herkunft der Wahl
Bauherr: Ansicht A, 2026-12-31, `ENTWURF_W16_abo_eingabe.html` (:root, gemeinsame Bausteine, A) und `ENTWURF_W16_abo_eingabe_a.png` im Cockpit-Vorhaben.
Aufbau: `BAUPLAN_SYS-COCKPIT-01_W14.md`, E2 und „Schnittstelle zur Kurzzeile“; Bestand: `tools/cockpit/glance.yml` (detail-kopf, detail-liste, fenster-rahmen), `tools/cockpit/assets/{cockpit,abo_eingabe}.css`.

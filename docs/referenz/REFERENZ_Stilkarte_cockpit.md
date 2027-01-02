# Stilkarte · Cockpit

## Zweck
Stand und Aufgaben auf einen Blick; Einzelheiten erreichbar, Eingaben korrigierbar.

## Farben
Entwurf A — Wert → Einsatz:
- #0a0e14 Hintergrund · #121820 Tafel · #161e28 Eingabebereich
- #243040 Trennung · #1b2531 leise Trennung · #1d2733 Balkengrund
- #d5dde7 Text · #8fa0b4 Nebeninfo · #6cb0ff Verweis
- #5aa9ff Hauptaktion/Fokus · #3fcf6e positive Änderung · #f0b43c offen · #ff7d78 Fehler
- #0e141b Feld · #5d6f85 Feldrand · #f2f6fa Kennzahl · #08111d Hauptknopftext
- #f0b43c66 Hinweisrand · #22303f Rückmeldung / #3d5167 Rand · #eef3f8 Meldung · #8cc4ff Rücknahme

Für Neues: muted/bad aus A statt #8394a8/#ff5d57 der Startseite; deren CSS bleibt unverändert.
`body`: Verlauf oben links, `radial-gradient(1200px 500px at 10% -10%,#14203a 0,transparent 60%)` über Hintergrund.

## Schrift und Maße
Inter, „Segoe UI“, system-ui, sans-serif; tabellarische Ziffern.
A: Text 14px/1,5; Nebeninfo 12,5px; Zeilentitel 15px/600; Abschnitt 16px/600; Kennzahl 60px/1,1/650.
Rahmen max. 1080px, seitlich 24px; oben 32px Abstand; Zeilen ≥44px, Spaltabstand 18px.
Tafel: Radius 12px, Rand 1px; Eingabebereich: Radius 10px, innen 14px/16px.

## Bausteine
- Kopf: „← Zur Übersicht“, Bereich/Seitenname, „Alle Seiten“, Nachbarn, Stand; Kennzahlen vor Liste. Nachbarreiter (`.kopf nav span`): Pillen, aktiv blau umrandet.
- Liste: Suche, Reihenfolge, Ansicht; Gruppen anfangs offen; Volltexte einzeln/alle auf/zu. Umsortieren erhält Suche und offene Einträge.
- Kurzzeile: aktuelle Kurzfassung, sonst Rohtext mit „Rohtext“/„Kurzfassung veraltet“; Volltext auf Klick.
- Volltext: in Zeile aufklappbar oder `fenster-rahmen`: Titel, Kurztext, klappbarer Langtext, Schließen.
- Tafel: ruhige Fläche; Zeile mit Name, Balken, Wert, Aktion; Eingabe darunter.
- Knöpfe: Haupt blau, Höhe ≥36px, innen 6px/14px, Radius 8px; leise Nebenfarbe, ≥32px, 4px/8px, Radius 6px.
- Feld: Höhe 36px, Radius 8px, Rand 1px; Zahlen rechts, Zahlenfeld 112px breit; Fokus blau, Fehler rot mit Text.
- Offener Hinweis: über Liste, Frage und Handlung zusammen, Warnrand.
- Rückmeldung: unten „Rückgängig“, Änderung an Kennzahl, frühere Eingaben klappbar.

## So nicht
Keine Textwand, Farbe ohne Bedeutungshilfe, gleichlautenden Hauptaktionen oder Kürzung ohne Volltextzugang. B/C nicht gewählt.

## Herkunft der Wahl
Der Bauherr: A, 2026-12-31; Cockpit-Vorhaben: `ENTWURF_W16_abo_eingabe.html` + `_a.png`; W14 E2/Kurzzeile. Bestand: `glance.yml` (detail-kopf/-liste, fenster-rahmen), `cockpit.css`, `abo_eingabe.css`.

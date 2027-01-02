# Stilkarte · Cockpit

## Zweck
Stand/Aufgaben im Blick; Details erreichbar, Eingaben korrigierbar.

## Farben
Wert → Einsatz:
- bg #0a0e14 Hintergrund · panel #121820 Tafel · panel2 #161e28 Eingabebereich
- line #243040 Trennung · soft #1b2531 leise Trennung · track #1d2733 Balkengrund
- text #d5dde7 Text · muted #8fa0b4 Nebeninfo · link #6cb0ff Verweis
- info #5aa9ff Aktion/Fokus · ok #3fcf6e Erfolg · warn #f0b43c offen · bad #ff7d78 Fehler
- feld #0e141b Feld · rand #5d6f85 Feldrand · #f2f6fa Kennzahl · #08111d Hauptknopftext
- #f0b43c66 Hinweisrand · #22303f Rückmeldung/#3d5167 Rand · #eef3f8 Meldung · #8cc4ff Rücknahme

Neues: muted/bad aus A statt #8394a8/#ff5d57 der Startseite; deren CSS bleibt unverändert.
`body`: `radial-gradient(1200px 500px at 10% -10%,#14203a 0,transparent 60%)` über Hintergrund.

## Schrift und Maße
Inter, „Segoe UI“, system-ui, sans-serif; tabellarische Ziffern.
In `.ae`: Text 14px/1,5; Nebeninfo 12,5px; Zeilentitel 15px/600; Abschnitt 16px/600; Kennzahl 60px/1,1/650.
Neues nutzt gebaute Maße statt A: `.ae` ≤1032px, außen oben 26px/unten 40px, seitlich 24px; unter Kopfzone 28px.
Tafel: Radius 12px, Rand 1px; Eingabebereich: Radius 10px, innen 14px/16px.

## Bausteine
- Kopf `detail-kopf`: „← Zur Übersicht“, Bereich/Seitenname, „Alle Seiten“, Nachbarn, Stand.
- Nachbarn `.dk-nachbarn a`: Rand 1px var(--line), Radius 20px, innen 3px/11px, 11,5px var(--muted); aktiv Text/Rand var(--info), Fläche rgba(90,169,255,.12).
- A-Kopfzone `.ae .ae-a-oben`: links Kennzahl, rechts offener Hinweis (Frage/Handlung, Warnrand); `minmax(300px,5fr) 7fr`, Spalt 32px; darunter Liste.
- `detail-liste`: Suche, Reihenfolge, Ansicht; Gruppen offen; Volltexte einzeln/alle auf/zu; Sortieren erhält Suche/offene Einträge.
- Kurzzeile: aktuelle Kurzfassung, sonst Rohtext mit „Rohtext“/„Kurzfassung veraltet“; Volltext auf Klick.
- Volltext: klappbar oder `fenster-rahmen`: Titel, Kurztext, klappbarer Langtext, Schließen.
- Tafelzeile `.ae .ae-zeile`: Name/Balken/Aktion/Wert, `200px 1fr 116px 112px`, Spalt 18px, ≥44px hoch; 8px-Balken; Eingabe darunter.
- Schmal: ≤820px Kopfzone einspaltig, Spalt 24px; ≤600px seitlich 16px, Kennzahl 52px, Eingabetext 16px; Zeile `1fr auto 104px`, Spalt 8px, Balken darunter über volle Breite.
- Knöpfe Haupt/leise: blau/Nebenfarbe, ≥36px/≥32px hoch; innen 6px/14px und 4px/8px; Radien 8px/6px.
- Feld: 36px hoch, Radius 8px, Rand 1px; Zahlen rechts, Breite 112px (≤600px: 104px); Fokus blau, Fehler rot mit Text.
- Rückmeldung: „Rückgängig“ unten, Kennzahländerung, frühere Eingaben klappbar.

## So nicht
Keine Textwand oder Kürzung ohne Volltext.

## Herkunft der Wahl
Bauherr: A, 2026-12-31. Quellen: `ENTWURF_W16_abo_eingabe.html` (Ansicht A), `ENTWURF_W16_abo_eingabe_a.png` im Papier-Ordner des Vorhabens; W14 E2/Kurzzeile, Cockpit-Dateien.

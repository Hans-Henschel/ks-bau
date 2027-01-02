# 11zg. Abnahme-Seiten — `scripts/abnahme_seite.py` (SYS-KOMMUNIKATION-01 AB-2, #6418)

**Zweck.** Führt je Planer oder Initiative eine Seite `<nr>.md` und die Übersicht `README.md` auf dem Zweig `abnahme` in `Hans-Henschel/kalter-stern` (ohne gemeinsame Geschichte mit `main`, nie gelandet). Das Skript kopiert die Bilanz wörtlich aus dem jüngsten Abschluss-Stand am Ticket; alle Sätze kommen vom Aufrufer. Feste Adresse: `https://github.com/Hans-Henschel/kalter-stern/blob/abnahme/README.md`.

## Aufrufe

| Befehl | Wirkung |
|---|---|
| `text <seite> [--bereich "<Name>"] --text "<Sätze>"` | setzt Kopf oder Bereichs-Beschreibung; legt Seite und Übersichts-Zeile an |
| `eintragen <nr> --seite <seite> --bereich "<Name>" --satz "<Satz>" --ziel "ja\|teils · <Grund>\|nicht geprüft"` | Zustand `neu`, Zeit jetzt, Bilanz wörtlich; ohne Bilanz Exit 1, nichts geschrieben. Eine `abgenommen`-Zeile mit wortgleicher Bilanz bleibt samt Hans' Wort (Exit 0), auch wenn die Bilanz unter einem neuen Kommentar steht: dann ziehen nur Herkunfts-Link und Zeit des Kommentars nach. Nur ein geänderter Bilanz-Text setzt auf `neu`; über einer Abnahme nennt das Skript Hans' Satz im Wortlaut gleich nach dem Schreiben der Zielseite (vor Übersicht und Umzug) und meldet am Ende, dass die alte Abnahme nicht mehr gilt; die Commit-Nachricht der Seite, die die Abnahme verliert, trägt den Satz. Der Abschluss-Stand wird bei jedem Schreibversuch nach der Seite neu gelesen; zeigt die Seite schon einen neueren Kommentar, Exit 1, nichts geschrieben |
| `eintragen <nr> --seite <seite> --zustand offen\|geparkt` | Zeile ohne Bilanz; `--bereich`, `--satz` sind nur für eine neue Zeile Pflicht, `--ziel` ist ohne Angabe `–`. Auf einer `abgenommen`-Zeile (jeder Seite) zählt das Ticket: Ist es auf GitHub offen (wieder geöffnet), wird geschrieben, die Abnahme entfällt samt Bilanz, und Ausgabe wie Commit-Nachricht nennen Hans' Satz im Wortlaut. Ist es geschlossen, Exit 1, nichts geschrieben; die Meldung nennt Hans' Satz und den nächsten Schritt |
| `eintragen … --umziehen` | Steht das Ticket auf einer anderen Seite, bricht `eintragen` ohne diesen Schalter ab und nennt die Seite. Mit ihm wird zuerst die Zielseite geschrieben, dann die alte Zeile samt Bilanz entfernt: ein Abbruch dazwischen lässt höchstens doppelt stehen, derselbe Befehl räumt nach. Eine Abnahme zieht bei wortgleicher Bilanz mit (Zeile und Hans' Wort, Bereich aus dem Befehl), sonst gilt sie nicht mehr. Fällt dabei eine zweite Abnahme mit anderer Bilanz oder anderem Hans-Wort weg (Ziel- oder fremde Seite), nennt die Ausgabe Hans' Satz, und die Commit-Nachricht trägt ihn. Bei `offen`/`geparkt` kommen fehlender Bereich und Satz von der alten Zeile; für eine Abnahme gilt dieselbe Regel wie auf der Zielseite (offenes Ticket: entfällt laut; geschlossenes: Abbruch). Wurde die alte Zeile inzwischen geändert, bleibt sie stehen (Exit 1) |
| `entfernen <nr> --seite <seite> --grund "<Satz>"` | trägt ein ohne Abschluss-Stand geschlossenes Ticket aus (`offen`, `geparkt`); der Grund steht in der Commit-Nachricht der Seite. Verweigert `neu`, `abgenommen`, offene Tickets und Tickets mit Abschluss-Stand (Exit 1); leerer Grund Exit 2. Steht das Ticket nicht auf der Seite, wird nur die Übersicht nachgezogen (Exit 0) |
| `abnehmen <nr> [<nr> …] --hans-wort "<Zitat>"` | sucht die Nummern auf allen Seiten; nur `neu` wird `abgenommen`; leeres Zitat Exit 2. Steht ein Ticket auf mehr als einer Seite, Exit 1 mit allen Seiten, nichts geschrieben. Ändert sich die Bilanz zwischen Lesen und Schreiben, wird diese Seite nicht geschrieben (Exit 1); bei mehreren Seiten bleiben schon gemeldete Abnahmen bestehen |
| `pruefen <seite>` | liest nur: fehlende Einträge, falsche Zustände, abweichende Bilanzen, Größe. Zustände und Bilanzen prüft es auch auf den Initiativ-Seiten darunter; die Meldung nennt die Seite. Vor „steht auf keiner Seite“ liest es die übrigen Seiten. Bei einer `offen`/`geparkt`-Zeile eines ohne Abschluss-Stand geschlossenen Tickets nennt es den `entfernen`-Befehl |

**Ticket-Repo.** Jeder GitHub-Aufruf nennt `welle_merge.TICKET_REPO` ausdrücklich, unabhängig vom Arbeitsordner.

**Exit.** `0` ok · `1` Fehler, bei `pruefen` Lücke · `2` falscher Aufruf, bei `pruefen` Lesefehler.

**Neue Seite.** `eintragen` legt keine Seite an; zuerst `text`.

**Wiederholen.** Derselbe Befehl noch einmal erzeugt keine doppelte Zeile. Scheitert nur die Übersicht, meldet das Skript das mit Exit 1; die Wiederholung schreibt sie nach.

## Form der Seite (Vertrag mit #6288)

- Kopf `# <Name> ([#<nr>](…))`, optional ein Absatz, die Legenden-Zeile, je Bereich `## <Bereich>`, Beschreibung, Tabelle; zuletzt `## Bilanzen`. Zwischen zwei Bereichen und vor `## Bilanzen` steht ein eigener Absatz `&nbsp;`.
- Spalten: `Zustand` · `Ticket` · `Was jetzt anders ist / woran es hängt` · `Ziel getroffen` · `Datum, Uhrzeit`.
- Zustände `neu` · `offen` · `abgenommen` · `geparkt`, in dieser Ordnung, darin das Jüngste oben.
- Am Ende der Datums-Zelle: `<!-- ks-zeile <nr> <zustand> <ISO-Zeit mit Zeitzone> -->`. Zeiten sind `Europe/Berlin`.
- In Zellen sind `|` als `\|`, `\` als `\\`, `<` als `&lt;` geschrieben; Zeilenumbrüche werden Leerzeichen.
- Die Ticket-Zelle trägt Link und Ticket-Titel (Stand beim Eintragen; `[ ]` werden `( )`, `|` und `\` werden `/`), bei `neu` und `abgenommen` dahinter `**[Bilanz ↓](#bilanz-<nr>)**`. Ein später geänderter Titel ist keine Lücke.
- `Ziel getroffen` ist bei Zeilen ohne Ergebnis `–`.
- Bilanz unter `### Bilanz #<nr>` (Anker `#bilanz-<nr>`): `**[#<nr>](…) <Titel>**`, eine Zeile `Bilanz aus dem Ticket, TT.MM.JJJJ, HH:MM Uhr · [↑ zurück zur Tabelle](#<bereich>) · Herkunft: [Abschluss-Stand am Ticket #<nr>](…)` (Zeit des Kommentars, `Europe/Berlin`), ggf. Hans' Wort, Bilanz in `> `-Zeilen (gemeinsame Form: `wartet_marke.als_zitat` / `aus_zitat`), am Ende noch einmal der Rücksprung.
- `README.md`: je Seite Link, Zahl `neu`, Zahl `offen`, letzte Änderung; Marke `<!-- ks-uebersicht -->`. Ohne diese Marke wird die Datei nur ersetzt, wenn sie genau der Platzhalter des Zweigs ist (`# Abnahme-Seiten` und „Noch keine Seite angelegt (Ticket #6418).“); mit Marke muss sie zeichengleich die eigene Form haben. Sonst Exit 1, nichts überschrieben.
- Lesen: `repos/Hans-Henschel/kalter-stern/contents/<nr>.md?ref=abnahme`.

**Von Hand ändern.** Das Skript liest nur seine eigene Form zeichengleich. Nach einer Hand-Änderung brechen die schreibenden Befehle ab, statt etwas still zu verwerfen.

## Lese-Funktion für AB-3

`fertig_eintrag(nr, *, seiten=None, ticket=None)` → `None` oder `{"seite", "zustand", "url", "herkunft_aktuell", "bilanz_gleich"}`; ohne Schreibzugriff, Lesefehler als `abnahme_seite.Fehler`. `ende` verlangt `herkunft_aktuell` und `bilanz_gleich`.

**Unlesbare Seite.** Ein Eintrag auf einer lesbaren Seite, der auf den jüngsten Abschluss-Stand zeigt und ihm gleicht, gilt trotzdem; `abnehmen` nimmt Tickets auf lesbaren Seiten ab. Beide warnen auf stderr. Steht das Ticket auf keiner lesbaren Seite (bei `fertig_eintrag`: nicht mit dem jüngsten Stand), bleibt es beim Fehler. Jede Meldung nennt die Datei. `eintragen` warnt bei einer unlesbaren fremden Seite und schreibt trotzdem, wenn die Zielseite lesbar ist; ein Eintrag auf der unlesbaren Seite bleibt dabei unerkannt.

## Werte und Grenzen

- Zeitzone: erst beim Schreiben geholt. Fehlt die Zeitzonen-Datenbank, gelingt der Import trotzdem (AB-3); der schreibende Befehl endet vor dem ersten Schreiben mit Exit 1 und der Abhilfe `python -m pip install tzdata`.
- `GH_SEKUNDEN` 60 je Aufruf (wie `wartet_marke.GH_ZEITLIMIT`): danach laute Meldung.
- `VERSUCHE` 3 Schreibversuche bei Konflikt (⚠ BAUCH): danach Exit 1.
- `LESE_GRENZE` 1 000 000 Byte (Inhalts-Schnittstelle liefert bis 1 MB): eine größere Fassung wird nicht geschrieben (Exit 1). Liefert GitHub zu einer Datei keinen Inhalt, bricht jeder Befehl ab. Auslagerung ist geparkt (AB-P1).
- `GROESSE_LUECKE` 900 KiB: `pruefen` meldet eine Lücke als Vorwarnung.
- `pruefen` erkennt „ohne Einzelwort geschlossen“ am Schließ-Kommentar, der mit `Halte-Tafel abschluss=` beginnt. Geprüft werden alle Kommentare der Schließ-Sekunde (`createdAt == closedAt`, GitHub zählt nur Sekunden) und der letzte davor.
- Rechnerlast: je Befehl wenige Aufrufe; `eintragen` liest zusätzlich einmal je Lauf die Dateiliste und jede weitere Seite; `pruefen` liest die Seite, die Initiativ-Seiten darunter, den Unter-Ticket-Baum (ein Aufruf je Ticket mit Kindern), die übrigen Seiten nur, wenn sonst eine Lücke gemeldet würde, und je geschlossenem, nicht eingetragenem oder eingetragenem Ticket mit Bilanz ein Ticket.

**Rückweg.** Skript zurücknehmen; der Zweig kann stehen bleiben. Ihn zu löschen braucht Hans' Wort.

**Tests:** `tests/test_abnahme_seite.py` (GitHub als Attrappe; echtes GitHub-Verhalten und Browser-Ansicht prüft er nicht).

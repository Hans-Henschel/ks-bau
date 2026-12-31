---
routine: prueftermin
skript: scripts/worker_prueftermin.py
modell: nein
---

# Prüftermine — Ziel-Karten ablesen, ohne Tickets deswegen offen zu halten

Das feste Skript liest alle aktiven Baupläne der gemeinsamen Hygiene-Lesemenge
und `BAUPLAN_*.md` unter `_archive/vorhaben/` neu. Es importiert die Leser von
Check 24, kopiert sie nicht. Überfällig heißt: Datum vor heute, nicht am Termin
selbst. Abgelesene Werte ja/teilweise/nein und nicht erhoben mit Grund erzeugen
keinen Fall. Unlesbare Werte bleiben offene Fälle. Unlesbare Termine neuer
Pläne werden mit Datei und Zeile laut als Einschränkung gemeldet; belegter
Altbestand auf `main` und alle Pläne unter `_archive/vorhaben/` werden nur als
„n Altpläne mit unlesbarem Prüftermin (nicht gemeldet, Check 24)“ gezählt.
`kein Termin — Grund: <Text>` ist kein zu haltender Termin und wird nie gemeldet.
Altpläne werden nie umgeschrieben.
Leser-Ausfall ergibt `eingeschraenkt`, keine Teil-Fälle, keine falsche Null.

Kein Meldeziel und kein Ticket-Kommentar, keine Marke: Der Starter legt Fälle in
`worker.sqlite` ab und erzeugt im Normallauf den ERGEBNIS-Block. Der Chef-Bot
liest bei jeder Wache `worker_tafel.py lage --kurz` und meldet jede offene Zeile
wieder, bis sie geschlossen ist. Stabile **kennung**: `<Plan-Pfad> · <Termin>`,
keine ISO-Woche und kein `nr`/`grund`-Ersatzschlüssel. Jeder Lauf meldet weiter
alle offenen Anlässe; Verlauf dient nur der Messung, niemals dem Unterdrücken.

Pipeline-Werte aus dem geprüften Plan #3834:
- Fenster ab **2026-11-29**, frühester offener Termin (#571); ältere Termine nur
  als Zahl, nicht zurückholen. Die ältere Liste bleibt bei Check 24.
- **7 Tage** für die Ziel-Messgröße: `messgroesse` ist das erste JSON-Feld und
  zählt überfällige, nicht abgelesene Fenster-Fälle ohne offene Tafelzeile,
  deren letzter Bericht höchstens sieben Tage alt ist (`laeufe.beendet`,
  `faelle.zuletzt_lauf_id`, `offen=1`). Geschlossene Fälle zählen als Lücke.
  Belegt wird die Vorlage durch die Tafel, NICHT der tatsächliche Bot-Chat.
- Takt **Dienstag 08:30**, `30 8 * * 2`, Europe/Berlin; ⚠ BAUCH laut Plan,
  nach systemzustand 07:30, vor Chef-Wache 08:45. Folge: bis sechs Tage
  Meldeverzug, ein Bot-Start pro Woche; offene Fälle stehen bei jeder Wache
  weiter in der Tafel (potenzieller Erinnerungs-Lärm).

Probe: `python scripts/worker_start.py prueftermin --trocken` liest nur, ohne
Ablage, Kommentar oder Wecker. ERGEBNIS entsteht durch den Starter im Normallauf;
der Trockenlauf zeigt den Bericht und `[trocken] keine Ablage`.
Die Routine ist seit 2026-12-10 `aktiv: true` (@@{EIGENTUEMER_NAME}' Ja, #3834). Wecker
niemals von Hand, ausschließlich aus `docs/worker/zeitplan.json` über
`scripts/worker_automationen.py` (Wächter-Bot); der Router legt ihn nach der Landung an.

## Abnahme und Abschluss

@@{EIGENTUEMER_NAME} antwortet ja / teilweise / nein im Bot-Chat; Planer oder Ticket-Sitzung trägt
`**Ziel-Abnahme:**` im Plan nach. Der Vollbericht (`bericht` im Trockenlauf
und in der Ablage) enthält Messgröße und Ausgangswert wörtlich aus der Karte,
einschließlich Messbefehl, sowie eine Einfüge-Vorlage. Die wiederholte Tafelzeile
enthält nur `kennung`, `ticket`, `termin`, `wert`; ohne Ticket zusätzlich
`warnung: keine Ticket-Zuordnung`. Der Wert ist auf **80 Zeichen** begrenzt
(Router-Entscheid #3834 Runde 2); Überlänge endet sichtbar mit
„… (Volltext im Plan)“, der Vollbericht bleibt ungekürzt. Ticketfelder werden
auch hinter `**Stand:** … ·` im Kopf erkannt, nicht erst am Zeilenanfang.
Danach den Wert aus dem Feld **kennung** wörtlich einsetzen:

`python scripts/worker_tafel.py fall-erledigt prueftermin --kennung "<Plan-Pfad> · <Termin>"`

Das schließt genau denselben Schlüssel. Der Bot darf weder die Karte
beschreiben noch selbst den Fall schließen.

Die Ticket-Sitzung setzt von Hand im letzten Stand-Kommentar die Zeile
`Prüftermin bei Routine prueftermin: <Plan-Pfad> · <JJJJ-MM-TT>`.
Nur nach den acht E2-Nachweisen der Schließ-Gegenprobe ist diese Zeile kein
Gegengrund S4: existierender Plan, lesbares Datum, Übereinstimmung, Fenster,
aktive Routine, identische Lesemenge, Ticket-Zugehörigkeit und vorhandener,
nicht ausgebliebener Routine-Lauf. Andere offene Messungen bleiben gesperrt.
`landen`/Übergabe erzeugen diesen Marker nicht automatisch.

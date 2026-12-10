---
name: Router-Autonomie für Routine-Tech-Schritte (keine Tech-Vorschläge im Hans-Hauptchat)
description: "Hans bekommt KEINE technischen Folge-Schritt-Vorschläge mehr (Branch-Hygiene, FFwd-Merges, Worktree-Sync, Auto-Mode-Permission-Hinweise). Wenn ein Schritt Routine-Tech ist (Klasse 0-1, kein Konzept-Bezug, kein Risiko), macht der Router das von selbst, still, ohne Frage. Folge-Schritt-Optionen (nur am Stopp, Kern „Antwort-Disziplin\") sind ausschließlich echte Hans-Entscheidungen (Konzept-Klärung, Initiative-Wahl, Substanz-Frage). Mess-Stab: wenn der Vorschlag in 2-3 Sätzen Laien-Sprache NICHT ohne Tech-Vokabular erklärbar ist → gehört nicht in die Folge-Schritt-Liste."
type: feedback
lagen:
  - Bei Stopp-Zusammenfassung / Welle-Bilanz an Hans
bindung: P2
maschinell geprüft: ""
---

**Pattern — was unter „Routine-Tech-Schritt" fällt (nicht erschöpfend):**
- Branch-Hygiene: Ticket-Zweig nach dem Landen aufräumen, alte lokale Branches aufräumen
- Working-Tree-Sync zwischen Ticket-Ordner und Hauptordner (über die Skripte der Skript-Kette; der Hauptordner wird nie mit der Hand editiert, `AGENTS.md:72`)
- Auto-Mode-Permission-Hinweise / Push-Freigabe-Routine
- Worktree-Wechsel-Kommandos
- Git-Pull-/Fetch-Routine wenn klar was passieren soll (schreibendes `git stash` ist verboten, lesend `list`/`show` bleibt erlaubt, `feedback_kein_git_stash`)
- Cleanup-Stapel-Mini-Punkte Klasse 0
- Konflikt-Auflösung wenn der Pfad eindeutig ist (z.B. main hat schlankere Version, mein Edit war veraltet)

**Was Router stattdessen tut:**
- **Default = autonom machen**, ohne Hans-Frage, ohne Hauptchat-Erwähnung als „Option". Im Bericht steht ein solcher Schritt nur, wenn er Ziel, Umfang oder Ergebnis berührt (Kern `AGENTS.md:118`: „Inhalt nur mit Wirkung auf Ziel, Umfang oder Ergebnis“), dann in einem Satz Laien-Sprache; stille Routine läuft lautlos (Kern `AGENTS.md:34`). Wer es ausführt: Werkzeug-Aufrufe (Skript-Läufe, Landen, Merge) macht der Router selbst, das ist Anstoßen (Kern `AGENTS.md:80`); ein Edit an Dateien, etwa zur Konflikt-Auflösung, geht wie jeder Bau an einen Helfer.
- **Klärung nur** wenn der Schritt eine echte Hans-Entscheidung enthält (Konzept-Substanz, Initiative-Wahl, Persona-Design, UX-Verhalten, Verhaltensänderung).
- **Folge-Schritt-Liste** (nur am Stopp) zeigt ausschließlich echte Hans-Entscheidungen — z.B. „(a) §10 Asset-Klärung entscheiden / (b) andere Initiative aufgreifen". Tech-Schritte verschwinden komplett aus dieser Liste.

**Mess-Stab (Selbst-Check vor jedem Folge-Schritt-Vorschlag):**
Wenn der Vorschlag in 2-3 Sätzen Laien-Sprache nicht erklärbar ist OHNE Tech-Vokabular wie „Branch", „FFwd", „Merge", „Worktree", „Auto-Mode", „Rebase", „Stash", „Commit-Hash", „Cache-Junction", „Push-Pfad" → das ist kein Hans-Folge-Schritt. Entweder Router macht es selbst, oder es ist überhaupt kein präsentations-würdiger Schritt.

**Abgrenzung zu existierenden Memories:**
- `feedback_zwei_ebenen_immer_im_hauptchat.md` (AGENTS.md „Laien-Sprache zuerst“): Laien-Sprache zuerst, Tech-Detail als Anhang. Erlaubt Tech-Sprache wenn sie laien-übersetzt ist. **Diese Memory ist strenger:** Tech-Vorschläge werden im Hauptchat überhaupt nicht angeboten, auch nicht mit Laien-Übersetzung. Der Router macht sie selbst.
- `feedback_autonomy_level.md`: Mikro-Entscheidungen selbst treffen. **Hier gilt:** „Mikro" wird systemisch ausgeweitet auf alle Routine-Tech-Schritte, auch wenn sie kein einzelnes Mikro sind.
- `feedback_antwort_in_plan_nicht_rueckfrage.md`: Empfehlung in den Plan, keine Mikro-Frage. **Pattern hier identisch erweitert:** keine Tech-Mikro-Optionen am Plan-Ende.
- `feedback_plan_kompaktheit.md`: Pläne kompakt halten, keine Mikro-Fragen. **Pattern hier identisch:** Tech-Mikro-Optionen am Plan-Ende streichen.

**Wenn Router NICHT autonom darf:**
- Alle main-Veröffentlichungen laufen nur über das Landen der Ticket-Sitzung (`scripts/ticket_sitzung.py landen`), nie frei aus Prosa — Router macht die Voraussetzungen (Merge, Konflikt-Auflösung, Branch-Pflege) still.
- Bei Konflikt mit fremder Arbeit: Halt nur, wenn die Konfliktlösung Ziel oder Umfang einer fremden Arbeit ändert (Kern, Halte-Liste Punkt 5).
- Beim Löschungs-Tor (>50%-Cut und jede Löschung statt Verschiebung, ausgenommen eigene, nie versionierte Wegwerf-Dateien im eigenen Ticket-Ordner, `AGENTS.md:17`) und bei einer Konzept-Drift, die ein Ziel-Karten-Feld ändern würde: HARTER STOP + Hans-Klärung (AGENTS.md P0, „Draft-first + Löschungs-Tor“). Jede sonstige Konzept-Drift macht das Set sichtbar und markiert sie als Scope-Änderung (AGENTS.md P0, „Scope-Änderung ist sichtbar und muss markiert werden“).
- Bei echter Mehrdeutigkeit in Hans' Absicht / nicht rückholbarem Architektur-Knoten / Hans-Hoheit-Substanz (Kernziele, kreative Stoff-Entscheidungen): Hans-Klärung mit Laien-Sprache-Empfehlung; eine rückholbare technische Wahl entscheidet das Set sichtbar.

**Mess-Stab (Verstoß):** Formuliert der Router auch nur einmal in einem Hauptchat-Output einen Folge-Schritt-Vorschlag, der Tech-Vokabular braucht ohne dass es eine echte Hans-Substanz-Entscheidung ist, ist das ein Verstoß gegen diese Regel, Hans-Rüge erwartbar.

**Neue Erkenntnisse:** Sie werden nur als eigene Datei in `regeln/` festgehalten (Kern, Abschnitt „Gedächtnis“); der externe Auto-Memory-Ordner wird nicht mehr gefüttert.

**Verwandt:**
- `regeln/bevor-ein-bau-plan-an-hans-geht/feedback_zwei_ebenen_immer_im_hauptchat.md` (AGENTS.md „Laien-Sprache zuerst“)
- `regeln/vor-jedem-bau-schritt-ueberhaupt/feedback_autonomy_level.md`
- `regeln/bevor-ein-bau-plan-an-hans-geht/feedback_antwort_in_plan_nicht_rueckfrage.md`
- `regeln/bevor-ein-bau-plan-an-hans-geht/feedback_plan_kompaktheit.md`
- `regeln/waehrend-ein-helfer-laeuft-oder-zurueckkommt/feedback_disziplin_pflege.md` (analoge Hans-Direktive 2026-05-28 — keine Popup-MC)
- `regeln/bei-test-empfehlungen-fuer-hans/feedback_keine_test_erinnerungen.md` (analoge Strenge — etwas was Hans nicht im Hauptchat will, wird auch nicht als Option angeboten)

**Herkunft (Entscheidung mit Begründung, 2026-05-28):**
Hans-Direktive 2026-05-28 abends (wörtlich): „Grundsätzlich. Ich will keine technischen Vorschläge wie a mehr haben. Das sollst du von selbst machen. Ich weiß nicht mal was das bedeutet. Wenn das Sinn macht, dann mach es halt. Das braucht mehr als ein Memory, weil das systemisch nervt."

- ~~**Auto-Memory**~~ (eingefroren, Hans 2026-09-09): neue Erkenntnisse nur noch als eigene Datei in `regeln/` (Kernel §Gedächtnis); der externe Ordner wird nicht mehr gefüttert.
Alte Beschriftung des Mess-Stab-Absatzes: „**Mess-Stab verschärft 2026-05-28:**“

Vorher-Wortlaut der Stop-Zeile (W6-E1b 2026-11-30; „Persona-Schutz“ ist der alte Name des Halts bei Kürzung über 50 %, heute Löschungs-Tor im Kern; Konzept-Drift steht in der Halte-Liste des Kerns nicht als eigener Halt): „Bei Konzept-Drift, Persona-Schutz, >50%-Cut: HARTER STOP + Hans-Klärung (AGENTS.md P0).“
Vorher-Wortlaut zu „änderte“ (W6-E1 nach Audit R1, 2026-11-30): „… bei einer Konzept-Drift, die ein Ziel-Karten-Feld änderte: HARTER STOP …“; angeglichen an Halte-Liste (5) im Kern („ändern würde“).

Vorher-Wortlaut einer Routine-Tech-Zeile (W6-E3b 2026-11-30; abgelöst, es gibt keinen Skill-Cache und keine Junction mehr, Beleg `regeln/bei-skill-edits/feedback_skill_edit_braucht_explizite_anweisung.md`, Abschnitt „Der eine reale Skill-Ort“): „- Skill-Cache-Sync wenn Junction es nicht abdeckt“
Aus dem Regelteil hierher verschoben (W7-E2 2026-12-01): Beschriftungen „**Verschärfung hier:**“ (jetzt „**Hier gilt:**“) und „**Mess-Stab (verschärft):**“ (jetzt „(Verstoß)“, Ausnahme (a)) · „Kernel §Gedächtnis“ (Kern-Abschnitt heißt „Gedächtnis“, Ausnahme (c)) · Ich-Form „Wenn ich auch nur einmal …“ und „→ das ist Memory-Verstoß“ (Ausnahme (a), jetzt „ist das ein Verstoß gegen diese Regel“) · Kern-Zeiger `AGENTS.md:72` an der Zeile „Working-Tree-Sync“ ergänzt (Ausnahme (e)).
Zusatz am 2026-12-02 (W8), Grund: F4: der Satz „macht der Router von selbst“ nennt nicht, wer ausführt; Kern `AGENTS.md:80`: Werkzeuge bedienen (Landen, Merge, Skript-Läufe) ist Anstoßen, Bauen geht an einen Subagent
Abgelöst am 2026-12-02 (W8), Grund: F1: Kern `AGENTS.md:17` (Halt (2)) nimmt eigene, nie versionierte Wegwerf-Dateien im eigenen Ticket-Ordner „auch vom Löschungs-Tor“ aus (`sed -n 17p AGENTS.md`); Klassen-Variante „Löschung“ ohne Ausnahme, gleiche wie Stapel 6 Datei 3; alter Wortlaut: „Beim Löschungs-Tor (>50%-Cut und jede Löschung statt Verschiebung) und bei einer Konzept-Drift, die ein Ziel-Karten-Feld ändern würde: HARTER STOP + Hans-Klärung (AGENTS.md P0, „Draft-first + Löschungs-Tor“).“
Abgelöst am 2026-12-02 (W8), Grund: F1/F6: Wächter `scripts/hooks/stash_block.py:16-20,72` sperrt nur Schreib-Formen, `list`/`show`/`-h` bleiben erlaubt; die Schwesterregel `feedback_kein_git_stash_2026-09-11_claude-ext.md` sagt seit W8 „in keiner schreibenden Form“, „in keiner Form“ hier widersprach ihr (Audit Gruppe 2 Runde 1); alter Wortlaut: „- Git-Pull-/Fetch-Routine wenn klar was passieren soll (Stash ist in keiner Form erlaubt, `feedback_kein_git_stash`)“
Abgelöst am 2026-12-02 (W8), Grund: Klassen-Sweep (b): der Satz verlangte die Dokumentation jeder Routine-Tech-Handlung im Bericht, der Kern begrenzt den Stopp-Inhalt auf Wirkung auf Ziel, Umfang oder Ergebnis (`sed -n 118p AGENTS.md`) und lässt stille Routine lautlos laufen (`sed -n 34p AGENTS.md`: „läuft lautlos, nie als Entscheidung im Chat“); alter Wortlaut: „Im Bericht hinten kurz dokumentieren was passierte (1 Satz, Laien-Sprache: „Branch nach dem Push aufgeräumt").“
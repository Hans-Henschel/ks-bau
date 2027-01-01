---
name: Bau-Weg — Ticket-Sitzung, Graph zuerst, Grundregeln, Steuerung
description: "[P1] Ein Bau-Weg (Ticket-Sitzung, Graph zuerst, Hand-Weg nur Ausweich); Exit nur mit Post-Condition, unbekannter Code = FAILED_UNKNOWN; Profil steuert den Lauf"
metadata:
  type: regel
lagen:
  - Vor jedem Bau-Schritt überhaupt
  - Bei Konzept- und Planungsarbeit
bindung: P1
maschinell geprüft: ""
---

# Bau-Weg — Ticket-Sitzung, Graph zuerst, Grundregeln, Steuerung

Der Bau läuft in dieser kanonischen Reihenfolge, werkzeugneutral (Claude Code, OpenCode, Codex, jedes weitere CLI). Wo ein Exit-Code nicht belegt ist, steht eine benannte Lücke, kein geratener Wert. Ein Nicht-Claude-Router fährt den Bau allein aus dieser Regel und den Phasen-Regeln (Plan-Gegencheck, Preflight/Dispatch, Audit-Tor/Landung, Session), oder er stoppt sauber fail-closed. Die IDs der Zustandstabellen bleiben als feste Anker erhalten.

Jede Zustandszeile ist so geschrieben, dass ein Router ohne Zusatzwissen (a) den nächsten Befehl kennt, (b) weiß, was jeder Rückgabewert bedeutet, (c) den Post-Zustand kennt und (d) weiß, ob er bei Abbruch neu ansetzen darf oder eskalieren muss.

## Ein Weg: die Ticket-Sitzung

Es gibt genau einen Weg: die Ticket-Sitzung im Wegwerf-Ordner. `python scripts/orca_ticket.py auf <nr>` legt den Ordner `<Hauptordner>.worktrees/<nr>` oder am neuen Ort `<Ort>/ks-bau/<nr>` (`docs/referenz/REFERENZ_Wurzel-Vertrag.md`, „Alter und neuer Ort“) mit dem Zweig `ticket/<nr>-<kurz>` über Orca an und startet die Sitzung; `python scripts/ticket_sitzung.py landen <nr>` landet ihn per Pull-Request über die Mergify-Warteschlange (`welle_merge.pr_landen`, Regel „Audit-Tor, Landung, Abschluss"). Es gibt keine Sperrtafel, keinen Claim und keinen lokalen Schreibweg; der Stand steht nur am Issue. Der Fremd-Weg (`projekt:`-Marke, Werkstück) läuft über `orca_ticket.py auf <nr>`.

`landen` fährt im Bau-System keinen lokalen Testlauf der Bau-Auswahl, der Vortest `ks-vortest` läuft am PR (Modul-Docstring von `scripts/ticket_sitzung.py` und Meldung in `_pruefreihe() in scripts/ticket_sitzung.py`). Einen Beweis-Lauf für neue Tests fährt das Rot-Tor: `landen` ruft nach dem Rebase und vor dem PR `rot_tor_pruefen() in scripts/rot_tor.py`, der Test-Knoten des Graphen nach grünem pytest `rot_tor_graph() in scripts/rot_tor.py` (aus `test_node() in scripts/graph_prototype_w_graph2.py`); verlangt wird: neuer Test auf der Basis rot, auf dem Kopf grün. Fremd-Projekte (`ks-projekt.json`, Fremd-Werkstück) sind ausgenommen. Rot-Tor-Exit `2` ist ein Mangel (im Graphen wie ein roter Test), Exit `3` nicht prüfbar (im Graphen `PRUEF_INFRA_ROT_TOR`, ein Mensch entscheidet); Einzelheiten: `docs/tech/scripts/10d_2_graph_starter.md`, `docs/tech/scripts/11c_ticket_sitzung.md`. Wo der Testlauf stattfindet, wann er bei reinen Doku-Änderungen entfällt, wann ein roter Test anhält und was der Notweg ändert, steht in `regeln/bei-auditor-lauf-pruefung/regel_audit_tor_landung_abschluss_2026-11-15_ticket-1978.md`, Phase LANDUNG, Schritt 3. Unberührt bleiben der Last-Probelauf einer neuen Testdatei und die Messvorgabe der Testbau-Regel (`pytest <datei> --durations=10`; Regel „Testbau — harte Regeln H1-H7").

Bauer und Helfer testen lokal nur die Tests der geänderten Dateien; die volle Reihe ist Sache der CI. Ein lokaler Komplettlauf geht mechanisch durch die Lastsperre (Stelle `ci`, Quelle `pytest_lokal`) und wartet dort wie jeder andere.

## Scope — drin und draußen

**Drin (lasttragender Kern):** Ticket-Start → Plan-Prüfungen → Preflight-Tore und Brief → Bau-Dispatch → Audit-Tor (als hartes Gate, nicht als Audit-Mechanik) → Landung. Kern-Skripte: `orca_ticket.py` (`auf`), `ticket_sitzung.py` (`wieder` · `landen`), `graph_starter.py` (Graph-Start), `kontra.py`, `gegencheck.py` (Plan-Gegencheck und Audit), `gate_vorflug.py`, `brief_preflight.py`, `build.py`/`cli_adapter.py` (Bau), dazu die von `landen` gerufenen `beispiel_vergleich.py` und `welle_merge.py` (`pr_landen`).

**Drin — Sitzungs-Nebenkette** (gleiche Vertragsform, nicht die Bau-Kette): Sitzungs-Start, Sitzungs-Ende und Wiedereinstieg; der Start läuft über `scripts/orca_ticket.py auf`, Landen und Wiedereinstieg über `scripts/ticket_sitzung.py`; sie stehen als `WFB-SESSION-START` / `WFB-SESSION-END` / `WFB-REHYDRATE` in der Regel „Session-Start, Session-Ende, Rehydrate".

**Draußen (eigene Stränge):**
- **Neutraler Auditor-Weg:** `gegencheck.py` fährt die Prüfer der Stufe parallel (leicht ein freigegebener Prüfer, mittel und schwer zwei aus zwei Familien; `regel_pruef_stufe`) (ab W3, siehe `regel_pruef_stufe` „Wirksam ab") und liefert das Urteil im Exit-Code (`WFB-AUDIT-02`). Diese Regel beschreibt nur das harte Tor (`audit_escalation_required`), nicht, wie ein Audit inhaltlich läuft.
- **Hygiene-Checks 2–26 (ohne 4, 7, 9, 14, 15, 16, 23)** (`hygiene_checks.py`, `docs/tech/SCRIPTS.md` §5): `--checks` (Komma-Liste; Default die Liste `DEFAULT_CHECKS`, `scripts/hygiene_checks.py:2950-2951`) fährt sie aus einer Hand. Kein eigener Bau-Skript-Vertrag: sie melden, sie blocken nichts.
- **Brief-Komposition** (`ks-brief-build`): das Formulieren und Urteilen (Auftrag texten, Reminder destillieren, Konzept-Zitate wählen, Relevanz einschätzen) ist reines Modell-Denken. Die mechanischen Teile tragen Skript-Verträge in `brief_preflight.py`: Memory-Lookup (`WFB-PRE-07a`), Auftrags-Skelett (`WFB-PRE-07b`), Self-Check (`WFB-PRE-07c`; hart nur #9 Pflicht-Abschnitte und #19 Abgenommene Beispiele, Rest Hinweis) und die Cross-Grep/Mockup-Tore (`WFB-PRE-07d`, `07e`).

## Grundregeln (gelten für jeden Zustand)

### Fail-closed

- **Exit `0`** zählt nur als „weiter", wenn die dazugehörige Post-Condition belegt ist (Artefakt existiert, Hash passt, Zweig steht; pro Zustand in der Tabelle). Ein Werkzeug darf nicht allein aus „der Prozess ist ohne Crash zurückgekommen" auf Erfolg schließen.
- **Exit `2`** ist, wo im Contract belegt, die Eskalations-/Handoff-Kennung (Gate-Deny, Formmangel, Konflikt oder Test rot beim Landen): anhalten, dem Router die Eskalation zeigen, nicht automatisch retryen.
- **Jeder andere Code, jedes Signal, jeder Timeout, jeder fehlende oder unparsbare Status ist `FAILED_UNKNOWN`.** Keine Folge-Mutation, kein Auto-Retry, keine Annahme über den Teilzustand. Das gilt auch für Codes, die ein Skript global definiert, aber für den aufgerufenen Subcommand nicht belegt sind: ein Code, der nicht für diesen Subcommand nachgewiesen ist, wird wie unbekannt behandelt.

### Trennlinie Werkzeug / Verdrahtung — wie ein Bau geschnitten wird

**Was Arbeit tut, ist ein Werkzeug — allein baubar, allein benutzbar, allein prüfbar.** Die Automatik (Graph, Kette, Aufruf-Schicht) bekommt davon nur einen **dünnen Knoten**, der es aufruft. **Damit sich das Werkzeug allein prüfen lässt, sind ein Werkzeug und sein Knoten im Regelfall zwei Bauten statt einem.** Liegt beides in einer Etappe, lässt sich das Werkzeug nicht allein prüfen: der Prüfnachweis hängt dann an der Automatik, und ein Fehler in der Verdrahtung sieht aus wie ein Fehler im Werkzeug.

### Resume-Regel

Bei einem Resume (nach Absturz, Neustart, Chat-Wechsel) werden im Regelfall **HEAD, Zweig, Stand am Issue und Artefakt-Hashes frisch aus den Ist-Artefakten gelesen** statt aus einer erinnerten „letzter Schritt war X"-Notiz, damit kein veralteter Stand weiterläuft. Grund: Erinnerte Notizen sind Datenquellen und können veraltet sein (`AGENTS.md` §„Weitere P0-Regeln“).
- `python scripts/ticket_sitzung.py wieder` → Rolle, jüngste Stand-Notiz am Issue, Kommentare seit der Notiz und Ordner-Stand frisch lesen.
- Der Bau-Dispatch hat **keinen** persistenten Job-Status: nach einem Abbruch wird der Lauf neu gestartet, nicht fortgesetzt, und das Ergebnis frisch geprüft (liegen die erwarteten Dateien im Ziel?). Während eines Laufs führt der Adapter einen lauf-lokalen Zustand (`arbeitet` | `steht` | `blockiert`) in einer Puls-Datei; er stirbt mit dem Lauf und ist kein Resume-Anker.
- Abgrenzung: Der **Abbruch** eines Bau-Dispatch-Laufs heißt neuer Lauf. Der **geplante Halt** des Bau-Graphen an einem Hans-Tor ist kein Abbruch, sondern ein vorgesehener Ausstieg mit Merkzettel (die Pause-Datei, Regel „Lauf-Protokoll und Prüf-Runden-Buch"); nur an dessen Halte-Stelle darf ein Folgelauf wieder aufsetzen. Wiederaufsetzen nach einem Absturz bleibt draußen.
- Git-`HEAD`/Branch-Zustand frisch prüfen (`git status --short`, `git rev-parse HEAD`), bevor ein weiterer Schritt der Kette angestoßen wird.

### Werkzeug-Weg im Prüf-Auftrag (gilt für `WFB-KONTRA-01`, `WFB-PLAN-01`, `WFB-AUDIT-02`; für `WFB-TREUE-01` gilt allein der Zwei-Papier-Lesevertrag)

Das Lese-Werkzeug eines Prüfers **kann an der Arbeitskopie enden**: Ein Zugriff darüber hinaus wird dort **abgelehnt, sofern der Pfad nicht ausdrücklich freigegeben ist** — wörtlich `permission requested: external_directory (…); auto-rejecting` (Belege: `docs/befunde/MEMO_Pruefer-Ausfaelle.md:110`, Akten `docs/befunde/ausfaelle/`); der Werkzeug-Aufruf scheitert, und der Lauf endet häufig ohne Urteil. Bei `opencode` steht `permission.external_directory` in `opencode.json` heute auf `'*': 'allow'` mit sechs benannten Pfad-Mustern; die Ablehnung hängt vom Werkzeug ab.

**Wer einen Prüf-Auftrag schreibt, der außerhalb der Arbeitskopie messen soll, gibt den Kommandozeilen-Weg ausdrücklich vor** und benennt, welche Belege innerhalb liegen. Fehlt das, ist der Auftrag für den Prüfer unerfüllbar; der Ausfall ist dann ein **Auftraggeber-Fehler und kein Modell-Ausfall** und kommt nicht als solcher in die Befundreihe.

## Choreografie-Übersicht

**Geltung:** Graph zuerst gilt in jeder Ticket-Sitzung an einem Standort mit Graph, heute dem Bau-System-Standort. `scripts/graph_starter.py` verweigert außerhalb eines Ticket-Ordners den Start. Das gilt für Choreografie, Zustandstabellen und die Schnittstellen-Regel einschließlich der Stationstabelle; deren Graph-Spalte beschreibt nur den Graph-Weg.

**Der erste Weg im Geltungsbereich ist der Graph-Start** (`python scripts/graph_starter.py …`). Das Bild zeichnet den **Hand-Weg** (Ausweichweg). In einer Ticket-Sitzung deckt der Graph alles vom Plan bis zur Landung außer Ordner und Zweig (`orca_ticket.py auf`) und Brief vor dem Start; `Uebergabe.md` füllt die Sitzung, sonst endet der Lauf vor der Landung mit Exit 1.

```
AUF ──▶ PLAN-PRÜFUNGEN ──▶ PREFLIGHT ──▶ DISPATCH ──▶ AUDIT-TOR ──▶ LANDUNG
 │            │                │            │             │            │
 │            │                │            │             │            └─ ticket_sitzung.py landen <nr>:
 │            │                │            │             │               Formblock → fetch + rebase →
 │            │                │            │             │               PR (welle_merge.pr_landen) → Vortest-Vor-
 │            │                │            │             │               prüfung beim Einreihen → Mergify-
 │            │                │            │             │               Warteschlange → Nachzug des Hauptordners
 │            │                │            │             └─ audit_escalation_required (hartes Tor)
 │            │                │            └─ build.py --cli/--model/--task-file/--out-dir (Datei-Bau)
 │            │                │               bzw. cli_adapter.py run (Delegation an eine fremde CLI;
 │            │                │               Lauf-Zustand wird beobachtet, Wiederaufsetzen gibt es nicht)
 │            │                └─ gate_vorflug.py (frisch/sauber) + brief_preflight.py (self-check)
 │            └─ kontra.py run → kontra.py treue → gegencheck.py --pruef-art plan (Phase PLAN-GEGENCHECK)
 └─ orca_ticket.py auf <nr> (Orca-Ordner + Zweig ab origin/main, keine Sperre); Wiedereinstieg: ticket_sitzung.py wieder
```

Jeder Pfeil ist in den Phasen-Regeln als Zustandstabelle mit Exit-Code-Matrix ausbuchstabiert.

**Phase PLAN-GEGENCHECK (vor dem Bau; Router-Disziplin, kein Sperr-Tor):** Im Graph-Geltungsbereich fährt der Graph diese Stationen; von Hand lautet die Kette `WFB-PLANDOC-01` → `WFB-FVE-01`/`WFB-KONTRA-01` (`kontra.py run`) → `WFB-TREUE-01` (`kontra.py treue`, begrenztes Zwei-Papier-Lesen) → `WFB-PLAN-01` (`gegencheck.py --pruef-art plan`) → Plan sichtbar machen (bei der Abnahme eines Regel-Drafts mit h4 `an`: Vorlage an Hans mit Go; bei `semi`/`aus`: Diff sichtbar und Protokoll-Zeile statt Go; der Graph-Weg weist einen Regel-Draft bei h4 `an` oder unlesbarer Tafel ohne `--steuer-profil vor_bau` ab und hält mit ihm vor dem Bau, bei `semi`/`aus` baut er ohne Draft-Go und schreibt die Protokoll-Zeile, `scripts/graph_starter.py:2010-2020` und `:2146-2168`; angekündigte Löschung oder Schnitt über 50 % braucht weiter `--regel-go`). Die Stationen sind dieselben; nur der Weg ist ein anderer.

Die Wege-Suche-Pflichtfrage des Plan-Gegenchecks (`WFB-PLAN-01`) prüft Grund · Messlage · Messschritt der Ausschlüsse vor und in der Planung, auch für Wege, die schon vor dem Plan ausgeschieden sind und in dessen sichtbarer Liste stehen. „Ungemessen" allein begründet keinen Ausschluss: zuerst untersuchen oder „Messweg fehlt" offen benennen. Beanstandet wird ein unbegründeter Ausschluss, nicht bloß eine fehlende Detailbeschreibung; der Prüfer benennt die falsche Ausschlussbehauptung mit Fundstelle und warum sie falsch ist. Dieser konkret begründete Einwand bindet wie andere Plan-Einwände nach Regel 4/5; es entsteht weder ein weiteres Tor noch eine zusätzliche Prüfrunde. Dieselbe Pflichtfrage prüft den Beseitigungs-Aufwand eines Hindernisses (Regel „Plan-Gegencheck — Ablauf", Evidenz-Maßstab, Absatz „Hindernis und Aufwand"): Beanstandet wird nur ein konkret genannter Weg, den der Plan wegen eines Hindernisses verwirft, wenn (a) der Plan den Beseitigungs-Aufwand nicht nennt oder als ungemessen stehen lässt, ohne Messschritt und ohne offen benanntes „Messweg fehlt", oder (b) die Beseitigung nach Abwägung billig wäre und der Plan den Weg ohne Nutzen-Vergleich verwirft, also allein über das Hindernis; ohne konkret genannten Weg gibt es kein NO-GO.

**Frische vor dem Bau:** Der Zweig zweigt bei `orca_ticket.py auf` von `origin/main` ab; main-Drift seither löst `ticket_sitzung landen` mit `git fetch` + `git rebase origin/main`; den Testlauf nach dem Rebase regelt die Landungs-Regel (`regel_audit_tor_landung_abschluss…`, Phase LANDUNG, Schritt 3).

**Stationstabelle — läuft im Graphen / bleibt Hand:**

| Station | Läuft im Graphen | Bleibt Hand |
|---|---|---|
| Plan schreiben | ja, nur mit Plan-Auftrag | ohne Auftrag: Autoren-Arbeit (`WFB-PLANDOC-01`) |
| Fremdlösung (Beschaffung) | — (geprüft im Vorfeld) | Nachweis im Plan-Doc **vor** Kontra, Beschaffung durch read-only Subagent (`WFB-FVE-01`) |
| Kontra / Treue | ja, wenn im gewählten Teil | — |
| Antworten auf offene Punkte, Urteil über ein NO-GO mit Begründungstext | ja: der Antwort-Halt hält an | Antworten und, bei NO-GO-Text, das Urteil je Prüfer als Nachtrag in den Prüf-Kommentar der Station schreiben (`python scripts/ticket_sitzung.py pruefung <nr> --kommentar <id> --antwort-datei <datei>`); der Plan wird dafür nicht geändert, eine inhaltliche Plan-Korrektur ist eine neue Fassung: das Set |
| Plan-Gegencheck | ja, wenn im gewählten Teil | — |
| Freigabe | ja, nach dem Plan-Gegencheck, wenn er im Teil läuft; sonst bindet der Start den Plan-Prüfwert | nur bei einem Regel-Draft Dein Go vor dem Bau (nur bei h4 `an`, im Hand-Weg wie im Graph-Weg; bei `semi`/`aus` Diff sichtbar und Protokoll-Zeile; angekündigte Löschung oder Schnitt immer mit `--regel-go`) |
| Ticket-Ordner und Zweig anlegen | — | vor dem Start: `python scripts/orca_ticket.py auf <nr>` |
| Brief / Auftragstext | Eingabe, kein Schritt | Brief-Build **vor** dem Start |
| Bau / Commit / Test | ja | — |
| Prüfen / Audit | ja, wenn im gewählten Teil; bei fehlendem/unlesbarem Bericht: Teil-Ende vor `abschluss_node`; offene Prüf-Hinweise sperren nicht, der Router sichtet sie nach der Landung (`WFB-AUDIT-00`) | auf dem Ausweichweg; bleibt nach Code-Bau Pflicht |
| Abschluss / Merge / Veröffentlichen | ja: `ticket_sitzung landen` als letzter Knoten; bei fehlendem/unlesbarem Bericht: Teil-Ende vor `abschluss_node`; offene Prüf-Hinweise sperren nicht, der Router sichtet sie nach der Landung (`WFB-AUDIT-00`) | `Uebergabe.md` füllen; nach einem benannten Ende: `ticket_sitzung landen` von Hand |

### Ausweichweg — der Weg von Hand als Regel

Diese Regel gilt nur im Graph-Geltungsbereich.

**Versagt der Graph, fährt das Set nach *einer* Wiederholung von Hand weiter, ohne anzuhalten.** Vorher trägt es den Ausfall mit `python scripts/befunde.py add-befund` in die Graph-Akte ein; scheitert der Graph an der Landung (`landen`, Rebase, GitHub-Prüfung), gehört der Eintrag mit `--akte ticketweg` in die Ticket-Weg-Akte; tritt der Ausfall nur an einem Fremd-Projekt auf, gehört er mit `--akte fremdrepo` in die Fremdrepo-Akte (Ursachen-Test im Akten-Kopf). Pflicht und Ort stehen im Kern (`AGENTS.md`, Abschnitt „Prozess-Gates") samt `docs/befunde/MEMO_Graph-Betriebsbefunde.md`, Abschnitt „Wie eintragen". Den Ausfall nennt das Set in der Stopp-Zusammenfassung als „Ausweichweg: …"; einen zweiten Vermerk gibt es **nicht**.

Der Hand-Weg im Ticket-Ordner endet mit `python scripts/ticket_sitzung.py landen <nr>`; Plan-Prüfungen und Audit gelten unverändert.

**Kein Ausweichweg ist:** das Bau-Go umgehen, eine Prüfung überspringen, den Ausfall stillschweigend übergehen. Bleibt nach der Wiederholung kein Weg, gilt **Halt (5)** unverändert (`AGENTS.md`, Abschnitt „Halte-Liste", Punkt (5)) — der Ausweichweg ersetzt ihn nicht: Halt (5) fragt „gibt es nach einer Wiederholung noch einen Weg?", der Ausweichweg ist die Antwort „ja, von Hand". Ändert der Hand-Weg den Umfang der Welle, ist das kein Halt: das Set macht es sichtbar und markiert es (Kern-Regel „Scope-Änderung ist sichtbar und muss markiert werden"); alle Halte der Halte-Liste gelten unverändert.

### Steuerung — das Profil wählt die Halte

**Genau ein dynamischer Halt, statische Halte allein aus dem Profil.** Der Antwort-Halt hält an zwei Stellen desselben Knotens: nach der Treue, wenn Kontra-Angriffe oder Treue-Lücken offen sind, und nach dem Plan-Gegencheck, wenn ein Prüfer NO-GO mit Begründungstext gemeldet hat und weder ein bindendes NO-GO noch ein Vorfeld- oder Freigabe-Block vorliegt — bei einem bindenden NO-GO oder einem Vorfeld- oder Freigabe-Block endet der Lauf stattdessen mit seiner Meldung. Am Halt urteilt das Set je Prüfer (nach `WFB-PLAN-01` Regeln 3-5 und 10): benennt der Text eine falsche Aussage und bindet ihre Klasse in der Prüf-Stufe des Tickets (`regel_pruef_stufe`; ab W3, „Wirksam ab"), bindet er und der Plan wird überarbeitet oder die belegte Gegenposition geht nach Regel 10 an Hans (Kern Halt (5): als Vorlage nur, wenn sie ein Ziel ändern würde oder Nicht-Rückholbares auslöst, sonst als Ausweis in der Bilanz, `AGENTS.md` §„Halte-Liste“); verlangt er nur Detailtiefe, bindet er nicht und das Set setzt mit --fortsetzen go fort, nachdem sein Urteil je Prüfer als Vermerk nach Regel 11 steht. Der Halt ist nicht abwählbar (Beweislast) — das ist **kein** Hans-Go. Alle statischen Halte stehen in `config/steuer_profil.json`; Vorgabe ist keiner; wer vor dem Bau anhalten muss (Regel-Draft), startet mit `--steuer-profil vor_bau`. Ein zweiter dynamischer Halt ist nicht vorgesehen. Das Teil-Ende des Graphen bei fehlendem/unlesbarem Prüf-Bericht (`WFB-AUDIT-00`) ist kein Halt (Exit 0, keine Marke, nach Lesen des Rohbefunds Neustart mit `--von landung`). Lesbare offene Hinweise werden vor der Landung am Ticket gesichert und danach gesichtet. Der Graph ist eine Maschine: Er fährt den Teil, den der Router beim Start nennt (`--von`, `--bis`; ohne Angabe alles), und meldet das Ausgelassene laut. Welcher Teil gilt, entscheidet der Router nach der Tafel; die Prüf-Pflichten des Kerns gelten unverändert, ihre Erfüllung trägt der Router. `--vorfeld-tor aus` ist Kurzform für `--von bau`. Profilnamen: `docs/tech/SCRIPTS.md` `10d-2`; Vorgabe (ohne `--steuer-profil` gilt `standard`, `scripts/graph_starter.py:3118-3122`) und Fortsetzen (`--fortsetzen go:<plan_fp>`): `config/steuer_profil.json` und `docs/tech/scripts/10d_2_graph_starter.md`; Verhalten: `scripts/graph_teile.py`.

| Lage | Teil | Prüf-Stufe | Warum |
|---|---|---|---|
| Substanzieller Plan | Voll-Lauf | Plan-Gegencheck und Audit nach Stufe | `WFB-PLAN-01` Regel 1 |
| Unter-Ticket, das ein geprüftes Stück des Eltern-Plans ausführt | `--von bau`, Eltern-Plan als `--plan-doc` | Audit nach Stufe | kein eigener Plan (Regel „Ticket-Start, Auftrag, Delegator (Manager und Planer)") |
| Einzel-Welle ohne Konzept, Plan substanziell | Voll-Lauf, `--konzept-doc keins` | Plan-Gegencheck und Audit nach Stufe | Bei `--konzept-doc keins` überspringt der Graph den Treue-Prüfmotor nur, wenn die Ziel-Karte des Hauptplans „entfällt, Stufe klein“ trägt, und nennt den Grund sichtbar (`treue_entfaellt_grund`); andernfalls ist die abgenommene Ziel-Karte des Hauptplans die Grundlage der Treue, fehlt die Ziel-Karte, bricht der Lauf laut ab; ein Teil-Lauf ohne Station `treue` führt sie ebenfalls nicht; Kontra und Plan-Gegencheck gelten |
| Einzel-Welle unter der Schwelle von Regel 1 | `--von bau` | Audit nach Stufe | keine substanzielle Plan-Arbeit |
| Neulauf nach NO-GO oder Prüfer-Ausfall am Plan-Gegencheck | `--von gegencheck`, bei wartendem Halt mit `--halt-verwerfen` | Plan-Gegencheck nach Stufe | Kontra genau einmal pro Plan, neue Fassung: alle Prüfer der Stufe neu (Regel 7) |
| Neulauf nach überarbeiteter Fassung, Plan bekam ein Bauteil, das Kontra nie sah | `--von kontra` | Plan-Gegencheck nach Stufe | zweiter Kontra-Lauf nur bei Zuwachs (`WFB-KONTRA-01` Bedingung 2) |
| Neulauf nach überarbeiteter Fassung, Bauteil gestrichen oder Ziel geändert (kein neues Bauteil) | `--von treue` | Plan-Gegencheck nach Stufe | Kontra läuft genau einmal pro Plan; Streichen löst keinen zweiten Lauf aus |
| Neulauf nach überarbeiteter Fassung, reine Korrektur | `--von gegencheck` | Plan-Gegencheck nach Stufe | Kontra und Treue lagen schon vor |
| Neulauf nach Ausfall der Treue | `--von treue` | Plan-Gegencheck nach Stufe | Kontra lief schon |
| Reparatur mit klarem Ziel, kein substanzieller Plan | `--von bau` | Audit nach Stufe | wie Einzel-Welle |
| Bau lag schon, nur Audit und Landung | `--von test` oder `--von pruefung` | Audit nach Stufe | Audit nach Code-Bau bleibt Pflicht |

Die Spalte „Prüf-Stufe" (ab W3, siehe `regel_pruef_stufe` „Wirksam ab") nennt, welche Tore im gewählten Teil der Stufe des Tickets folgen (Prüferzahl und Einwand-Schwelle, Regel „Prüf-Stufe"); die Stufe wählt nie den Teil und schaltet weder Kontra noch Treue ab.

Die drei Fälle „Neulauf nach überarbeiteter Fassung" überschneiden sich nicht; trifft mehr als einer zu, gilt der obere (Vorrang von oben nach unten).

Endet ein Teil mit Code-Bau vor der Station `pruefung`, schuldet das Set das Audit (nächster Teil oder Hand-Weg). Für einen Regel-Draft bei h4 `an` gilt das Go auch hier: `--steuer-profil vor_bau`, sobald `bau` im Teil liegt.

## Zustandstabellen

Die Zustandstabellen der Phasen stehen in den Phasen-Regeln: Plan-Gegencheck (`WFB-PLANDOC-01`, `WFB-FVE-01`, `WFB-KONTRA-01`, `WFB-TREUE-01`, `WFB-PLAN-01`), Preflight/Dispatch, Audit-Tor/Landung und Session. Wer eine Phase anwendet, öffnet die zugehörige Regel; die Kurzfassung im Kern ist nicht vollständig.

Abweichung vom Regelfall der Hinweis-Teile (Trennlinie Werkzeug / Verdrahtung, Zeile 48, und erster Satz der Resume-Regel, Zeile 52) mit Grund offen ausweisen (`regel_hinweis_statt_grenze`); alle übrigen Teile bleiben wörtlich, ausdrücklich auch die Folgeabsätze der Resume-Regel (Zeilen 53-56: `wieder`-Aufruf, Bau-Dispatch ohne Job-Status, Abgrenzung des Abbruchs gegen den geplanten Halt, Prüfung von `HEAD` und Zweig) und damit die Grenze gegen Wiederaufsetzen nach Absturz.

**Herkunft (ungeprüfte Praxis, 2026-11-15):**
Abgelöst am 2026-12-20 (#3401, E19 von #3236), Grund: Rot-Tor in `landen` und im Test-Knoten (`rot_tor_pruefen()`, `rot_tor_graph() in scripts/rot_tor.py`); alter Wortlaut: „`landen` fährt im Bau-System keinen lokalen Testlauf, der Vortest `ks-vortest` läuft am PR“ ohne Rot-Tor-Satz. Datum aus dem Dateinamen; erste Aufnahme unter diesem Namen `afcc2b36e0` (2026-11-15). Alter Wortlaut (W6-E3b 2026-11-30): „Der frühere `python scripts/ticket_sitzung.py auf <nr>` (Ordner und Zweig ohne Orca-Eintrag) ist seit E7.11d archiviert (`_archive/scripts/ticket_sitzung_auf_weg_auszug.py`);“ (Absatz „Es gibt genau einen Weg“; `ticket_sitzung.py` kennt kein Unterkommando `auf`).
Abgelöst am 2026-12-01, Grund: `opencode.json` setzt `permission.external_directory` heute auf `'*': 'allow'` (Messung `python -c "import json;print(json.load(open('opencode.json'))['permission']['external_directory'])"`), alter Wortlaut: „Das Lese-Werkzeug eines Prüfers **endet an der Arbeitskopie**. Ein Zugriff darüber hinaus wird **automatisch abgelehnt, sofern der Pfad nicht ausdrücklich freigegeben ist** (`opencode.json`, `permission.external_directory` — heute drei Muster: OpenCodes Temp- und Werkzeug-Ausgabe-Ordner sowie `site-packages`) — wörtlich `permission requested: external_directory (…); auto-rejecting`; der Werkzeug-Aufruf scheitert, und der Lauf endet häufig ohne Urteil." · Regel-Draft-Zeilen: „der Graph-Weg verlangt bis #3056 bei Regel-Drafts weiter `--steuer-profil vor_bau` und hält damit an" · „(Hand-Weg: nur bei h4 `an`; Graph-Weg bis #3056: immer)" (abgelöst: `scripts/graph_starter.py:2109-2168` liest die Tafel `h4`; PR #3100 gelandet, `9f9fc09cae`, 2026-11-29).
Abgelöst am 2026-12-01 (Audit E2 Abschluss), Grund: `scripts/ticket_sitzung.py:2759-2767`, `docs/tech/SCRIPTS.md:119`; alter Wortlaut: „vor dem Landungs-Antrag fährt `landen` den Pflicht-Testlauf aus der Diff-Auswahl.“
Abgelöst am 2026-12-01 (Abschluss R2), Grund: `landen` fährt lokal keinen Testlauf (`scripts/ticket_sitzung.py:2759-2767`); alter Wortlaut im Landungs-Bild: „fetch + rebase → Testlauf →“.
Abgelöst am 2026-12-01 (Abschluss R3), Grund: der PR besteht vor der Vortest-Vorprüfung, die erst beim Einreihen läuft (`scripts/welle_merge.py:1118-1125`, `scripts/ticket_sitzung.py:2887-2906`); alter Wortlaut im Landungs-Bild: „fetch + rebase → (Vortest am PR) → PR (welle_merge.pr_landen) →“.
Abgelöst am 2026-12-01 (W7-E3), Grund: `landen` fährt lokal keinen Testlauf (`scripts/ticket_sitzung.py:2759-2767`, `regel_audit_tor_landung_abschluss…:57`), die Tests laufen in der Warteschlange (`ks-tests`); alter Wortlaut: „main-Drift seither löst `ticket_sitzung landen` mit `git fetch` + `git rebase origin/main`, danach laufen die Tests erneut.“
Abgelöst am 2026-12-01 (W7-E3 F3), Grund: Der erste Satz des Regelteils sagt, was gilt (Schreibregel `regel_regeln_schreiben_kopf_kern_aufnahme…:24`); alter Wortlaut des ersten Satzes: „Diese Regel ist die kanonische Bau-Ablauf-Reihenfolge, werkzeugneutral (Claude Code, OpenCode, Codex, jedes weitere CLI).“
Abgelöst am 2026-12-01 (W7-E3 Audit R1), Grund: Die Zwischenfassung „die Tests laufen danach in der Warteschlange (`ks-tests`), nicht lokal in `landen`“ ließ die Ausnahme für reine Doku-Änderungen aus (`regel_audit_tor_landung_abschluss…`, Schritt 3, `.github/workflows/ks-tests-pc.yml:60`); die Aussage steht nur noch in der Landungs-Regel; alter Wortlaut der Zwischenfassung: „die Tests laufen danach erneut in der Warteschlange (`ks-tests`), nicht lokal in `landen` (Schritt 3 der Landung, `regel_audit_tor_landung_abschluss…:57`).“
Abgelöst am 2026-12-01 (W7-E3 Audit R2), Grund: Der Satzteil nannte die Ausnahme für reine Doku-Änderungen nicht (`.github/workflows/ks-tests-pc.yml:60-61`, `regel_audit_tor_landung_abschluss…:57`); die Landungs-Regel (Phase LANDUNG, Schritt 3) ist die Stelle dafür, hier steht nur der Zeiger; alter Wortlaut des ersten Satzes: „Den Testlauf fährt GitHub in der Warteschlange (`ks-tests`); `landen` fährt im Bau-System keinen lokalen Testlauf, der Vortest `ks-vortest` läuft am PR (`scripts/ticket_sitzung.py:2825-2830`); wann ein roter Test anhält und was der Notweg ändert, steht in `regeln/bei-auditor-lauf-pruefung/regel_audit_tor_landung_abschluss_2026-11-15_ticket-1978.md`, Phase LANDUNG, Schritt 3.“
Abgelöst am 2026-12-02 (W8), Grund: F2: Zeilenzeiger zeigte ins Leere (`sed -n 2825,2830p scripts/ticket_sitzung.py` = Ende einer Fehlerbehandlung und Kopf von `_papiere_landen`, kein Vortest-Satz); der Satz „kein lokaler Testlauf, Vortest läuft am PR“ steht in `scripts/ticket_sitzung.py:87` (Docstring) und `:3006` (`print("Vortest läuft als GitHub-Prüfung ks-vortest am PR …")`); alter Wortlaut: „`landen` fährt im Bau-System keinen lokalen Testlauf, der Vortest `ks-vortest` läuft am PR (`scripts/ticket_sitzung.py:2825-2830`); wo der Testlauf stattfindet, wann er bei reinen Doku-Änderungen entfällt, wann ein roter Test anhält und was der Notweg ändert, steht in `regeln/bei-auditor-lauf-pruefung/regel_audit_tor_landung_abschluss_2026-11-15_ticket-1978.md`, Phase LANDUNG, Schritt 3.“
Abgelöst am 2026-12-02 (W8), Grund: F2: „Hygiene-Checks 1–5“ und „Default 1–25“ stimmen nicht mit dem Code: `scripts/hygiene_checks.py:2950-2951` `DEFAULT_CHECKS` = [2, 3, 5, 6, 8, 10, 11, 12, 13, 17, 18, 19, 20, 21, 22, 24, 25, 26] und `docs/tech/SCRIPTS.md:41` („Hygiene-Checks 2–26 (ohne 4, 7, 9, 14, 15, 16, 23)“); alter Wortlaut: „**Hygiene-Checks 1–5** (`hygiene_checks.py`): `--checks` (Komma-Liste; Default 1–25) fährt sie aus einer Hand. Kein eigener Bau-Skript-Vertrag: sie melden, sie blocken nichts.“
Abgelöst am 2026-12-02 (W8), Grund: F3: `MEMO_Graph-Lauf_Aufruf-Vorlage.md` liegt nur noch unter `_archive/vorhaben/` (`find . -name MEMO_Graph-Lauf_Aufruf-Vorlage.md` trifft allein `./_archive/vorhaben/MEMO_Graph-Lauf_Aufruf-Vorlage.md`); lebende Stellen: `scripts/graph_starter.py:3118-3122` (ohne `--steuer-profil` gilt `standard`), `config/steuer_profil.json` (Profile `standard`, `vor_bau`, `test`; Fortsetzen mit `--fortsetzen go:<plan_fp>` laut `bezeichnung` von `vor_bau`) und `docs/tech/scripts/10d_2_graph_starter.md`; alter Wortlaut: „Profilnamen: `docs/tech/SCRIPTS.md` `10d-2`; Vorgabe und Fortsetzen: `MEMO_Graph-Lauf_Aufruf-Vorlage.md` §0a; Verhalten: `scripts/graph_teile.py`.“
Abgelöst am 2026-12-30 (#3639 W-AR-7), Grund: die Auditor-Rolle liegt im Archiv des Papier-Repos, Prüfweg nach dem Bau ist das Audit-Tor `WFB-AUDIT-02`; alter Wortlaut: „ `ks-code-auditor` (Claude) bleibt ein optionaler werkzeugeigener Zusatz.“

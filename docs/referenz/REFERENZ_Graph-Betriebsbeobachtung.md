> ⬆ **Übersicht:** [RENOVATION_PLAN](../vorhaben/RENOVATION_PLAN.md) · 🗄 **Bau-Record:** [RENOVATION_ARCHIV](../vorhaben/RENOVATION_ARCHIV.md) · [Konzept](../../_archive/vorhaben/KONZEPT_SYS-GRAPH-INBETRIEBNAHME-01.md) · [Bauplan](../../_archive/vorhaben/BAUPLAN_SYS-GRAPH-INBETRIEBNAHME-01.md) (Ticket `SYS-GRAPH-INBETRIEBNAHME-01` ist `erledigt` (W-DOCARCHIV-W9-2, 2026-10-04); Konzept und Bauplan liegen im Archiv, **dieses Referenz-Doc trägt das Dauerwissen**) · **Park-Register:** [REFERENZ_Park-Register](./REFERENZ_Park-Register.md) (Zeilen PARK-12 · PARK-13)
>
> **Dieses Doc ist die lebende Heimat des Dauerwissens** zu `SYS-GRAPH-INBETRIEBNAHME-01`: die vier Rückweg-Bedingungen (R1–R4), die neun Produktiv-Invarianten und der E2-Aufräum-Pfad (PARK-13) stehen **hier vollständig** — es ist der Fundort für den R8-Befund-Memo-Handoff und die Park-Beobachtung und bleibt aktiv, auch wenn der Bauplan später einmal archiviert wird.

**Stand:** dauerhaft gültig (Referenz — altert nicht) · angelegt 2026-08-18 mit dem Park-Entscheid zu Frage 1 · 2026-08-19 um **PARK-13** (E2-Aufräum-Pfad) erweitert · 2026-08-20 Ticket auf **offen, unter Beobachtung** (Voll-Archiv aufgeschoben)

# Referenz — Graph-Betriebsbeobachtung (Park-Artefakt zu Frage 1 / PARK-12 · und zum E2-Aufräum-Pfad / PARK-13)

> **Wozu es das gibt (in einem Satz):** Als Hans entschied, die vier dauerhaft einstellbaren Graph-Schalter **nicht** an die Profil-Datei anzuschließen, wurde die Idee **geparkt statt weggeworfen** — dieses Doc hält fest, **woran man erkennt**, dass die Streichung eines Tages falsch war und die Schalter doch gebraucht werden.
>
> **Zwei Ebenen:** *Technisch* — Frage 1 aus `SYS-GRAPH-INBETRIEBNAHME-01` (Profil-Anschluss von `--konflikt-tor`/`--freigabe-quelle`/`--uebernahme-tor`) ist gestrichen; dieses Doc trägt die Rückhol-Bedingungen. *Laien* — der Bau-Graph hat Schalter, die man heute bei jedem Start tippt; wir haben beschlossen, sie **nicht** dauerhaft in eine Datei zu schreiben, weil das noch niemand gebraucht hat. Hier steht, was passieren müsste, damit wir diesen Beschluss neu prüfen.

## Was gestrichen wurde — und warum

**Gestrichen:** die vier übrigen Graph-Schalter dauerhaft über die Profil-Datei (`plan/stations_profil.json`) einstellbar zu machen — konkret:

- `--konflikt-tor` (der saubere Fall, Gruppe A),
- `--freigabe-quelle` (Sonderfall, Gruppe B),
- `--uebernahme-tor` (Sonderfall mit `--erwartete-tests`-Kopplung),
- `--produktiv` gehört **nie** in eine Datei (Reißleine, Gruppe C) — auch bei einem späteren Auftauen bleibt er ausgenommen.

**Warum gestrichen — fünf selbst nachgemessene Fakten (2026-08-18):**

| # | Fakt | Beleg |
|---|---|---|
| 1 | Der Profil-Kanal ist gar nicht in Betrieb | `plan/stations_profil.json:3` steht auf `"aktiv": false` — auch die schon gebauten Profil-Kanäle (`test_tor`/`plan_tor`) sind ungenutzt |
| 2 | `--uebernahme-tor` ist von Hans eingefroren | `docs/renovation/memos/MEMO_E4-Uebernahme-Tor_Eingefroren.md:14` (Entscheid 2026-08-06/-10); ein Profil-Anschluss liefe gegen den Einfrier-Entscheid |
| 3 | Die dokumentierte Startzeile trägt die Stellungen schon je Lauf | `docs/renovation/memos/MEMO_Graph-Lauf_Aufruf-Vorlage.md:66-68` setzt `--produktiv`, `--konflikt-tor`, `--freigabe-quelle` an der CLI (`--uebernahme-tor` fehlt dort ohnehin) |
| 4 | Kein Protokoll belegt je einen Lauf, der an einem vergessenen/falsch getippten Schalter gescheitert wäre | Der Schaden, gegen den Frage 1 sichern würde, ist nie eingetreten — Definition von Sicherheitsbau |
| 5 | Gegenprobe: der einzige an der Vorbereitung gescheiterte Lauf scheiterte am **Auftragstext**, nicht an einem Schalter | `plan/protokolle/PROT_2026-08-03_set-r-2.md:11` (4 statt 14 Fundstellen genannt) — stützt den **Starter** (Frage 3), nicht Frage 1 |

**Der Hans-Entscheid (2026-08-18):** Frage 1 streichen, weil belegter Sicherheitsbau (Kontra-NO-GO `zai-coding-plan/glm-5.2`, Mitschrift `plan/temp_reports/SYS-GRAPH-INBETRIEBNAHME-01_kontra_gross_r1.log`) — **aber `geparkt`, nicht `verworfen`**: die Schalter bleiben unter Beobachtung, falls der Graph wieder in reale produktive Nutzung gerät. **Geparkt ≠ Baupflicht.**

## Watchlist — beim realen Betrieb beobachten

> **Diese Liste ruht, solange der Graph nicht produktiv läuft** (heute: `aktiv: false`, keine produktiven Läufe). Sie wird scharf, sobald echte Läufe stattfinden. Jeder Punkt ist so gebaut, dass er an einer **konkreten Stelle** abgelesen werden kann — kein Gefühl.

| # | Was beobachten | Woran erkennbar (konkret) | Was es bedeuten würde | Welche Entscheidung es auslöst |
|---|---|---|---|---|
| **B1** | Scheitert je ein **produktiver** Lauf, WEIL ein Schalter (`--konflikt-tor` / `--freigabe-quelle`) vergessen oder falsch getippt wurde? | Ein PROT-Eintrag oder ein `--state-out`-Ergebnis, dessen Fehler-/Abbruchgrund einen dieser Schalter nennt (falsche Stellung, nicht gesetzt), obwohl der Lauf die Stellung gebraucht hätte | Fakt 4 der Streichung wäre widerlegt — der nie eingetretene Fall ist eingetreten. Die dauerhafte Datei-Stellung hätte ihn verhindert | **Frage 1 neu bewerten** — PARK-12 aufgreifen (Status `wiederaufgegriffen`), den betroffenen Schalter als W2/W3 neu planen. Nicht die ganze Frage 1, nur den belegten Schalter |
| **B2** | Wird `plan/stations_profil.json` je auf `"aktiv": true` gesetzt? | Datei-Diff / git-Historie auf `plan/stations_profil.json` — der Wert `aktiv` kippt von `false` auf `true` | Der Profil-Kanal geht in Betrieb — Fakt 1 der Streichung entfällt. Ein Profil-Anschluss der Schalter wäre dann kein toter Kanal mehr | **Frage 1 neu bewerten**, gemeinsam mit B1: sobald der Kanal lebt, ist der Anschluss der übrigen Schalter wieder eine echte Option |
| **B3** | Wird `--uebernahme-tor` je **aufgetaut** (Einfrieren aufgehoben)? | Ein neuer Hans-Entscheid, der `docs/renovation/memos/MEMO_E4-Uebernahme-Tor_Eingefroren.md` widerruft, oder ein RENOVATION_PLAN-Ticket, das E4 wieder öffnet | Fakt 2 der Streichung entfällt für diesen einen Schalter; der Kopplungs-Einwand (`--erwartete-tests`, `graph_prototype_w_graph2.py:3067-3071`) ist neu zu bewerten | **Nur den `--uebernahme-tor`-Profil-Anschluss neu prüfen** — mit dem Lade-Riegel gegen die `--erwartete-tests`-Falle, den der alte Plan schon skizziert hatte |
| **B4** | Verhalten sich die drei neu **erzwungenen** Fähigkeiten (e1/e2/e3) unter realer Nutzung wie erwartet? | — (nicht hier messen) | — | **Verweis auf die Mess-Welle W3** des Bauplans (§W3). Doppelt nicht ausführen — W3 ist der Ort dieser Messung; hier nur als Querverweis, damit die Beobachtung nicht zweimal geplant wird |
| **B5** | Häufen sich die abgeleiteten E2-Rückkanal-Dateien (`*.e2-runde<N>.md`) in **getracktem** Gebiet an? | `git status` / `git ls-files` zeigt solche Dateien außerhalb des gitignorierten `plan/temp_reports/` (`.gitignore:97`) — `--build-task-file` nimmt jeden Pfad | Der geparkte E2-Aufräum-Pfad wird real relevant (Rückweg-Bedingung R4 des Bauplans) | **Jetzt entschieden (2026-08-19): `geparkt` als PARK-13** — der dedizierte Beobachtungspunkt ist **B6** unten. Hier nicht doppeln |
| **B6** | Wachsen die abgeleiteten E2-Rückkanal-Dateien (`*.e2-runde<N>.md`) real an oder landen sie in **getracktem** Gebiet? (Park-Artefakt zu **PARK-13**) | `git status` / `git ls-files` zeigt `*.e2-runde<N>.md` außerhalb des gitignorierten `plan/temp_reports/` (`.gitignore:97`) — `--build-task-file` nimmt jeden Pfad; **oder** die **W3-Messung** (§W3 des Bauplans) beziffert ein Anwachsen je Auftragstext | Der geparkte E2-Aufräum-Pfad wird real relevant — der Nebeneffekt aus §Eine Frage liegt bei Dir tritt gedeckelt (höchstens sechs je Auftragstext), aber messbar auf | **PARK-13 aufgreifen** (Status `wiederaufgegriffen`) und einen Aufräumer als eigene Welle planen; **wer**: Set-R |

**Nur belegte Punkte.** B1–B3 sind die eigentlichen Rückhol-Bedingungen für Frage 1; B4/B5 sind Querverweise auf schon geplante Beobachtungen (Mess-Welle bzw. der jetzt geparkte Scope-Punkt), damit sie nicht ein zweites Mal aufgesetzt werden; **B6** trägt den geparkten E2-Aufräum-Pfad (**PARK-13**, eigene Park-Felder unten). Kein Punkt ist erfunden — jeder hängt an einer der fünf Streichungs-Fakten oder an einer bestehenden Bauplan-Stelle.

## Die vier Park-Felder (scope_control §2 — dieses Doc trägt sie)

- **Grund:** Frage 1 ist belegter Sicherheitsbau (fünf Fakten oben) — sie sichert gegen einen nie eingetretenen Fall, während der Kanal, den sie verlängert, gar nicht in Betrieb ist. Deshalb jetzt nicht bauen.
- **Nutzen (falls je gebaut):** ein produktiver Lauf könnte die Schalter-Stellungen dauerhaft aus der Profil-Datei ziehen, statt sie bei jedem Start zu tippen — spart den Wiederhol-Tipp und schließt die Tippfehler-Lücke, **sobald** es produktive Läufe gibt.
- **Risiko-wenn-nicht:** solange der Graph nicht produktiv läuft: **keines** (die Startzeile trägt die Stellungen bereits, Fakt 3). Erst bei realer Nutzung könnte ein vergessener Schalter erstmals schaden — genau das fängt die Watchlist (B1) ab.
- **Review-Datum:** **kein festes Datum** — ereignis-getriggert (wie PARK-01…05). Die Liste ruht, bis der Graph wieder produktiv läuft; der Rückhol-Trigger unten ist die Review-Bedingung.

## Trigger / Review

- **Rückhol-Trigger (aus PARK-12):** der Graph geht **wieder in reale produktive Nutzung**. Frühzeichen sind B1 (ein Lauf scheitert an einem Schalter) und B2 (`aktiv: true`).
- **Bis dahin ruht die Liste** — es gibt heute keine produktiven Läufe, an denen sie greifen könnte.
- **Beim Aufgriff:** PARK-12 im [Park-Register](./REFERENZ_Park-Register.md) auf `wiederaufgegriffen` setzen, den neuen Fundort eintragen, den Grund in den zuständigen Bauplan schreiben (nicht nur in einen Commit) — die Regel aus dem Park-Register-Fuß.

---

# PARK-13 — E2-Aufräum-Pfad (Park-Artefakt, angelegt 2026-08-19)

> **Wozu (in einem Satz):** Beim Abschluss von W1+W2 (`SYS-GRAPH-INBETRIEBNAHME-01`, Bau-Go 2026-08-19) hat Hans entschieden, den Aufräum-Pfad für die abgeleiteten E2-Rückkanal-Dateien (`*.e2-runde<N>.md`) **nicht** zu bauen und **nicht** zu verwerfen, sondern zu **parken** — beobachtet über **B6** oben.
>
> **Zwei Ebenen:** *Technisch* — der E2-Rückkanal legt je Nachbesserungs-Runde eine `*.e2-runde<N>.md`-Datei neben den Auftragstext und räumt sie nicht weg; gebaut wird kein Aufräumer. *Laien* — der Bau-Graph legt bei jedem Nachbessern einen Notiz-Zettel ab; wir bauen jetzt keinen Aufräumer dafür, sondern stellen einen Wächter auf, der meldet, falls sich diese Zettel wirklich stauen.

## Die vier Park-Felder (scope_control §2 — dieses Doc trägt sie)

- **Grund:** W3 misst nur endlich viele Läufe; danach läuft die Beobachtung aus. Die Zettel können via `--build-task-file` auch in **getracktem** Gebiet landen (nicht nur im gitignorierten `plan/temp_reports/`). Ein stehender Wächter (B6) soll verhindern, dass sich still Müll sammelt, ohne dass jetzt ein Aufräumer gebaut wird, den vielleicht nie etwas braucht.
- **Nutzen (falls je gebaut):** ein Aufräumer entfernt oder rotiert die abgeleiteten `*.e2-runde<N>.md`-Dateien, sodass getrackte Ordner nicht mit Bau-Spuren volllaufen.
- **Risiko-wenn-nicht:** heute gering — die Menge ist **gedeckelt** (höchstens sechs je Auftragstext, ein wiederholter Lauf überschreibt), und der Standard-Ort liegt in gitignoriertem Wegwerf-Gebiet. Erst wenn Zettel real in getracktem Gebiet landen, entsteht sichtbarer Ballast.
- **Review-Datum:** **2027-01-04** (neu gesetzt 2026-10-04, Hans-Entscheid; vorher 2026-09-19) · vorgezogen, sobald B6 anschlägt.

## Trigger / Review (PARK-13)

- **Rückhol-Trigger:** die **W3-Messung** oder eine spätere Beobachtung (B6) zeigt ein reales Anwachsen der `*.e2-runde<N>.md`-Dateien bzw. ihre Landung in getracktem Gebiet.
- **Wer:** Set-R.
- **Beim Aufgriff:** PARK-13 im [Park-Register](./REFERENZ_Park-Register.md) auf `wiederaufgegriffen` setzen, den Aufräumer als eigene Welle planen, den Grund in den zuständigen Bauplan schreiben.

---

# Dauerwissen aus dem Bauplan — gerettet beim Abschluss (W1+W2, 2026-08-19)

> **Wozu (in einem Satz):** Konzept und Bauplan von `SYS-GRAPH-INBETRIEBNAHME-01` werden mit dem Abschluss archiviert. Damit das Dauerwissen (die Rückweg-Bedingungen und die neuen Invarianten) danach **ohne den archivierten Bauplan** auffindbar bleibt — insbesondere für den an **set-r-8** abgetretenen Befund-Memo-Handoff (`W-GRAPH-INVARIANTEN-BEFUNDMEMO`) —, steht es ab hier vollständig in diesem aktiven Referenz-Doc.
>
> **Zwei Ebenen:** *Technisch* — R1–R4 sind die vier Bedingungen, unter denen die drei mit W1 erzwungenen Fähigkeiten zurückgedreht würden; die neun Invarianten sind die Startbedingungen eines produktiven Graph-Laufs. *Laien* — hier steht, woran man erkennt, dass die neue Regel (der Graph startet ohne seine drei besten Fähigkeiten gar nicht) in der Praxis stört, und was der Graph vor jedem echten Lauf abprüft.

## Die vier Rückweg-Bedingungen (R1–R4)

> Der Rückweg ist **eine Vorlage an Hans, keine Automatik**. Ausgelöst wird er, wenn beim realen Betrieb (früher: Mess-Welle W3, jetzt R8-Befund-Memo) **mindestens eine** dieser Bedingungen **belegt** eintritt. Wer entscheidet: **Hans** — der Router legt Befund + Rückweg als Entscheidung vor, dreht nicht selbst zurück und beschließt keinen Ausnahme-Weg an der Regel vorbei.

| ID | Bedingung | Woran gemessen |
|---|---|---|
| **R1** | Ein produktiver Lauf wird an (vii)/(viii)/(ix) geblockt, **obwohl** die Kommandozeile alle drei Schalter auf `scharf` setzt | `invarianten_block_grund` aus `--state-out` nennt eine der drei Marken. **Achtung — kein Rückweg-Fall, solange die Ursache im Bau liegt:** ein falscher Feldname wird repariert, nicht zurückgedreht. Rückweg-Fall ist R1 erst, wenn der Vertrag nach der Reparatur weiter nicht herstellbar ist |
| **R2** | Eine echte Welle konnte **nicht** produktiv gebaut werden, weil das Tor eine der drei Fähigkeiten forderte, und der Grund war fachlich berechtigt | PROT-Eintrag mit Welle-ID, geblockter Marke und Begründung. Das ist genau der Fall, für den es **keinen** Umgehungsweg gibt (ein abgespeckter produktiver Lauf ist nach W1 unmöglich) — er tritt ein oder er tritt nicht ein |
| **R3** | Ein produktiver Lauf endet **nicht** über einen der sechs Abbruch-Zähler, sondern nur durch Abbruch von Hand oder eine Uhr außerhalb des Graphen | Endgrund im `eskalation_log` / `--state-out`. Jeder der sechs Zähler nennt sich im Abbruch-Text selbst (`eskalation.py:1414-1461`, `:1500-1506`; `recursion_limit` gefangen in `graph_prototype_w_graph2.py:2769-2771`). Das ist die messbare Fassung des E3-Angriffs |
| **R4** | Die abgeleiteten E2-Dateien (`*.e2-runde<N>.md`) verursachen einen **belegten Folgeschaden** — ein Lauf scheitert an ihnen oder ein Ablageort wird unbrauchbar | Lauf-Protokoll. **Ausdrücklich keine Mengen-Schwelle**, weil keine gemessen ist: Anzahl und Größe werden ohnehin je Lauf erhoben und Hans vorgelegt. R4 ist die Betriebs-Sicht auf denselben Nebeneffekt, den PARK-13/B6 (oben) beobachtet |

**Teil-Rückweg ist möglich:** jeder der drei neuen Blöcke (vii/viii/ix) steht für sich. Zeigt der Betrieb, dass nur E3 stört, fällt **(ix)** allein; (vii) und (viii) bleiben. **Der Code-Rückweg ist billig und vollständig** (W1 legt kein neues State-Feld an, liest die drei nur); was nach einem produktiven Lauf **nicht** zurückgeht, sind **Dateien, kein Verhalten** — die abgeleiteten E2-Zettel bleiben liegen (kein Aufräum-Pfad im Programm), und wo sie liegen, entscheidet die Kommandozeile des Laufs (`--build-task-file`), nicht diese Welle.

## Die neun Produktiv-Invarianten — Kurz-Referenz

> Ein produktiver Graph-Lauf (`--produktiv`, kein `TEST-`-Präfix) startet nur, wenn **alle neun** erfüllt sind; fehlt eine, blockt `pruefe_invarianten` (`graph_prototype_w_graph2.py:791-827`) mit der Marke im Klartext. **(vii)/(viii)/(ix) sind neu mit W1** — vorher waren es sechs. Die Nummerierung ist bewusst **nicht** lückenlos (Marken sind Test-Zusicherungen, Umnummerieren ist verboten).

| Marke | Bedingung | State-Feld |
|---|---|---|
| (i) | Planungs-Station aktiv | `plan_tor_scharf` |
| (ii) | Test-Tor scharf | `test_tor_scharf` |
| (iii) | Prüf-/Abbruch-Tor blockierend | `eskalation_aktiv` |
| (iv/vi) | Datei-Claim unverändert seit Lauf-Start (aus demselben `welle_locks`-Lesezugriff wie (vi)) | Claim-Prüfung |
| (v) | Bau-Freigabe für genau **diese** Welle UND Planfassung | Freigabe-Prüfung |
| (vi) | exklusive Lauf-Lease mit eindeutiger `run_id` | Lease |
| **(vii)** — **neu W1** | Rückkanal Prüfung→Bau ist scharf (der Prüfbefund geht an den Bauer zurück) | `e2_rueckkanal_scharf` |
| **(viii)** — **neu W1** | Bau-Ausgabe wird aufgehoben (wiederholte Bau-Fehler werden erkannt) | `e1_bau_ausgabe_scharf` |
| **(ix)** — **neu W1** | Laufzeit-Grenze **meldet** statt abzubrechen (die Uhr bricht einen gesunden Lauf nicht mehr ab) | `e3_laufzeit_melder` (**ohne** `_scharf` — asymmetrisch, das ist die gefährlichste Bau-Stelle) |

**Die drei neuen sind zugleich der Inhalt des R8-Befund-Memos** (`W-GRAPH-INVARIANTEN-BEFUNDMEMO`, `SYS-BEFUNDAKTEN-01`-Form): drei echte produktive Läufe unter neun Invarianten beobachten (hält die Regel, oder steht sie im Weg?) plus die E2-Zettel-Anhäufung (PARK-13 / B6 oben). Erhoben wird je Lauf: Nachbesserungs-Runden · Anzahl+Größe der `*.e2-runde<N>.md` je Auftragstext (erwartet: höchstens sechs) · ob E2 einen sonst verlorenen Befund weiterreichte · ob E3 meldete statt abzubrechen · ob E1 einen Wiederholungs-Fehler erkannte · **ob die neue Regel irgendwo im Weg stand** (offen, auch wenn die Antwort „ja" ist).

---

# Der Bau-Freigabe-Vertrag — V1 bis V5 (gerettet 2026-08-28, Welle R)

> **Herkunft:** Die Substanz dieses Abschnitts stammt aus `docs/renovation/bauplaene/BAUPLAN_SYS-GRAPH-STUFE1_rueckgrat.md` (§E4/§E5, dort `:141-142` und `:171-205`). **Jenes Papier wird in Welle R (`SYS-DOCARCHIV-01`) archiviert** — die Verträge stehen deshalb ab hier hier, und dieses Referenz-Doc ist ihr Fundort. Absichtlich **kein** Link auf das Quell-Papier: die Archiv-Buchhaltung verschiebt, sie biegt keine Verweise um.
>
> **Zwei Ebenen:** *Technisch* — V1…V5 sind die Regeln, nach denen die Bau-Freigabe (`bau_freigabe`) erteilt, entzogen und gegen den Plan-Inhalt geprüft wird, und wie sie gegen die Lauf-Lease (`run_lease`) verschaltet ist. *Laien* — hier steht, wie der Bau-Graph erfährt, dass Hans „Go" gesagt hat, woran er merkt, dass sich der Plan seit dem Go geändert hat, und wo diese Sicherung ehrlicherweise aufhört.
>
> **Nicht doppeln:** Die neun Produktiv-Invarianten stehen bereits oben unter „Die neun Produktiv-Invarianten — Kurz-Referenz". Die Verträge hier füllen (v) und (vi) mit Inhalt, sie ersetzen die Liste nicht.

**Wo das heute im Code lebt** (nachgemessen 2026-08-28): Verben `plan-fp` / `grant-bau-freigabe` / `revoke-bau-freigabe` in `scripts/welle_locks.py` (`grant_bau_freigabe:3022`, `revoke_bau_freigabe:3084`, Verb-Dispatch `:3996`) · Lock-Feld `BAU_FREIGABE_FELD = "bau_freigabe"` (`:2822`) · `LEASE_FELD = "run_lease"` (`:2797`) · Fingerabdruck `plan_fingerprint` (`:2879`) · Lease-Erwerb `acquire_run_lease` (`:3765`), Runden-Prüfung `pruefe_run_lease` (`:3871`) · Graph-Seite `pruefe_bau_freigabe` (`scripts/graph_prototype_w_graph2.py:753`), Invarianten-Tor `pruefe_invarianten` (`:799`).

## Warum die Lease ein eigenes Feld hat (`run_lease` statt `run_marker`)

Die Lauf-Lease lag zuerst im Feld `run_marker` — demselben, das `build.py` als Absturz-Merker benutzt. Dessen `finally` ruft `clear-run-marker` **ohne Besitzprüfung**, also löschte der vom Graphen selbst angestoßene Bau mitten im Lauf die Lease des Graphen; der nächste Knoten brach fail-closed ab. **Zwei Bedeutungen, zwei Felder** — das ist die Begründung des Feld-Schnitts, und sie gilt weiter: wer die Lease je wieder mit einem Aufräum-Feld zusammenlegt, baut denselben Defekt neu. Die Begründung steht heute auch als Kommentar am Feld selbst (`scripts/welle_locks.py:184-191`).

## Die fünf Verträge

| # | Vertrag | Warum genau so |
|---|---|---|
| **V1** | **Reihenfolge: Freigabe VOR Lease, hart.** `grant-bau-freigabe` blockt bei aktiver Lease. Ein Re-Grant mit **identischem** Inhalt ist **idempotent** (schreibt nichts) und darf auch bei aktiver Lease durchgehen. | Das Feld geht in den `claim_fingerprint` ein. Eine *nachgelieferte* Freigabe änderte den Fingerabdruck und schösse über Invariante (iv) einen **legitimen** Lauf ab. Die gewollte Not-Bremse ist der **Entzug**, nicht die Erteilung. |
| **V1a** | **Kein Lease OHNE Freigabe** (Gegenrichtung zu V1). `acquire_run_lease` prüft im scharfen Modus unter **demselben `WriteLock`, VOR dem Setzen**: Freigabe vorhanden · `welle_id` passt · `plan_fp` stimmt mit der Platte überein. Fehlt eines → **keine Lease**, kein Schreibvorgang. | Ohne die Gegenrichtung entstünde eine **Selbstverriegelung**: ein Lauf ohne Freigabe holt die Lease, scheitert am Invarianten-Tor — und jeder nachträgliche Grant wird von V1 blockiert, weil die Lease steht. Die Welle wäre bis zum Lease-Ablauf unbaubar. |
| **V1b** | **Feld-Schema + Claim vor Grant.** `bau_freigabe` ist ein Dict mit **genau zwei** Schlüsseln: `{"welle_id": <str>, "plan_fp": <str>}` — **keine** mutablen Metadaten (kein `granted_at`, kein Aussteller, kein Zähler). `grant` ohne bestehenden Lock-Eintrag schlägt fehl; eine Freigabe mit fremder `welle_id` blockt. | Jedes Zusatzfeld änderte bei einem Re-Grant den `claim_fingerprint` und risse über (iv) den laufenden Lauf ab. Die Idempotenz aus V1 hält nur, wenn der Re-Grant **buchstäblich nichts schreibt**. |
| **V1c** | **Der Grant wird an den Plan gebunden, den Hans gesehen hat.** `grant-bau-freigabe` verlangt `--erwarteter-plan-fp <fp>` und blockt bei Abweichung. Der Wert wird mit der Hans-Vorlage ausgewiesen (Anzeige-Verb `plan-fp`), das Go bezieht sich darauf, und der Grant weist ihn wieder vor. | Ohne das stempelte der Grant den Plan zum *Zeitpunkt des Verbs*: Hans stimmt Fassung A zu, das Dokument wird vor dem Verb zu B, der Grant beurkundet B. Damit ist der Ringschluss auch eine Ebene höher gebrochen. |
| **V2** | **Entzug ist ein eigenes Verb.** `revoke-bau-freigabe`, atomar unter demselben `WriteLock` wie alle Lock-Schreiber. **Claim und Release setzen das Feld hart auf `None`.** | Ein Re-Claim derselben Welle darf niemals eine alte Freigabe erben. |
| **V3** | **Konflikt-Prüfung am Lease-Erwerb (V3a) UND pro Runde (V3b).** Ein fremder Anspruch auf eine der eigenen `claimed_files` blockt den produktiven Start; ein mitten im Lauf entstandener und **noch bestehender** kollidierender Anspruch bricht den Lauf vor dem nächsten Unterprozess ab. **Bewusste Asymmetrie:** am Erwerb werden nur `claimed_files` gegen fremde Ansprüche geprüft, `claimed_plan_docs` nicht — die Claim-Zeit prüfte beides bereits, und eine fremde Bearbeitung eines Plan-Dokuments fängt (v) über den Inhalts-Fingerabdruck ohnehin. | Der Lauf liest den Lock ohnehin jede Runde; die Prüfung kostet keinen zusätzlichen Zugriff. **Zusatz-Vertrag:** kein anderes Verb als `claim` darf `claimed_files`/`claimed_plan_docs` verändern — als Test festgeschrieben, nicht angenommen. |
| **V4** | **„Plan-Fassung" ist exakt definiert** — siehe eigener Abschnitt unten. | Ohne exakte Definition ist die Freigabe nicht prüfbar, sondern Auslegungssache. |
| **V5** | **Reißleine sauber definiert.** Abgeschaltet heißt: `pruefe_bau_freigabe` fällt auf den Alt-Zweig zurück und liest wieder `--bau-freigabe`/`--planfassung` aus dem State. Beide Argumente bleiben erhalten, verlieren aber im **scharfen** Modus jede Wirkung (sie werden nicht gelesen). **Der Graph bekommt keinen Aufrufpfad zu `grant-`/`revoke-bau-freigabe`.** | Ein Lauf, der sich seine eigene Freigabe ausstellen kann, prüft nichts. Die Verschärfungen sind einzeln über `--freigabe-quelle lock` schaltbar; ohne den Schalter Zeichen für Zeichen das Alt-Verhalten. |

## V4 im Detail — der Plan-Fingerabdruck

Fingerabdruck über die `claimed_plan_docs` (`scripts/welle_locks.py:2879`, Pfad-Kanonisierung `_plan_doc_kanonisch:2846`):

- **Wurzel = Set-Worktree** des laufenden Sets, Pfade **repo-relativ**, mit `/` normalisiert.
- Inhalt **als UTF-8 dekodiert** (`errors="strict"`; Dekodier-Fehler = Block), **Zeilenenden normalisiert** (CRLF und CR werden zu LF). Grund: das Repo trägt CRLF im Arbeitsbaum und LF im Index — ohne Normierung entwertete ein reines Speichern im Editor eine gültige Freigabe, obwohl sich inhaltlich nichts geändert hat.
- **Je Datei ein SHA-256**, das Aggregat **kanonisch und kollisionsfrei**: nicht Pfad und Hash mit einem Doppelpunkt verketten (ein Doppelpunkt im Pfad wäre mehrdeutig), sondern `json.dumps` über die nach Schlüssel sortierte Paar-Liste `[[schluessel, hash], …]` und darüber SHA-256. Damit ist das Ergebnis **reihenfolge-unabhängig**; eine **Umbenennung** ändert den Fingerabdruck (gewollt: ein anderer Plan-Pfad ist eine andere Fassung).
- **Pfad-Kanonisierung, fail-closed:** repo-relativ, Backslash zu Schrägstrich, `.`/`..` aufgelöst; absolute Pfade, Root-Ausbruch und Verweise aus dem Worktree hinaus blocken. Symlinks/Junctions werden aufgelöst und blocken, wenn das Ziel außerhalb des Set-Worktrees liegt (das Projekt arbeitet unter Windows real mit Junctions). Der aggregierte Pfad-Schlüssel ist **case-normalisiert** (`casefold()`) — sonst widerspräche sich der Vertrag, denn zwei Schreibweisen desselben Pfads müssen denselben Fingerabdruck ergeben. Die Original-Schreibweise wird **nur zur Anzeige** mitgeführt und geht **nicht** in den Hash ein; die Duplikat-Erkennung läuft über denselben normalisierten Schlüssel.
- **Fail-closed in allen Randfällen:** leere `claimed_plan_docs`, Duplikate nach Normalisierung, fehlende Datei, Verzeichnis statt Datei, Lesefehler → **kein** Fingerabdruck, produktiver Start blockt.
- **Bewusst NICHT normalisiert: BOM, Tabs, Leerzeichen am Zeilenende.** Jede andere Inhaltsänderung als das Zeilenende gilt als neue Fassung — auch eine vom Editor angehängte BOM entwertet die Freigabe. Gewollte Schärfe, gehört in die Hans-Vorlage.
- **Nicht das Muster von `claim_fingerprint` übernehmen:** das hasht einen JSON-serialisierten Dict, nicht Dateiinhalte.

**Die Wurzel ist im scharfen Modus nicht frei wählbar.** `--worktree-root` wird autoritativ aus dem laufenden Skript abgeleitet (`REPO_ROOT`); ein abweichender Wert blockt fail-closed, statt still ignoriert zu werden (`scripts/graph_prototype_w_graph2.py:701-740`). Ohne diesen Riegel könnte ein Lauf die V4-Prüfung auf einen Ersatzordner mit einer alten, freigegebenen Planfassung umleiten und trotz geändertem echten Plan starten. Das ist **nicht** von der „Protokoll-Riegel"-Grenze unten gedeckt: jene deckt bewusstes Umgehen, hier genügt ein Versehen.

## Die ehrliche Grenze — und was ungeschützt bleibt

**Die Freigabe ist ein Protokoll-Riegel gegen Versehen, kein Beweis gegen Absicht.** Das Freigabe-Verb wird in der Praxis vom Agenten auf Hans-Zuruf ausgeführt. Es verhindert zuverlässig das *versehentliche* Bauen ohne Go (vergessene Freigabe, alter Plan, falsche Welle) — nicht das *absichtliche* Umgehen durch denselben Agenten. Eine echte Trennung bräuchte einen Kanal, den der Agent nicht bedienen kann; das ist eigener Scope.

**Rest-Risiko, ausdrücklich ungeschützt:** Zwischen zwei Runden-Prüfungen bleibt ein Fenster. Eine Schwester-Welle kann **nach** der Prüfung claimen, **während** des bereits gestarteten Unterprozesses dieselbe Datei bearbeiten und **vor** der nächsten Prüfung wieder freigeben — der Graph sieht diesen Konflikt nie. V3b **erkennt** einen fortbestehenden Konflikt und bricht ab, es **verhindert** aber keine gleichzeitige Bearbeitung. Der Satz „der Graph-Lauf ist gegen Schwester-Wellen geschützt" wäre falsch.

**Nebenwirkung, bewusst gewollt:** Das Freigabe-Feld ist **kein** Laufzeitfeld und geht in den `claim_fingerprint` ein. Ein **Entzug** mitten im Lauf invalidiert damit den Claim → Invariante (iv) reißt → der Lauf bricht ab. Das ist die gewünschte Not-Bremse, kein Unfall.

## Drei Angaben, die beim Retten berichtigt wurden (Stand 2026-08-28)

1. **Die Set-Lücke in `find_conflicts` ist geschlossen.** Das Quell-Papier führt sie als offenen, herausgelösten Fund: `find_conflicts` überspringe beim Claim **alle** Einträge desselben Sets, ein Ein-Welle-pro-Set-Tor existiere nicht. Das gilt nicht mehr — `SYS-ANSPRUCH-01` E1 (Hans-Bau-Go 2026-08-14) hat die Wurzel geschlossen: `find_conflicts` nimmt jetzt `own_welle_id` und schließt **nur den exakt eigenen Eintrag** aus, Schwester-Wellen zählen (`welle_claim_preflight.py:521-573`). Beide Claim-Wege reichen die Welle-Kennung durch (`scripts/welle_locks.py:1174`, `:1302`; `scripts/reno_claim.py:91`). Das ehemalige Ticket `SYS-CLAIM-SETLUECKE-01` ist damit erledigt und trägt kein eigenes Ticket mehr.
2. **Das Sentinel-Pflaster ist zurückgebaut.** Die im Quell-Papier beschriebene V3a-Mechanik („Locks-Kopie ohne den eigenen Eintrag plus eine Set-Kennung, die auf nichts passt") existiert nicht mehr; `_fremd_konflikte` (`scripts/welle_locks.py:2965`) ruft `find_conflicts` direkt mit `own_welle_id`. **Das Verhalten ist unverändert**, nur der Weg dorthin. Läuft im Hauptordner eine alte Fassung ohne `own_welle_id`, ist der Griff **fail-closed** und meldet das laut (`:2998-3010`, `scripts/reno_claim.py:96-105`).
3. **Die geparkte Beobachtung „`welle_locks_schema.md` sagt weiter 22 Felder" ist erledigt** und darf nicht als offener Punkt mitwandern. Nachgemessen: `GOLDEN_ENTRY_FIELDS` führt heute **25** Felder (`scripts/welle_locks.py:172-198`, das 25. ist `projekt` aus `SYS-BAUSYSTEM-01`), und `docs/tech/welle_locks_schema.md:36`/`:42` sagt ebenfalls **25**. ⚠ **Eine benannte offene Frage bleibt:** dieselbe Schema-Datei sagt an `:150` noch „vierundzwanzig Felder" — die Zahl steht dort zweifach und uneinheitlich. Das ist eine Doc-Stelle außerhalb dieses Papiers und in Welle R nicht angefasst worden.

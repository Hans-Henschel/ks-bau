> ⬆ **Übersicht:** [RENOVATION_PLAN](../vorhaben/RENOVATION_PLAN.md) · **Welle:** [W-TS-9](../vorhaben/bau-system/817-sys-schlank-01/BAUPLAN_SYS-SCHLANK-01_W-TS-9.md) · **Entwurf:** [T4](../vorhaben/bau-system/817-sys-schlank-01/BAUPLAN_SYS-SCHLANK-01_T4.md)

# REFERENZ — SYS-SCHLANK-01: Wo landet eine Information? (Informations-Linie)

> **Herkunft:** Test-Repo `hanshenschel2001-ops/Linear-test`, Datei `docs/design/FLUSS.md` (PR #26); übernommen 2026-10-26 (set-r-1), damit der Regel-Entwurf T4 nicht an einer Prototyp-URL hängt.
> **Übernahme:** wortgleich, mit **einer** berichtigten Stelle — das **Etappen-Detail** (Dateien, `datei:zeile`, Schritte, Leser-Folge) steht künftig in der **Wellen-Datei**; das Etappen-Ticket trägt **Task-Liste + Link** (berichtigt, Hans 2026-10-26). Beide Stellen sind unten sichtbar markiert.
> **Grenze der Wortgleichheit:** die Zeilenangaben auf `BAUPLAN_…_W-TS-9.md` und `agents/_kernel.md` stammen aus der Vorlage vom 2026-10-25 und können sich mit dem Nachziehen der Wellen-Datei verschieben; die Sätze selbst sind unverändert.
> **Gültigkeit:** Dauerwissen („wo landet was"), kein Bauplan; die künftige Plan-Form selbst steht im [Entwurf T4](../vorhaben/bau-system/817-sys-schlank-01/BAUPLAN_SYS-SCHLANK-01_T4.md).

---

**In einfach.** Jede neue Information läuft einmal von oben nach unten durch die Fragen. Die **erste** Frage mit „Ja" fängt sie; dort steht sie, und nur dort. Alles andere verweist mit einem Link. Ganz unten gibt es **kein Sammelbecken**: Was keine Station fängt, wird nicht aufgeschrieben. Die Frage „Braucht es Hans?" steht ganz oben, damit nichts, was auf Dich wartet, weiter unten versickern kann.

Zeichen: **KS** = so steht es schon in unseren Plänen (Fundstelle `datei:zeile` im KS-Repo) · **U** = Urteil, noch nicht beschlossen.

## Die Linie

```mermaid
flowchart TD
    IN(["Neue Information:<br/>Idee, Befund, Entscheid, Frage, Detail,<br/>Prüfergebnis, Stand, Fehler, Zahl"])
    IN --> S1{"1 · Braucht es Hans?<br/>Frage, Halt, Abnahme, Ziel"}
    S1 -- ja --> O1["Ticket mit Marke wartet-auf-hans<br/>Frage als Kommentar"]
    S1 -- nein --> S2{"2 · Fehler oder Blocker?"}
    S2 -- ja --> O2["Kommentar am betroffenen Ticket<br/>blockiert: Abhängigkeit blocked by"]
    S2 -- nein --> S3{"3 · Ein Entscheid?"}
    S3 -- "groß und bleibend" --> O3a["ADR-Datei"]
    S3 -- klein --> O3b["Kommentar am Ticket<br/>Datum, Wortlaut, Optionen, Folge"]
    S3 -- nein --> S4{"4 · Eine Regel?"}
    S4 -- "Maschine kann prüfen" --> O4a["Prüfung: CI, Hook, Branch-Schutz"]
    S4 -- "nur als Satz" --> O4b["Regel-Datei"]
    S4 -- nein --> S5{"5 · Ändert es Ziel, Umfang<br/>oder Beispiele des Vorhabens?"}
    S5 -- ja --> O5["Design-Doc, Ebene A"]
    S5 -- nein --> S6{"6 · Ist es etwas zu tun?"}
    S6 -- "jetzt: muss" --> O6a["Etappen-Ticket<br/>Unter-Ticket der Welle"]
    S6 -- "später: soll, kann mit Auslöser" --> O6b["Park-Ticket<br/>Marke geparkt + Wiedervorlage"]
    S6 -- nein --> S7{"7 · Ergebnis einer Landung?<br/>was, warum, wie geprüft"}
    S7 -- ja --> O7["PR-Text"]
    S7 -- nein --> S8{"8 · Ausgabe einer Prüfung<br/>oder eines Laufs?"}
    S8 -- ja --> O8["Log-Datei + eine Urteilszeile"]
    S8 -- nein --> S9{"9 · Technik, die nicht veraltet?<br/>Aufbau, Werte, Grenzen"}
    S9 -- ja --> O9["Design-Doc, Ebene B"]
    S9 -- nein --> S10{"10 · Wissen zum Nachschlagen?"}
    S10 -- ja --> O10["Memo, Referenz, Gedächtnis"]
    S10 -- nein --> S11{"11 · Nur Verlauf?<br/>wer, wann, was geändert"}
    S11 -- ja --> O11["git: nichts schreiben"]
    S11 -- nein --> END(["entfällt: wird nicht aufgeschrieben"])

    O1 -. "Hans antwortet: Antwort läuft neu oben ein" .-> IN

    classDef hans fill:#ffe9a8,stroke:#b8860b,color:#000
    classDef weg fill:#eeeeee,stroke:#999,color:#555
    class O1 hans
    class END,O11 weg
```

**Rücklauf:** Hans' Antwort ist selbst eine neue Information und läuft wieder oben ein (meist bei 3 Entscheid oder 5 Ziel/Umfang). So entsteht keine Kopie: die Frage bleibt am Ticket, das Ergebnis steht an seinem eigenen Ort.

## Stationen

| # | Ort | schreibt | liest | Beleg | So machen es Profis (Quelle) | Abweichung (U) |
|---|---|---|---|---|---|---|
| 1 | Ticket, Marke `wartet-auf-hans` + `grund:`; Ansicht „Wartet auf Hans" | Sitzung | Hans | KS `.github/ISSUE_TEMPLATE/ticket.md:14-17`; Halte-Liste `agents/_kernel.md:22-30` | Kubernetes: Marke `triage/needs-information` ([issue-triage.md](https://github.com/kubernetes/community/blob/master/contributors/guide/issue-triage.md)); GitHub-Standardmarke `question` ([Labels](https://docs.github.com/en/issues/using-labels-and-milestones-to-track-work/managing-labels)) | Profis sortieren das nicht nach oben, weil Menschen im Team selbst entscheiden. Bei uns arbeiten Agenten allein, und ein Halt darf nie untergehen. Deshalb steht diese Frage zuerst. |
| 2 | Kommentar am Ticket; Blockade als „blocked by" | Sitzung | Sitzung, Hans in der Ansicht | KS „Fehler und Blocker nie verschweigen" `agents/_kernel.md:35`; „blocked by" im Pilot (`BAUPLAN_SYS-SCHLANK-01_W-TS-9.md:124`) | GitHub-Marke `bug`, Abhängigkeiten am Issue ([Sub-Issues](https://docs.github.com/en/issues/tracking-your-work-with-issues/using-issues/adding-sub-issues)) | keine. Wiederholte Fehlerbilder bleiben vorerst in den Befund-Akten (KS Konzept `:339`, Park W-TS-12). |
| 3 | groß: ADR in `docs/decisions/`; klein: Kommentar am Ticket | Sitzung | alle | KS `BAUPLAN_…_W-TS-9.md:91`; Konzept `KONZEPT_SYS-SCHLANK-01.md:334` | Nygard: ADR für „architecturally significant" Entscheide, alte bleiben als „superseded" stehen ([Nygard 2011](https://cognitect.com/blog/2011/11/15/documenting-architecture-decisions)); [MADR](https://adr.github.io/madr/) | keine |
| 4 | ausführbare Prüfung; sonst Regel-Datei | Regel-Entwurf; Hans nimmt ab bei h4 `an` oder wo die Tafel nicht gilt; wo sie gilt (Kern „Tafel“), entscheidet sonst das Set (Diff, Gegencheck, Protokoll-Zeile), Löschung, Kürzung über 50 % und feste Halte bleiben bei Hans | Maschine bzw. Agent | KS Konzept `:335` | Policy-as-code: CI-Check, Branch-Schutz (GitHub) | keine. Regel-Änderung fängt erst Station 1 (Halt 4, Stellung h4, AGENTS.md „Tafel“), die Abnahme läuft dann hier ein. |
| 5 | Design-Doc oben (Ebene A) | Sitzung, Ziel-Karte nur Hans | Hans, Agenten | KS Design-Doc-Muster `BAUPLAN_…_W-TS-9.md:101-115`; Ziel-Karte nur Hans (Kern P0) | KEP: Summary + Motivation + Goals/Non-Goals vor Design Details ([KEP-Vorlage](https://github.com/kubernetes/enhancements/blob/master/keps/NNNN-kep-template/README.md)); Rust: Summary, Motivation, Guide-level ([RFC-Vorlage](https://github.com/rust-lang/rfcs/blob/master/0000-template.md)); Shape Up: Problem, Appetite, No-gos ([Pitch](https://basecamp.com/shapeup/1.5-chapter-06)) | Abnahme mit Prüfziffer für Beispiele haben Profis nicht. Grund: Agenten ohne Gedächtnis brauchen die Abnahme schriftlich (KS Konzept `:333`). |
| 6 | jetzt: Etappen-Ticket (Unter-Ticket); später: Park-Ticket mit Wiedervorlage; `kann` ohne Auslöser: verworfen | Sitzung | Board, `park_wiedervorlage` | KS Triage `agents/_kernel.md:55`; Parken `:52`; Bauplan `:96` | GitHub Sub-Issues (bis 8 Ebenen); Kubernetes: `lifecycle/frozen` hält, `lifecycle/stale` schließt nach 90 Tagen; Shape Up: kein Rückstau, nicht gewählte Pitches fallen weg ([Bets, Not Backlogs](https://basecamp.com/shapeup/2.1-chapter-07)) | Profis kennen kein Wiedervorlage-Datum je Park, sondern Verfall oder Neu-Vorschlag. Wir behalten das Datum, weil der Kern es verlangt (`:52`). |
| 7 | PR-Text aus Vorlage | Sitzung | Hans, Prüfer, später Leser | KS Konzept `:322`, `:330`; Bauplan `:98` | GitHub PR-Vorlage ([Docs](https://docs.github.com/en/communities/using-templates-to-encourage-useful-issues-and-pull-requests/creating-a-pull-request-template-for-your-repository)) | Abschnitte „Modelle je Rolle" und Kontext-Füllstand gibt es nur bei uns (KI-Betrieb). |
| 8 | Log-Datei; eine Urteilszeile im Design-Doc (Plan) bzw. im PR (Audit) | Werkzeug | Sitzung; Hans nur die Zeile | KS Bauplan `:88`, Muster `:113` | CI-Ergebnis als Check am PR, Rohlog als Artefakt (GitHub Actions) | keine |
| 9 | Design-Doc unten (Ebene B) | Sitzung | Agenten | KS Muster `:111` „nur, was nicht in Code/PR steht" | KEP: Design Details; Rust: Reference-level explanation; Google: kein kopiertes Schema, nur die Abwägung ([Design Docs at Google](https://www.industrialempathy.com/posts/design-docs-at-google/)) | keine |
| 10 | Memo, Referenz, `regeln/` | Sitzung | Agenten | KS Bauplan `:99`; Konzept `:337` | [Diátaxis](https://diataxis.fr/start-here/): Referenz und Erklärung sind eigene Doku-Arten | Das Agenten-Gedächtnis (`regeln/`) ist eine Doku-Art, die Diátaxis nicht kennt. Grund: Agenten ohne Gedächtnis. |
| 11 | git | niemand | bei Bedarf `git log` | KS Konzept `:318` | Standard | keine |
| — | entfällt | — | — | KS Fund-Triage D „Verwerfen" `agents/_kernel.md:51` | Shape Up: verworfen statt gesammelt | keine |

**Sammelbecken: keins (U).** Was keine Station fängt, hat keinen Leser; darum wird es nicht aufgeschrieben. Das deckt sich mit der Fund-Triage D „Verwerfen" und mit Shape Up. Die einzige weiche Stelle ist die Marke `idee` (KS Bauplan `:97`). Sie gehört zu Station 6 („später") und braucht dann einen Auslöser, sonst wird sie verworfen.

**Warum diese Reihenfolge (U).** Oben steht, was teuer wird, wenn es verloren geht. Unten steht, was nichts kostet.
1. Halte zuerst: ein Halt, der unten im Ticket-Text steht, sieht niemand.
2. Fehler vor allem Planerischen, damit sie nie als „Detail" in Ebene B landen.
3. Entscheid und Regel vor dem Design-Doc: sie haben eigene, beständige Orte, und das Doc verlinkt sie nur.
4. Arbeit vor Ergebnis: ein Auftrag ist ein Ticket, kein PR-Satz.
5. Technik und Wissen zuletzt: sie sind die größte Menge und dürfen nichts Wichtigeres verschlucken.

## Ebene A und Ebene B

```mermaid
flowchart LR
    subgraph A["Ebene A: für Hans"]
        DA["Design-Doc oben<br/>Ziel-Karte, Problem und Idee,<br/>Vision, Beispiele mit Abnahme"]
        Q["Offene Fragen<br/>Ansicht Wartet auf Hans"]
    end
    subgraph B["Ebene B: für Agenten"]
        DB["Design-Doc unten<br/>Aufbau, Werte, Fremdlösung,<br/>Prüf-Zeilen"]
        ET["Wellen-Datei<br/>Dateien, datei:zeile, Schritte, Leser-Folge<br/>(berichtigt, Hans 2026-10-26)"]
        PR["PR-Text<br/>Nachweise, Messungen"]
        LOG["Log-Datei<br/>Rohausgabe"]
    end
    DA -- Link --> ET
    DA -- Link --> DB
    ET -- "Closes" --> PR
    PR -- Link --> LOG
```

| Ebene | Inhalt | Ort | Beleg | Profis |
|---|---|---|---|---|
| A | Was, Warum, Wirkung, Beispiele, Ziel-Karte | Design-Doc, obere Hälfte | KS Muster `BAUPLAN_…_W-TS-9.md:104-110` | KEP Summary/Motivation, Rust Guide-level, Shape Up Pitch |
| A | offene Entscheidungen | **nicht** im Doc: Ticket mit `wartet-auf-hans`, Ansicht „Wartet auf Hans" | KS `ticket.md:14-17` | Rust: „Unresolved questions" im RFC (Abweichung, s. u.) |
| A | Kurzfassung je Welle | Design-Doc „Karten-Kern je Welle"; das Welle-Ticket trägt einen Satz und den Link | **U** (Plan widerspricht sich, s. u.) | KEP und Rust: Text im Dokument, Tracking-Issue verlinkt nur |
| B | Aufbau, Werte, Grenzen, Fremdlösung, Prüf-Zeilen | Design-Doc, untere Hälfte | KS Muster `:111-113` | KEP Design Details, Rust Reference-level, Google Design Doc |
| B | Etappen-Detail: Dateien, `datei:zeile`, Schritte, Leser-Folge | **Wellen-Datei** *(berichtigt, Hans 2026-10-26)*; das Etappen-Ticket trägt **Task-Liste + Link** | KS Bauplan `:115` „Etappen = Sub-Issues" | Sub-Issues, Issue Forms |
| B | Nachweise, Messungen, Ergebnis | PR-Text | KS Konzept `:318` | PR-Vorlage |
| B | Rohausgabe | Log-Datei | KS Bauplan `:88` | CI-Artefakt |

**Regel gegen doppelte Wahrheit.** Ein Detail steht an genau einem Ort. Ebene A verweist auf Ebene B, kopiert aber nie daraus. Wer ein Detail an zwei Stellen findet, lässt die beim Ort laut Tabelle stehen und ersetzt die andere durch einen Link. Grundsatz KS Konzept `:316`.

**Abweichung offene Fragen (U).** Rust und KEP führen offene Fragen im Dokument selbst. Wir führen sie als Ticket. Grund: eine Frage im Doc hat keinen Status und keine Ansicht, und Hans müsste jedes Doc lesen. Am Ticket zeigt die Ansicht „Wartet auf Hans" alle Fragen auf einen Blick.

*Quellen abgerufen am 2026-10-25.*

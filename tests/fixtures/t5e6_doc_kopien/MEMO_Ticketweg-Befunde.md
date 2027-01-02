# MEMO — Ticketweg-Befunde: was auf dem Ticket-Weg von `auf` bis Merge schiefgeht

> **Zweck:** Die **laufende Reihe** der Fehler auf dem Ticket-Weg — vom Öffnen der Sitzung
> bis zum Merge, egal ob der Bau-Graph oder die Hand gelandet hat: Sitzung öffnen und
> weiterführen (`auf`, Ordner, Zweig, `weg`), Landen (`landen`, Rebase, Prüfstellen),
> GitHub-Prüfung samt Warteschlange (CI, Runner, Mergify). Ziel: dasselbe Fehlerbild beim
> zweiten Mal an seinem **Typ** erkennen statt neu zu untersuchen.
> **Zwei Ebenen:** *Technisch* — jeder Befund nennt Befehl, Ausgabe und Beleg (PR-Nummer,
> Lauf, `datei:zeile`). *Laien* — hier steht, wo der Weg vom fertigen Bau bis in `main`
> hakt, damit der nächste Fall nicht neu untersucht werden muss.
>
> **Abgrenzung — vier benachbarte Akten, vier Aufgaben:**
> - [`MEMO_Graph-Betriebsbefunde.md`](MEMO_Graph-Betriebsbefunde.md) sammelt das
>   **Knoten-Verhalten des Bau-Graphen**. Ihre Nr. 43 und 46 (Lande-Fälle aus der Zeit vor
>   dieser Akte) bleiben dort; neue Lande-Fälle stehen hier.
> - [`MEMO_Pruefer-Ausfaelle.md`](MEMO_Pruefer-Ausfaelle.md) listet **jeden Lauf ohne
>   verwertbares Ergebnis (Prüf- oder Bau-Lauf)** — nicht den Ticket-Weg.
> - [`MEMO_Bau-Fehlerbilder.md`](MEMO_Bau-Fehlerbilder.md) sammelt **Konstruktionsfehler**
>   (Bauarten, die ein zweites Mal gebaut wurden).
> - **Wackelnde Tests** stehen bis zum Ergebnis von #909 **nicht** hier.
> - Ein Ticket-Weg-Fehler gehört hierher, **auch wenn der Delegator ihn sieht**; seine übrigen
>   Betriebsfunde bleiben nach `docs/rules/session_workflow.md` am Ticket des Delegators.
>
> **Verwandt:** Kern [`AGENTS.md`](../../AGENTS.md), Abschnitt „Fehlerbilder sammeln"

## Wie eintragen

Diese Akte wird **über das Werkzeug** geführt, nie von Hand. Vorher nachschlagen, ob das
Bild schon einen Typ hat: `python scripts/befunde.py suche "<Stichwort>"` (durchsucht alle Akten).
Dann `python scripts/befunde.py add-befund --akte ticketweg` trägt einen Befund ein,
`python scripts/befunde.py loesen-befund --akte ticketweg` markiert ihn belegt als gelöst,
`python scripts/befunde.py check` prüft die Form, `sync` setzt den gezählten Block neu
(Aufrufe: `docs/tech/SCRIPTS.md` §12). Keine Sperrprüfung: das Eintragen hängt nicht an der
Sperrtafel des alten Wegs.

**Welle-Feld.** `--welle` trägt die Ticket-Nummer `#<nr>`; bei einem Fremd-Repo
`#<nr> (Projekt <name>)`.

**PR-Nummer.** Der Technik-Teil nennt die PR-Nummer, wenn es einen PR gibt, sonst „kein PR" —
die Messung am Prüftermin zählt Einträge gegen die Halt-Marken der PRs.

**Kennung.** Das Werkzeug vergibt `<Nr>-<Kürzel>` (z. B. `3-t1067`): die höchste Nummer der
lokalen Akte plus eins, dazu das Kürzel aus der Set-Kennung (`ticket-1067` → `t1067`,
`set-r-8` → `r8`). Diese Akte hat keinen Altbestand: jeder Befund wird voll geprüft.

**Zusammenführen.** Die Akte steht in `.gitattributes` mit `merge=union`: Hängen zwei Zweige je
einen Befund an, bleiben beide stehen. Der gezählte Block unten ist danach veraltet;
`sync` (oder der nächste `add-befund`) stellt ihn wieder her. Steht nach dem Zusammenführen
ein **zweiter** Zähl-Block in der Akte, entfernt ihn das eintragende Set von Hand (`check`
meldet ihn nicht, `sync` ersetzt nur den ersten).

**Gelöst.** `loesen-befund --akte ticketweg` setzt direkt unter die Typ-Zeile eine Zeile der Form
`> **Gelöst <Kennung>** — JJJJ-MM-TT · Beleg · Satz` (Beleg: `datei:zeile` oder `commit <hash>`),
nur wenn der Beleg den Fall ganz deckt.

Jeder Befund bekommt einen **Typ** aus dem Register `## Die Ticketweg-Befund-Typen`; passt
keiner, definiert das eintragende Set zuerst dort einen neuen Typ (nicht im Einzel-Befund
erfunden). Eine bloße Reibung (umständlich, kein Fehler) ist Typ R und braucht nur eine Zeile
(`add-befund --reibung`).

**Nicht eintragen:** Knoten-Verhalten des Bau-Graphen (→ `MEMO_Graph-Betriebsbefunde.md`),
ein einzelner Prüfer-Ausfall (→ `MEMO_Pruefer-Ausfaelle.md`), wackelnde Tests (bis #909).

---

<!-- befunde:ticketweg -->

*Erzeugt von `scripts/befunde.py sync` — nicht von Hand aendern. Gezaehlt, nicht fortgeschrieben.*

**Befunde gesamt:** 0

Gelöst: 0 · ohne Typ: 0

| Typ | Befunde |
|---|---|

<!-- /befunde:ticketweg -->

## Die Ticketweg-Befund-Typen

Der **Typ** ist die Kategorie, der nummerierte Befund darunter ist der Einzelfall. Ein neuer
Typ wird **hier** definiert, nicht im Einzel-Befund erfunden; die erste Liste ist nur aus
belegten Fällen abgeleitet.

**A · GitHub oder Netz antwortet beim Landen nicht oder mit Fehler.** Beleg: #759 (HTTP 500).

**B · Die Prüfung von `landen` lässt einen Mangel durch, erst CI oder Warteschlange findet ihn.** Belege: #797; #764 B16, B20.

**C · Werkzeug und Warteschlange sehen den Stand verschieden.** Beleg: #888; verwandt Graph-Akte 46.

**D · Konflikt mit `main` beim Einreihen endet als BLOCKED.** Beleg: #844 E9 Punkt 4.

**R · Reibung.** Umständlich, kein Fehler; eine Zeile, wie in der Graph-Akte (`add-befund --reibung` hängt fest an Typ R).

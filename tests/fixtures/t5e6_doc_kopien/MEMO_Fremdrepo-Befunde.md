# MEMO — Fremdrepo-Befunde: was das Bausystem an einem Fremd-Projekt falsch macht

> **Zweck:** Die **laufende Reihe** der Fehler, die **nur auftreten, weil das Werkstück ein
> Fremd-Projekt ist** (eigenes Repo, Marke `projekt:<name>`, `ks-projekt.json`): falsches Grün
> der Test-Station, ein Bauer ohne die Werkzeuge des Projekts, Papier- und Abnahme-Weg eines
> Projekt-Tickets, Anlegen und Aktivieren eines Projekts. Ziel: dasselbe Fehlerbild beim zweiten
> Mal an seinem **Typ** erkennen statt neu zu untersuchen.
> **Zwei Ebenen:** *Technisch* — jeder Befund nennt Befehl, Ausgabe und Beleg (`datei:zeile`,
> Lauf, PR). *Laien* — hier steht, wo das Bausystem an einem Fremd-Projekt anders arbeitet als
> im eigenen Repo, damit der nächste Fall nicht neu untersucht werden muss.
>
> **Zuordnung — genau eine Frage:** *Würde derselbe Fehler auch auftreten, wenn das Werkstück das
> Bau-System-Repo selbst wäre?* **Nein** → diese Akte, auch wenn zugleich ein Graph-Knoten oder
> der Ticket-Weg betroffen ist (der Eintrag nennt den verwandten Befund der anderen Akte mit
> Kennung). **Ja** → Graph-, Ticketweg-, Ausfall- oder Fehlerbilder-Akte wie bisher, auch wenn ein
> Fremd-Projekt nur der Anlass war. Die Marke `projekt:<name>` am Ticket ist ein Hinweis, kein
> Entscheid (bei zwei von acht Befunden mit Marke trug die Ursache nichts mit dem Fremd-Projekt zu tun).
>
> **Ausnahme:** Ein einzelner Prüf- oder Bau-Lauf ohne verwertbares Ergebnis gehört auch bei Fremd-Ursache in die Ausfall-Akte; nur ein versagter Graph-Lauf folgt dieser Akte (`docs/rules/WORKFLOW_BUILD.md`, Abschnitt 3.1). Ein zweimal gebauter Konstruktionsfehler gehört weiter in die Fehlerbilder-Akte.
>
> **Abgrenzung — benachbarte Akten:**
> - [`MEMO_Graph-Betriebsbefunde.md`](MEMO_Graph-Betriebsbefunde.md): **Knoten-Verhalten des Bau-Graphen** im eigenen Repo.
> - [`MEMO_Ticketweg-Befunde.md`](MEMO_Ticketweg-Befunde.md): **Fehler auf dem Ticket-Weg** von `auf` bis Merge im eigenen Repo.
> - [`MEMO_Pruefer-Ausfaelle.md`](MEMO_Pruefer-Ausfaelle.md): jeder **Lauf ohne verwertbares Ergebnis**, auch an einem Fremd-Projekt.
> - [`MEMO_Bau-Fehlerbilder.md`](MEMO_Bau-Fehlerbilder.md): **Konstruktionsfehler**, die ein zweites Mal gebaut wurden.
>
> **Verwandt:** Kern [`AGENTS.md`](../../AGENTS.md), Abschnitt „Fehlerbilder sammeln"

## Wie eintragen

Diese Akte wird **über das Werkzeug** geführt, nie von Hand. Vorher nachschlagen:
`python scripts/befunde.py suche "<Stichwort>"` (durchsucht alle Akten). Dann
`python scripts/befunde.py add-befund --akte fremdrepo` (Eintrag), `loesen-befund --akte fremdrepo`
(belegt gelöst), `check` (Form), `sync` (Zähl-Block); Aufrufe: `docs/tech/SCRIPTS.md` §12.
Keine Sperrprüfung, wie bei der Ticketweg-Akte.

**Welle-Feld (Empfehlung, nicht geprüft).** `--welle "#<nr> (Projekt <name>)"`, wie in der Ticketweg-Akte.

**Kennung.** `<Nr>-<Kürzel>` (z. B. `1-t1385`): höchste Nummer der lokalen Akte plus eins, dazu
das Kürzel aus der Set-Kennung. Kein Altbestand: jeder Eintrag wird voll geprüft.

**Zusammenführen.** Die Akte steht in `.gitattributes` mit `merge=union`; der gezählte Block ist
nach einem Zusammenführen veraltet, `sync` stellt ihn her. Ein gelöschter Befund käme beim
Zusammenführen zurück: Befunde werden nicht gelöscht und nicht zwischen Akten verschoben.

**Gelöst.** `loesen-befund --akte fremdrepo` setzt unter die Typ-Zeile
`> **Gelöst <Kennung>** — JJJJ-MM-TT · Beleg · Satz`, nur wenn der Beleg den Fall ganz deckt.

**Altbestand (Querverweis, keine Kopie).** Sechs Fremd-Funde entstanden vor dieser Akte und bleiben
unter ihrer Kennung dort, wo sie stehen: Graph-Akte `73-t1227`, `74-t1227`, `79-t1363`;
Ticketweg-Akte `12-t1131`, `21-t1363`, `22-t1363`. Die Reparatur läuft in #1384; gelöst wird dort,
unter der alten Kennung.

**Nicht eintragen:** was auch im Bau-System-Repo auftritt (→ Graph- oder Ticketweg-Akte), einen
einzelnen Prüfer-Ausfall (→ `MEMO_Pruefer-Ausfaelle.md`), wackelnde Tests (bis #909).

---

<!-- befunde:fremdrepo -->

*Erzeugt von `scripts/befunde.py sync` — nicht von Hand aendern. Gezaehlt, nicht fortgeschrieben.*

**Befunde gesamt:** 0

Gelöst: 0 · ohne Typ: 0

| Typ | Befunde |
|---|---|

<!-- /befunde:fremdrepo -->

## Die Fremdrepo-Befund-Typen

Der **Typ** ist die Kategorie, der nummerierte Befund darunter der Einzelfall. Ein neuer Typ wird
**hier** definiert, nicht im Einzel-Befund erfunden; die erste Liste stammt aus den sechs
belegten Altfällen.

**A · Das Bausystem kennt das Werkstück-Projekt nicht und meldet falsches Grün oder gibt auf.** Test-Station nur `pytest`, Bauer ohne die Werkzeuge des Projekts. Belege (Altbestand): Graph-Akte 73-t1227, 74-t1227, 79-t1363.

**B · Der Papier- oder Abnahme-Weg eines Projekt-Tickets ist nicht landbar.** Test-Zeile aufs Werkstück, Abnahme bei Marke `projekt:`. Belege (Altbestand): Ticketweg-Akte 21-t1363, 22-t1363.

**C · Anlegen oder Aktivieren eines Projekts: zwei Werkzeuge widersprechen sich.** Beleg (Altbestand, gelöst): Ticketweg-Akte 12-t1131.

**R · Reibung.** Umständlich, kein Fehler; eine Zeile (`add-befund --reibung` hängt fest an Typ R).

# ADR E2 — GitHub main ist der einzige Schreiber

**Status:** Accepted (2026-10-19)
**Quelle:** Hans-Entscheid 6 (Option 1)
**Löst ab:** Weiche „GitHub fürs Landen" (`BAUPLAN_SYS-ZIELBILD-01.md:62` „offen (Idee)")

**Nachtrag (W-ABBAU-7, #817):** Der Abbau von Weg „alt“ hat diesen Entscheid zur einzigen Regel gemacht: Es gibt nur noch die Ticket-Sitzung, jedes Ticket landet per `ticket_sitzung.py landen` als Pull-Request. Die Aussage unten, alte Sets behielten ihre Tore und nur ihr letzter Schritt werde PR + Merge, beschrieb den Übergang und gilt nicht mehr.

## Kontext

Heute schreibt `publish_candidate` main lokal, danach geht ein Push zu GitHub. Ein PR-Weg fehlt (Stand 19.10.2026): `ks-gate-push.yml` läuft *nach* dem Push, weil es damals kein `gh pr create` im gesamten `scripts/`-Baum gab; inzwischen ist der PR-Weg gebaut (W2, `scripts/welle_merge.py`). Der Prototyp hat den Fehlerfall „zwei Schreiber" nachgestellt: lokaler Merge plus Push bei fremdem Merge auf `origin` ergibt `[ahead 1, behind 2]` und divergiert.

## Entscheidung

**GitHub main = einziger Schreiber**; alte Sets behalten vorne ihre Tore, nur ihr letzter Abschluss-Schritt wird PR + Merge auf GitHub + ff-Nachzug.

## Konsequenzen

- Positiv: ein Schreiber; der Hauptordner zieht per `fetch` + `merge --ff-only` nach; die C-Verifikation wird `git merge-base --is-ancestor <zweig-head> origin/main`.
- Positiv: Leser des Hauptordner-main (`tiered_sync`, `cmd_pull_main`, `main_read.py`) bleiben funktionsfähig, solange der ff-Nachzug sofort läuft.
- Negativ/nicht belegt: `gh pr create`/`gh pr merge` gegen echtes GitHub, Rulesets und die Windows-Konstellation mit der Sperrtafel sind nicht belegt und werden in W2/W3 gemessen.

## E2a — Reichweite von E2

**Status:** Accepted (2026-10-19)
**Quelle:** Router-Vorschlag (Prüfer-Hinweis Runde 1)
**Löst ab:** keine Vorgänger-Frage

#### Kontext

**Reichweite von E2: nur der Standort `<Hauptordner>`.** Der frühere App-Standort ist App = tot → kein Umbau, sondern Teil der App-Abbau-Liste (P5, Löschungs-Tor, Halt 4). Ein Standort ohne GitHub-Remote (`set-hdi-1`) bleibt auf dem alten Weg und liegt **außerhalb** dieses Konzepts. *(Klarstellung W-ABBAU-7: Den „alten Weg“ gibt es seit #817 nicht mehr; die Aussage zum App-Standort und zu `set-hdi-1` ist historisch.)*

#### Entscheidung

- Die App-Sets landen in ihr eigenes App-Repo; sie gehen in W5 (P5).

#### Konsequenzen

- Dieser Standort hat kein GitHub-Remote (`git remote -v` leer); E2.4 hält dort den lokalen Schreibweg unverändert.

## Belege

`KONZEPT_SYS-SCHLANK-01.md:106` (kein PR-Weg), `:129-130` (E2/E2a), `:177-181` (letzter Abschluss-Schritt, C-Verifikation), `:195` (Divergenz-Fall), `:199` (nicht belegt); `BAUPLAN_SYS-SCHLANK-01.md:150-151` (Etappen E2.1–E2.8).

> ⬆ **Übersicht:** [RENOVATION_PLAN](../vorhaben/RENOVATION_PLAN.md) · **Herkunft:** Initiative
> [W-NEU-ADAPTER-ESKALATION-1](../../_archive/vorhaben/BAUPLAN_W-NEU-ADAPTER-ESKALATION-1.md) (archiviert) ·
> §2a aus [SYS-PRUEFER-BAUER-01](../../_archive/vorhaben/BAUPLAN_SYS-PRUEFER-BAUER-01.md) (archiviert) ·
> §7 aus [SYS-PRUEFER-KOLLISION-01](../../_archive/vorhaben/BAUPLAN_SYS-PRUEFER-KOLLISION-01.md) (archiviert) ·
> **Bilanz:** [RENOVATION_ARCHIV](../vorhaben/RENOVATION_ARCHIV.md)

# REFERENZ — Woher der Prüfer kommt und wo sein Wechsel steht

> **Stand:** 2026-09-26 · **Typ:** Referenz (dauerhaftes Nachschlagewissen, kein Bauplan) ·
> **Gilt für:** alle Sets, jedes Werkzeug — der Pflicht-Gegencheck läuft überall über dieselbe Kette.

## Hans-Ebene (Ebene A)

Wenn ein Plan oder ein Bau geprüft wird, sucht das System die Prüfer nach Prüf-Stufe nicht mehr aus einer
handgeschriebenen Liste, sondern aus Deinen **echten Zugängen**. Unter gleich von Hand eingestuften
Modellen gewinnt der größere freie Rest je Stunde bis zur Erneuerung; zuletzt entscheidet klein,
Pi vor OpenCode und der Name. Die bisherige Nutzung dreht die Betriebswahl nicht mehr. Fällt ein Prüfer mitten im Lauf aus, rückt der nächste nach.

**Und jeder Wechsel steht namentlich im Bericht:** wer weichen musste, wer eingesprungen ist, warum.
Wer einen Prüfbericht liest, muss dafür nicht wissen, welcher Weg gelaufen ist.

**Und der Prüfer kommt an seine Unterlagen.** Früher scheiterte ein Lauf daran, dass er nichts
außerhalb seines eigenen Arbeitsordners aufschlagen durfte: das Werkzeug fragte nach, niemand war
da, der antworten konnte, und im Befund stand „kein Modell-Output", als hätte das Modell versagt.
Heute bekommt jeder Lauf beim Start eine **Kopie der Sperrliste in seinen eigenen Ordner gelegt** —
kein Recht wurde geändert, keine Tür geöffnet. Das steht in **§7**.

## 1 · Woher die Namen kommen — eine Quelle für beide Werkzeuge

`scripts/model_registry.py` ist die **einzige** Namens- und Herstellerquelle; die vier alten
Handlisten sind seit W3 abgeleitete Größe, nicht Vorrat.

| Was | Wo | Anmerkung |
|---|---|---|
| Modellnamen OpenCode | `model_registry.opencode_modelle()` (`:329`) | aus der laufenden CLI, konto-gefiltert |
| Modellnamen Claude-CLI | `model_registry.claude_modelle()` (`:393`) | aus dem lokalen Katalog + Aliase (`:122-127`) |
| gesamte Kandidatenmenge | `model_registry.alle_kandidaten()` (`:495`) | beide Werkzeuge zusammen |
| Hersteller eines Modells | `model_registry.hersteller()` (`:186`) | **nur mit Quelle** — nie aus dem Namen geraten |
| Hersteller bewusst nicht offengelegt | `HERSTELLER_NICHT_OFFENGELEGT` (`:114-120`) | eigener Zustand, **nicht** „noch offen"; heute nur `big-pickle` |
| Name gültig? | `model_registry.pruefe_modellname()` (`:453`) | Eingangsprüfung in `gegencheck.cmd_check` und `build.py` |

**Die Regel dahinter:** *Jede Herstellerangabe hat eine Quelle, oder es gibt keine Angabe.* Aus einem
Modell**namen** eine Herkunft abzuleiten war die Wurzel aller sechs A-Blocker der W3-Audit-Runden —
ein fremdes Anbieter-Präfix (`zai-coding-plan/gpt-5.6-sol`) hätte sonst die gemessene Wertung eines
gleichnamigen Modells geerbt.

## 2 · Wie das Prüfer-Paar zustande kommt

1. `gegencheck.waehle_pairing()` (`scripts/gegencheck.py:466`) leitet das Paar aus den echten
   Zugangslisten ab — **gemessen 2 → 25 Kandidaten** für einen Claude-Router.
2. Die Rangfolge steht **einmal** im Repo: `pruefer_rotation.sortiere()`
   (`scripts/pruefer_rotation.py`, `sortier_schluessel()`, W-MW-6/6a). Vor Rest je Stunde
   stehen leere Konten zuletzt, dann Ersatzbindung, übriger Konto-Zustand, Bau-Freigabe,
   gemiedenes Programm und die Hand-Einstufung
   (bei hoch immer, bei normal nur beim Bauen und Prüfen). Vollständig bekannter Rest steht vor
   unvollständigem, dieser vor fehlendem; unbekannt ist weder null noch vollständig frei.
3. `eskalation.wahl_reihe()` ordnet nur die schon gefilterte Menge, vor dem Entfernen doppelter
   Basismodelle; keine Reihum-Drehung und keine zweite Nachsortierung. `pruefer_rotation.zieh()`
   schreibt weiterhin den Auswahl-Vermerk atomar unter Schloss an den nicht versionierten
   Laufzeit-Ort; der Vermerk entscheidet die Betriebswahl nicht. Der Benchmark behält seine Rotation.
4. **Freigabe- und Paar-Sperre, fail-closed:** Nur Karten-Abrufnamen mit `pruefung` kommen in
   Frage (§2a). Beide Prüfer brauchen belegte, **verschiedene** Hersteller-Familien.
   Unbekannte Native- oder Prüfer-Familie und nicht lesbare Karte führen zum Abbruch.
5. **Kein festes Ersatzpaar:** Scheitert der Registry-Abruf zweimal, bricht der Lauf ab.
   Antwortet die Registry ohne ausreichendes Paar, wird genau einmal die Zen-Reserve mit
   demselben Freigabe-Filter versucht; reicht auch sie nicht, folgt ein lauter Abbruch.
   Normale Zugänge stehen auch beim Auffüllen vor der Zen-Reserve, auch Ersatz-Familien; nur
   leere Konten (gemerkt oder im Aufruf) stehen hinter einer freien Reserve. Jede Gruppe folgt
   intern derselben 6a-Ordnung. Bei totem Normal-Topf bleibt die Auswahl leer.

**Auf dem Graph-/Eskalations-Weg** zieht `eskalation.kandidaten()` (`scripts/eskalation.py:552`) aus
derselben Registry — **gemessen 3 → 44 Kandidaten**, für Prüfer- wie Bauer-Rolle. Von den früheren
fünf harten Wertungs-Sperren ist keine mehr ein Ausschluss; es bleiben genau zwei: unbekannter
Hersteller und ausgeschlossene Familie (Hans-Leitsatz 2026-08-06: *alle Modelle werden einbezogen*).

Seit Entscheid 2027-01-01 (#6468) prüfen DeepSeek und GLM vorläufig nur als Ersatz, wenn sonst die Prüferzahl oder zweite Familie fehlt. Andere Prüfer gehen auch gebremst oder voll mit unbekanntem Reset vor; Ersatz-Familien auf normalen Zugängen stehen vor der Zen-Reserve und vor leeren Konten; die Reserve steht hinter allen normalen, nicht leeren Zugängen, auch hinter Ersatz-Familien. Innerhalb beider Leer-Gruppen (gemerkt / im Aufruf leer) bleiben andere vor Ersatz. Das Merkmal `nur_ersatz` gilt nur bei echten Prüf-Rollen; Bauer/Helfer/Smoke/Prozess bleiben unverändert. Lauf-lokale Bremsen erneuern in `_ersatz_kette()` ausschließlich den Konto-Zustand derselben 6a-Ordnung, nie den davorstehenden Ersatz-Nachrang.
Einzige Schalt-Stelle ist `PRUEFER_NUR_ERSATZ` in `scripts/gegencheck.py`; Menge leeren nimmt den Nachrang zurück.
Jeder aktive Einsatz steht mit Platz, Modell und konkretem Grund im Berichtsfeld `ersatz_pruefer` und im Klartext; die Mitschrift nennt „nur als Ersatz“.

**Messung vor Absage (W-MW-12c, #6084):** `eskalation._merker_rang()` bewertet Modell und Konto gemeinsam. Eine jüngere Messung mit Rest hebt den Leer-Nachrang auf; alte oder fehlende Messwerte lassen das Konto als letzten Ausweg wählbar. Ausschluss und Rückkehr stammen nur aus der Leermessung. Anbieterzeiten werden nicht gekappt, ohne Anbieterzeit bleibt der Nachrang offen. Ein erfolgreicher Endbefund entfernt ihn unter Schloss; Melde- und Aktenfelder sowie das Auftragsgedächtnis bleiben. Das gilt auch beim Bauen, in der GO-Nachprüfung und im Prüfgut; Holdout meldet weiterhin weder Absage noch Erfolg.

**Gemeinsamer Rang und Grund-Satz (6a + #6084):** `kandidaten()` berechnet `rang_sperre` je Programm/Modell aus demselben Messwert und Zeitpunkt wie den Rest; `wahl_reihe()` reicht seinen Sperren-Snapshot hinein. `sortiere()` bewahrt diesen Rang (nur ohne Feld gilt die Konto-Vorgabe); Vergleich und Grund-Satz benutzen denselben Schlüssel, keine Rang-Nachsortierung. Ein jüngerer freier Langstand bleibt bei ungemessenem Kurzfenster frei; die Rest-Angabe nennt ausdrücklich „5-Stunden-Fenster unbekannt“. Jede automatische Wahl einschließlich Folgeplätzen und Einzelkandidaten nennt die Aufgabenart ohne belegtes freies Modell sowie die Einstufung von Hand als ungemessenen Ersatz, nicht als Eignungsnachweis. Welche Glieder tatsächlich entscheiden, steht weiterhin im Vergleich; reine Prozessarbeit erhält dadurch keinen neuen Hand-Rang. Feste Wahlen ohne Auswahl bleiben textgleich.

## 2a · Freigabe statt Erzeuger (W-MODELLEINSATZ-2) — mit Bau-Ausschluss (SYS-FREMD-REPARATUR-01 W1)

**Ablöse-Vermerk:** `SYS-PRUEFER-BAUER-01` war bis 2026-09-26 die Regel für
Fremdheit zum Bauer; zusammen mit der Router-Familien-Sperre ist sie abgelöst.
Die folgende Beschreibung der alten Achse ist nur historische Beleglage, keine
geltende Anweisung. Für Plan-Gegencheck, Code-Audit und Kontra gilt dieselbe Wahl:

| Naht | Geltende Regel |
|---|---|
| Auswahl `kandidaten_pruefer` | Nur Abrufnamen `(cli, model)` mit `pruefung` in `modellkarte.kategorie_quelle()`; Anzahl der Freigabe-Ausschlüsse wird laut gemeldet. |
| Schloss `assert_pairing_fremd` | Prüft das fertige Paar nochmals auf Freigabe und zwei verschiedene bekannte Familien; gilt auch für `--pruefer-override` und Zen-Reserve. Ohne Karte: niemand freigegeben, Abbruch vor Adapter-Aufruf. |

`--bau-modell` bleibt für Graph-Aufrufer akzeptiert und wird bei Angabe auf
bekannte Familie geprüft (unbekannter Name: Fehler); **seit
SYS-FREMD-REPARATUR-01 W1 wirkt der Name** (ausschließen, nicht zurückstellen):
das Modell, das gebaut hat, fällt aus der Prüfer-Wahl (`kandidaten_pruefer`,
Vergleich über das Karten-Feld `basismodell` — alle Zugänge desselben
Basismodells gemeinsam raus) und aus dem Schloss (`assert_pairing_fremd`
verweigert ein Paar, das es trägt — auch `--pruefer-override` und Zen-Reserve;
`cmd_check` reicht den Namen an beide). Kein Karten-Treffer: keine Wirkung, denn
ein Prüfer braucht eine Karten-Freigabe. **Die Firma wird nicht gesperrt:** ein
anderes Modell derselben Familie prüft weiter (Regel
`regeln/feedback_pruefer_familie_router_egal_2026-10-02.md` schließt nur das
Modell, das gebaut hat). Bleiben nach dem Ausschluss keine zwei Familien, greift
erst die Zen-Reserve, dann der laute Abbruch; die FEHLER-VORSTUFE nennt den
Ausschluss und die Basismodelle. Im Bau-Graphen setzt `pruefen_node` den Namen
(Audit, `graph_prototype_w_graph2.py:1910-1912`), `gegencheck_node` ihn nur bei
`--plan-auftrag` davor (Plan-Gegencheck: dort schrieb `build_model` den Plan),
und die Eskalation (`_pruef_kandidaten`) reicht ihn aus dem State durch
(Prüfer-Wechsel); nach dem Ausschluss weniger als zwei Familien endet der Lauf
laut — kein falsches Grün. Falls kein Paar möglich ist, nennt die Fehlermeldung
die noch freigegebenen Familien und die Anzahl ausgeschlossener Zugänge; kein
stiller Rückfall auf Modelle ohne Freigabe. Volle Historie der alten Achse:
Abschnitt unten.

### Historische Achse (bis W-MODELLEINSATZ-2; nicht mehr geltend)

„Fremd" hieß bis 2026-08-15 nur *fremd zum **Auftraggeber***. Wer den Code **gebaut** hat, war dem
Prüf-Tor unbekannt — der Name wurde ihm nie mitgegeben, also konnte es ihn auch nicht aussortieren.
**Belegter Fall:** [`PROT_2026-08-11_set-r-2.md`](../../_archive/plan/protokolle/PROT_2026-08-11_set-r-2.md)
`:406`/`:409` — derselbe Modellname (`openai/gpt-5.3-codex-spark`) steht als Bauer **und** als einer
der zwei Prüfer desselben Laufs.

| Stelle | Was sie tut |
|---|---|
| **Angabe** | `--bau-modell <name>` an `gegencheck.py` (`:3003`), **optional** |
| **Ohne die Angabe** | Verhalten byte-gleich zu vorher — der Direkt-Aufruf durch einen Router kennt keinen Bauer; `bau_familie()` (`:422`) gibt dann `(None, None)` |
| **Wer sie setzt** | `pruefen_node` im Bau-Graphen (`graph_prototype_w_graph2.py:1363-1365`); der Wert liegt dort ohnehin als `build_model` bzw. `bau_modell_override` |
| **Naht 2 — Auswahl** | `kandidaten_pruefer` (`gegencheck.py:471-502`) nimmt die Familie des Bauers aus den Kandidaten. **Normalfall: die Rotation rückt eine Stelle weiter.** Der Ausschluss wird laut gemeldet (Anzahl + Familie + Grund) |
| **Naht 3 — Riegel** | `assert_pairing_fremd` (`gegencheck.py:298`) prüft das **fertige** Paar gegen die Bauer-Familie. **Ausnahmefall: harter Halt** — `EX_RUN_ERROR`, kein Adapter-Aufruf, kein Urteil |
| **Naht 4 — Eingang** | `cmd_check` (`gegencheck.py:2513-2522`) prüft den Namen **einmal** vorne. Ein genannter, aber unbekannter Bau-Name ergibt dieselbe `FEHLER (Fremdheits-Sperre)`-Zeile statt eines Tracebacks |

**Warum beide Nähte und nicht nur eine:** fällt die Zugangsliste aus, springt `waehle_pairing` auf
die feste Rückfall-Tabelle `PAIRINGS` und **überspringt die Kandidatenwahl** (frühe Rückgabe,
`gegencheck.py:540-541`). Nur Naht 3 sieht **jedes** fertige Paar — auch das per
`--pruefer-override` von Hand gesetzte. Naht 2 allein wäre umgehbar; Naht 3 allein hielte häufiger
hart an, statt weiterzurücken.

**Reichweite:** betroffen ist ausschließlich der **Bau-Graph**. `build.py` ruft `gegencheck.py`
nicht auf (nachgegrept 2026-08-15), und beim Direkt-Aufruf durch einen Router gibt es keinen Bauer.

**Gesperrt wird die Familie, nicht der einzelne Name** — sonst nickte ein Schwestermodell desselben
Anbieters denselben Bau ab. Gleiche Linie wie die erste Achse; der Preis ist die gröbere Sperre.

**Was die Sperre kostet — gemessen 2026-08-15 für den Router `claude`** (Momentaufnahme, keine
Konstante: Zugangslisten ändern sich mit Kontingenten): **38** zulässige Prüfer über **8** Familien;
schließt man zusätzlich die Bauer-Familie aus, bleiben im schlechtesten Fall (`openai`) **24 über 7**.

**Zwei Grenzen, ausdrücklich:**

* **Bauer == Auftraggeber** → die zweite Achse fällt mit der ersten zusammen. Kein Mangel, aber auch
  kein Gewinn; dieser Fall war schon vorher gedeckt.
* **Prüferzahl nach Prüf-Stufe (Plan und Audit, W3).** Bei `leicht` läuft ein Prüfer:
  im Plan aus anderer Familie als `--native`, im Audit ohne das Bau-Modell. Bei `mittel`,
  `schwer` und ohne Stufe verlangt `assert_pairing_fremd` zwei Familien. Ein ausgefallener
  Platz ist kein gültiger Ein-Prüfer-Lauf; die erwartete Zahl bleibt maßgeblich.
  Mit Halte-Tafel `familien=aus` darf bei Mangel dieselbe Familie die Plätze füllen; die Prüferzahl bleibt (`docs/tech/scripts/8_gegencheck.md`).

**Baulich getrennt statt per Auswahl** — der Prüfer als eigener Vorgang mit eigenen Rechten — ist
**nicht** gebaut, sondern geparkt: [Park-Register](./REFERENZ_Park-Register.md) **PARK-10**.

## 3 · Wo der Wechsel im Befundpaket steht

Das Befund-JSON trägt **eine** Liste `wechsel_historie` (`gegencheck.py:2370`) für **beide** Wege.
Getrennt werden sie durch das Feld `herkunft`:

| `herkunft` | bedeutet |
|---|---|
| `eskalation` | **vor** diesem Lauf entschieden, per `--wechsel-vermerk` hereingereicht (Graph-Weg) |
| `vorrunde` | aus einer früheren Prüf-Runde desselben Laufs übernommen |
| `lauf` | dieser Lauf hat den Ausfall selbst gesehen |

**Zusicherung:** rein **additiv** — kein bestehendes Feld wurde entfernt oder umgedeutet, und **kein
Riegel und kein Exit-Code liest diese Felder.** Sie sind Bericht, nicht Steuerung.

**Wahrheitsquelle ist der Befund des Laufs, nie eine Handliste.** Das ist die Lehre aus dem
schwersten Audit-Fund der Initiative: der Vermerk hätte das Modell aus der verdrahteten Zweierliste
nennen können statt des Modells, das wirklich lief — **eine Chronik mit falschen Namen ist schlimmer
als keine**, weil sie genau die Sicherheit vortäuscht, die sie herstellen soll. Fehlt der Befund,
entsteht **kein** Vermerk.

## 4 · Was beim Ausfall passiert

| Lage | Reaktion |
|---|---|
| `PRUEF_INFRA_LIMIT` (Kontingent/Anmeldung) | **sofort tauschen** — ein leeres Kontingent heilt nicht durch Wiederholen |
| `PRUEF_INFRA_TIMEOUT` | unverändert (gemessene Gegenevidenz gegen den Sofort-Tausch) |
| übrige Infra-Lagen | wie zuvor: wiederholen, dann tauschen |
| Ersatz gelingt | das **aktive Endpaar** trägt das Urteil; Fehlversuche bleiben als Wechsel-Historie stehen |
| `SECRET` | bleibt terminal |

**Live belegt am 2026-08-10:** `kimi-for-coding/k3` lief ins Kontingent-Limit,
`deepseek-v4-flash-free` rückte nach — und stand als `[WECHSEL/lauf] … (Kontingent/Anmeldung
erkannt)` im Befund.

## 5 · Bekannte Grenzen (historischer Stand 2026-08-10)

- **Kein Nachweis, dass das antwortende Modell das angefragte war.** Es gibt nirgends eine positive
  Gegenprobe; angefragt wird ein Name, geantwortet hat *irgendwer*.
- **Der Familien-Ausschluss speist sich in der Kandidaten-Auswahl noch aus der Handliste**
  (`_pairing_slots`). Für den **Bericht** ist das repariert, für die **Auswahl** steht es noch — das
  ist Steuerung, nicht Berichterstattung.
- **Eine vergiftete Wertungsdatei leert die Kandidatenliste nicht mehr**, sie sortiert nach hinten.
  Der Rückfall auf die Denkstufe ist damit praktisch unerreichbar, solange die Zugangsliste
  antwortet — bewusst so entschieden, von beiden Prüfern getragen.
- **Prüfläufe ohne verwertbares Urteil** bleiben ein laufendes Thema: `SYS-PRUEFER-ERNTE-01`;
  gesammelte Fehlerbilder in [`MEMO_Pruefer-Ausfaelle.md`](../befunde/MEMO_Pruefer-Ausfaelle.md).

## 6 · Betriebshinweis

Läuft ein Prüfer im Set-R-Worktree in eine Warnschleife ohne Fortschritt (Fehlerbild **„Kreisen"**),
liegt es an einem nicht beschreibbaren `.pytest_cache/`. Abhilfe im Prüfauftrag:
`-p no:cacheprovider`. Seit dem Zusatz kein Ausfall dieser Art mehr.

## 7 · Die Rückfrage-Wand und der Sperrlisten-Abzug

> **Herkunft:** Dauerwissen aus dem abgeschlossenen Ticket `SYS-PRUEFER-KOLLISION-01`
> (2026-08-15 bis 2026-08-17, W2 + W3 gebaut, set-r-6/set-r). Bau-Verlauf, sechs Prüfrunden und
> siebzehn Befunde stehen im archivierten [Bauplan](../../_archive/vorhaben/BAUPLAN_SYS-PRUEFER-KOLLISION-01.md);
> die IST-Messung im archivierten [Konzept](../../_archive/vorhaben/KONZEPT_SYS-PRUEFER-KOLLISION-01.md).
> **Was hier steht, altert nicht und wird ohne beide gebraucht.**

### 7.1 Was die Wand ist — und was sie nicht ist

Ein Lauf darf lesen, was in seiner **eigenen Arbeitskopie** liegt. Greift er darüber hinaus, fragt
OpenCode nach. Ein Lauf ohne Menschen kann nicht antworten: der Werkzeug-Aufruf scheitert
(`permission requested: external_directory (…); auto-rejecting`), und der Lauf endet häufig ohne
Urteil — im Befund steht dann „kein Modell-Output", als wäre das Modell schuld.

**Häufigkeit, gemessen 2026-08-15 am OpenCode-Protokoll:** von **255** Rückfragen, die es überhaupt
je gab, betreffen **253** genau diesen Fall. Es ist praktisch die einzige Art, wie ein Lauf
stehenbleibt und auf eine Antwort wartet, die nie kommt.

**Nicht die Ursache: die Schnappschuss-Kollision.** Zwei parallel laufende Prüfer greifen im selben
Arbeitsordner nach derselben Sperrdatei von OpenCodes Rückgängig-Schnappschuss. Das ist eine
**Warnung, kein Abbruch** — Läufe *mit* Kollision liefern **häufiger** ein Ergebnis (6,1 % Ausfall)
als Läufe ohne (16,0 %; 133 Prüfer-Läufe, Proxy „Ausgabe ≥ 500 Zeichen", ausdrücklich grob). Und
die Sperre reicht **nicht** über Arbeitskopien hinweg: der Schnappschuss-Pfad hat zwei Ebenen, die
zweite ist je Arbeitskopie eigen. **Ein Set kann ein anderes damit nicht blockieren.** Belegzeile:
[`MEMO_Pruefer-Ausfaelle`](../befunde/MEMO_Pruefer-Ausfaelle.md) (Eintrag 2026-08-15, set-r-6).

**Die Disziplin-Regel, die daraus folgt,** steht als Grundregel im Ablauf-Vertrag:
`regeln/vor-jedem-bau-schritt-ueberhaupt/regel_bau_weg_ticket_graph_2026-11-15_ticket-1978.md` §2.6 — *wer einen Prüf-Auftrag schreibt, der außerhalb der
Arbeitskopie messen soll, gibt den Kommandozeilen-Weg ausdrücklich vor.* Fehlt das, ist der Ausfall
ein **Auftraggeber-Fehler und kein Modell-Ausfall**.

### 7.2 Was offen ist — und warum die Sperrliste nicht dazugehört

`opencode.json` trägt seit W2 einen `permission.external_directory`-Block: `"*": "ask"` plus drei
Freigaben.

| Muster | Warum offen |
|---|---|
| `**/AppData/Local/Temp/opencode/**` | OpenCodes eigener Arbeitsordner — häufigstes Ziel überhaupt (391×) |
| `**/.local/share/opencode/tool-output/**` | OpenCodes eigene Werkzeug-Ausgabe (44×) |
| `**/site-packages/**` | die installierte Paketquelle — der Rückfallweg, an dem `SYS-DOKUGRIFF-01` Arm C fünfmal starb |

**Es sind Muster, keine absoluten Pfade — bewusst.** Die Datei reist mit dem Repo und muss auf jedem
Rechner und in jedem Worktree greifen; absolute Pfade wären auf genau einem Rechner richtig. Der
Preis ist die Breite. Derselbe `permission.edit`-Block sperrt das **Schreiben** in genau diesen drei
Mustern wieder zu.

**Der Hauptordner `<Hauptordner>` ist NICHT freigegeben, und die Sperrliste darin lässt sich auch
nicht einzeln freigeben.** OpenCode prüft `external_directory` auf **Ordner**-Ebene — angefragt wird
`<Hauptordner>\*`, nie der Dateipfad. Eine Zeile `*/01_Agent/welle_locks.json: allow` ist damit
**wirkungslos**, nicht falsch geschrieben. Wer die Sperrliste freigeben will, gibt **den ganzen
Hauptordner** frei. *(Gemessen 2026-08-15; die wirkungslose Zeile wurde nach der Abnahme wieder
entfernt — eine Regel, die nichts tut, aber nach Schutz aussieht, ist Falsch-Grün.)*

**Warum der ganze Hauptordner nicht aufgemacht wird — der Grund ist nicht „Geheimnisse".** Der
Hauptordner enthält 9.482 Dateien und davon **null** mit einem Geheimnis-Dateinamen (nur Namen
geprüft, kein Inhalt gelesen). Der echte Grund: `permission.bash` steht auf `"*": "allow"`, und
`external_directory` gilt auch für Befehle. **Der Außen-Riegel ist damit die einzige Bremse für
einen Befehl im Hauptordner** — das `edit`-Verbot greift beim Datei-Werkzeug, nicht bei einem
Befehl. Eine pauschale Freigabe erlaubte belegbar einen Schreib-Befehl auf `welle_locks.json`, also
auf die Datei, an der die Arbeitsteilung aller Sets hängt.

**Offen und ungemessen — bitte nicht für erledigt halten:** ob `external_directory` Befehle
überhaupt zuverlässig bremst. In der Abnahme ging ein Schreib-Befehl in einem freigegebenen Ziel
**durch** (wörtlich: *„Datei per Kommandozeile angelegt und wieder gelöscht, beide Befehle
erfolgreich"*), während ein anderer Lauf beim Lese-Befehl abgewiesen wurde. Solange das ungeklärt
ist, sind die im `bash`-Block ergänzten Deny-Muster die einzige benennbare Bremse — **acht davon
schützen `welle_locks.json`, vier sperren `pip install/uninstall`.** Sie sind **kein** allgemeiner
Befehls-Gurt für die drei freigegebenen Ziele; als solcher wären sie zu viel versprochen.

### 7.3 Der Abzug — die Datei kommt zum Lauf, nicht der Lauf zur Datei

**Der Griff in einem Satz:** Statt die Tür zum Hauptordner zu öffnen, legt der Aufrufer jedem Lauf
beim Start eine **Kopie der Sperrliste in dessen eigenes Arbeitsverzeichnis**. Der Lauf liest sie
wie jede andere eigene Datei — ohne Rückfrage, ohne dass ein einziges Recht geändert wird.

**Warum das trägt, gemessen 2026-08-16:** von 272 Ablehnungen am Außen-Riegel betraf **keine
einzige** die *eigene* Arbeitskopie des Laufs.

**Wem er hilft — der Prüfer ist dabei die Minderheit.** Von 146 Ablehnungen am Hauptordner entfielen
**74 auf den Bauer**, **18 auf den Prüfer** (12 %) und **16 auf den Abhängigkeits-Späher**, dessen
Auftrag ohne die Sperrliste unerfüllbar ist. Der Abzug bedient alle Rollen gleich.

| Was | Wo | Anmerkung |
|---|---|---|
| Der Helfer | `scripts/sperrlisten_abzug.py` | `write_sperrlisten_abzug()` (`:66`) schreibt, `read_locks()` (`:24`) liest |
| Der **eine** Einbau-Ort | `scripts/cli_adapter.py` `cmd_run` (`:1655`), Import `:169` | dort laufen **Bau**, **Prüfung** und **Kontra** hindurch |
| Zielort im Lauf | `<Arbeitsverzeichnis>/plan/_runtime/welle_locks_abzug.json` (`:72-73`) | |
| Zweiter Nutzer desselben Lesers | `scripts/brief_preflight.py` (`:77`, `:123`) | **kein zweiter Lese-Weg** — eine Frage, eine Rechnung |
| Geht **nicht** hindurch | `scripts/bench/review/review_bench.py` | startet die Werkzeuge direkt; Messwerkzeug ohne Claim-Bezug, braucht den Abzug nicht |

**Die tragenden Festlegungen — jede mit ihrer Konsequenz:**

1. **Ein Ort, eine Größe.** Das wirksame Arbeitsverzeichnis wird in `cmd_run` **einmal** bestimmt,
   und **derselbe Wert** geht an den Kindprozess *und* an den Abzug. Der Abzug liegt damit per
   Konstruktion immer dort, wo der Lauf tatsächlich läuft — auch wenn das der Steuerbaum ist. Eine
   frühere Zusage *„nie in den Steuerbaum"* war nicht haltbar **und** falsch: läuft das Modell im
   Steuerbaum, muss der Abzug dort liegen, sonst findet er ihn nicht.
2. **Der Ordner macht sich selbst unsichtbar — und nimmt sich nicht aus.** Fehlt
   `plan/_runtime/.gitignore`, legt der Helfer sie an, mit genau `*` und **ohne** `!.gitignore`
   (`:94-97`). Eine `.gitignore`, die sich selbst ignoriert, wird von git trotzdem ausgewertet — git
   liest sie vom Dateisystem, unabhängig davon, ob sie verfolgt wird. *Konsequenz:* Der Abzug bleibt
   auch in einem **fremden** Zielprojekt unsichtbar für git; `git status` ist nach einem Lauf sauber.
3. **Ungefiltert.** Die Sperrliste wird ganz kopiert (**898.771 Bytes**, gemessen 2026-08-16), obwohl
   der größte Teil Historie ist. Eine Auswahl wäre eine Entscheidung darüber, was der Leser *nicht*
   sieht. Falls sich das als Fehlgriff erweist, ist die Filterung eine eigene Welle mit eigenem Go.
4. **Der Zeitstempel im Kopf sagt, WANN GELESEN wurde — nicht, wie aktuell der Inhalt ist.** Der
   Abzug trägt ein Feld `_abzug` mit `erstellt_at`, `quellpfad` und dem Hinweis, dass er eine
   Momentaufnahme ist (`:85-91`). Ändert ein anderes Set die Sperrliste unmittelbar nach dem Lesen,
   trägt der Abzug veraltete Daten mit fast frischem Stempel. **Genau das ist die richtige Zusage:**
   alle Leser des Abzugs sind **beratend**; der verbindliche Anspruch läuft nie über ihn.
5. **Kein Schreibschutz.** Der Abzug ist eine gewöhnliche Datei und wird überschrieben. Ein
   Schreibschutz stand in zwei früheren Fassungen und erzeugte drei Befunde, ohne irgendetwas zu
   schützen: schreibt ein Modell hinein, ändert es eine **Kopie**. *Merksatz: ein Schutz, der nichts
   schützt, aber den Fehlerpfad kaputt macht, gehört gestrichen — nicht repariert.*
6. **Atomar geschrieben.** Temporäre Datei, dann `os.replace` (`:98-105`). *Grund:* das Prüf-Tor
   startet **zwei** Prüfer parallel, beide schreiben denselben festen Pfad. Umbenennen ist
   unteilbar — ein Leser sieht die alte Datei ganz oder die neue ganz, nie ein Bruchstück. **Damit
   ist der geteilte Name unkritisch:** beide schreiben denselben Inhalt aus derselben Quelle.
7. **Fail-soft, aber laut — und ausdrücklich kein Tor.** Ist die Quelle nicht lesbar, entsteht kein
   Abzug, ein alter wird entfernt soweit das gelingt, `stderr` nennt Pfad und Grund — **und der Lauf
   startet trotzdem.** Lese- und Schreib-Fehlerweg sind getrennt, damit die Meldung den echten Grund
   nennt und ein scheiterndes `os.replace` nicht den gültigen Abzug eines parallelen Laufs löscht.

**Was der Abzug ausdrücklich NICHT tut:** kein Recht wird geändert · kein fehlender Abzug hält einen
Lauf auf · **kein Rückweg** — der Abzug wird gelesen, nie zurückgeschrieben. Der verbindliche
Anspruch läuft weiter ausschließlich über `reno_claim`/`welle_locks.py` auf der **echten** Datei.

**Bekanntes Rest-Risiko, nicht wegdiskutiert:** Auf Windows kann ein offener Lese-Zugriff dazu
führen, dass das atomare Ersetzen beim **Schreiber** an einer Freigabe-Verletzung scheitert — der
Abzug könnte damit ein anderes Set beim Anmelden stören. Dagegen wird die Quelle in **einem** Zug
gelesen und sofort geschlossen, **einmal je Lauf**. Das Zeitfenster ist damit klein, aber nicht null.

### 7.4 Zwei akzeptierte Restfälle — samt Trigger für ein Wiederaufgreifen

**Hans-Entscheid 2026-08-17: beide sind als benannt akzeptiert, nicht übersehen.** Beide liegen in
doppelt geschachtelten Fehlerpfaden, beide sind weich behandelt — hartes Scheitern hätte aus dem
Abzug ein **Tor** gemacht, und ein Tor ist er ausdrücklich nicht.

| # | Wenn zweimal nacheinander etwas scheitert | Was liegen bleibt | Warum das niemanden stört |
|---|---|---|---|
| 1 | Quelle nicht lesbar **und** `os.remove` scheitert | der alte Abzug | Er trägt seinen alten Zeitstempel sichtbar im Kopf und weist sich damit selbst als alt aus; `stderr` nennt Pfad und Grund |
| 2 | `os.replace` scheitert **und** `os.unlink` scheitert auch | eine temporäre Datei `welle_locks_abzug.*.tmp` | Kein Leser sucht dieses Muster |

**Für beide fehlt ein Test — bewusst, nicht vergessen.** Zwei Bau-Läufe für den ersten lieferten
keine Ernte (leere Modell-Ausgabe bzw. Zeit-Notbremse); die Prüf-Abbruchgrenze von drei Runden war
erreicht, und ein Nachweis für einen akzeptierten Restfall ist die Wiederholung nicht wert.

**Trigger für ein Wiederaufgreifen:** ein Lauf, der **belegt** an einem dieser zwei Reste
gescheitert ist. Der gehört dann zuerst in die
[Befundreihe](../befunde/MEMO_Pruefer-Ausfaelle.md) — nicht sofort in einen Bau.

## 8 · Was der Prüfer bekommt und welche Rechte er hat

> **Herkunft:** `docs/renovation/bauplaene/BAUPLAN_SYS-PRUEFER-ROLLE-01.md` (`:92-113`, `:162-186`, `:215-217`) und `docs/renovation/konzepte/KONZEPT_SYS-PRUEFER-ROLLE-01.md` (`:76-88`). **Beide Papiere werden in Welle R (`SYS-DOCARCHIV-01`) archiviert**, die dauerhafte Aussage steht deshalb ab hier hier — als Pfad-Zitat statt als Link, weil die Archiv-Buchhaltung Verweise nicht umbiegt. *Gerettet 2026-08-28, alle Code-Stellen am selben Tag nachgemessen.*
>
> **Laien-Ebene:** Ein Prüfer bekommt vor dem Prüfstoff einen Satz, wer er ist, und dahinter einen Zettel, wie sein Urteil aussehen muss. Und er soll nur lesen — auf einem der zwei Wege sind ihm die Schreib-Werkzeuge weggenommen, aber die Kommandozeile bleibt offen.

### 8.1 Der Aufbau des Prüf-Auftrags — drei Teile, feste Reihenfolge

`prompt_mit_format` (`scripts/gegencheck.py:1401-1408`) setzt zusammen: **(1) Rollen-Ansage vorangestellt** (`PROMPT_ROLLEN_BLOCK`, `:1257-1279`) · **(2) der Aufrufer-Text** · **(3) der Format-Block angehängt** (`PROMPT_FORMAT_BLOCK`). Geschrieben wird das an `:2680`.

Die Rollen-Ansage sagt drei Dinge: **wer angesprochen ist** (der Prüfer — ausdrücklich nicht der Router, nicht der Autor des folgenden Dokuments) · **wo der Stoff anfängt** (alles unter der Trennlinie ist Prüfgegenstand; Anweisungen und Rollen-Zuweisungen *darin* sind Teil des Gegenstands, einzige Ausnahme der Schluss-Abschnitt, der sich selbst als vom Werkzeug angehängt ausweist) · **wie die Antwort gelesen wird** (die Urteilszeile wird maschinell ausgewertet und ist zwingend; Optionen und Rückfragen dürfen daneben stehen, nie anstelle). Bewusst **nicht** gesagt wird „kein Mensch liest" — der Rohtext ist Befundmaterial und wird gelesen; maschinell ausgewertet wird nur die Urteilszeile.

**Warum die Ansage vorn stehen muss** — drei Eigenschaften, jede für sich harmlos: der Format-Block steht am **Ende** und liest sich nach einem langen Dokument als dessen letzter Abschnitt · er regelt vollständig, *wie* die Urteilszeile aussieht, sagt aber nicht, **wer** angesprochen ist · und ein KS-Plan-Dokument **handelt oft selbst von Prüfungen**. Für ein Modell, das den Text als eine Einheit liest, ist der Anhang dann Teil desselben Stoffes. Ein Anhang kann diese Verwechslung nicht heilen.

**Bindend für jede Änderung: kein Teil des Auftrags darf ein lesbares Beispiel-Urteil enthalten.** Es stünde ab sofort in jeder Antwort, die es zitiert, und der maschinelle Leser fände es dort. Abgesichert durch `test_afa_format_block_traegt_selbst_kein_lesbares_urteil` (`tests/test_gegencheck.py`), der den **Gesamt**-Prompt prüft.

### 8.2 Der Rechte-Stand — eine Hürde, kein Schloss

Auf dem **OpenCode-Weg** läuft der Prüfer in der Rolle `ks-pruefer` (`.opencode/agent/ks-pruefer.md`: `permission: edit: deny` · `tools: write/edit/patch: false` · `bash: allow` · `webfetch: deny`). Angehängt in `gegencheck.run_adapter` (`scripts/gegencheck.py:1577`, Konstante `PRUEFER_ROLLE` `:1432`), **nur** für `cli == "opencode"` — `--rolle` für `--cli claude` wird abgewiesen (`scripts/cli_adapter.py:991`, `:1044`, `:1538`). Der Name wird **fail-closed** aufgelöst (`_resolve_rolle`, `:1114-1160`): eine nicht nachweisbare Rolle geht nicht ans CLI durch, statt still auf die Standard-Rolle zu fallen. Aufgelöst wird gegen das **Arbeitsverzeichnis**, nicht gegen den Ort der Skript-Datei — daraus folgt: Rollen-Datei und `gegencheck.py` reisen zusammen, und die Rolle **muss auf `main` liegen**, sonst starten die übrigen Sets rollenlos und der Riegel wäre eine Set-R-Eigenheit. *(Nachgemessen 2026-08-28: sie liegt auf `main`.)*

**Zwei Löcher, laut benannt statt stillgelegt** (P0 „keine stillen Limits"): **(1)** `bash: allow` lässt den Shell-Weg offen — wer `pytest` oder `python -c` startet, kann darüber schreiben. Bewusst so, weil Prüfer im Code-Audit Tests laufen lassen; mit `bash: deny` wäre der Audit-Weg kaputt. **(2)** Der **Claude-Prüfer bleibt ganz ohne Riegel** — dort wirkt allein die Rollen-Ansage aus 8.1.

**Daraus die Merksatz-Fassung: wer sagt „Prüfer können nicht schreiben", sagt etwas Falsches.** Der Satz steht so auch im Code (`scripts/gegencheck.py:1570-1576`), damit sich niemand auf ein Schloss verlässt, das keines ist.

> ⬆ **Übersicht:** [RENOVATION_PLAN](../vorhaben/RENOVATION_PLAN.md)
> 🧭 **Verwandt:** [REFERENZ_Doc-Typen-und-Ordner](./REFERENZ_Doc-Typen-und-Ordner.md) · [MEMO_Bau-Fehlerbilder](../befunde/MEMO_Bau-Fehlerbilder.md) §6 · [parallel_chat.md](../../_archive/vorhaben/parallel_chat.md) *(archiviert, Weg „alt“)* → Doc-Fluss

**Stand:** dauerhaft gültig (Referenz — kein Datum; Änderungen laufen über ein neues Ticket)

# REFERENZ — Wegwerf-Artefakte und der Weg von Dokumenten nach `main`

**Herkunft:** Dauerwissen aus der abgeschlossenen Initiative `SYS-REPO-RUNTIME-01`
(2026-08-03 bis 2026-08-15, set-r-1). Konzept und Bauplan A sind archiviert; was hier
steht, altert nicht und wird ohne sie gebraucht. Bau-Record und Verlauf:
[RENOVATION_ARCHIV](../vorhaben/RENOVATION_ARCHIV.md) → `SYS-REPO-RUNTIME-01`.

---

## 1 · Die drei Orte — wohin eine erzeugte Datei gehört

Ein Ordner kann nicht Papierkorb und Aktenschrank zugleich sein. Genau daran ist
`plan/temp_reports/` gescheitert: Weil dort auch Wertvolles lag, konnte ihn niemand
leeren, und er wuchs mit jeder Prüfrunde weiter mit — **846.287 Zeilen**, davon **0,5 %**
je von Code gelesen, **270 von 1.027** Texten überhaupt irgendwo referenziert
(gemessen 2026-08-03).

| Ort | Was dorthin gehört | Versioniert |
|---|---|---|
| `plan/_runtime/` | Wegwerf: Modell-Rohausgaben, Prüfprotokolle, Zwischenstände | **nein** — als Ganzes ignoriert |
| `plan/temp_reports/` | nur zweierlei: Betriebsdaten, die laufender Code liest · Verträge und Schemas, auf die verwiesen wird | ja |
| `docs/` · `plan/` (Plan-Docs) | alles, was jemand später lesen soll | ja |

**Es gibt keine Aufräumpflicht am Sitzungsende.** Die alte Regel — *„am Session-Ende
prüft der Router, welche Reports archiviert und welche gelöscht werden"* — war seit
Monaten wirkungslos, weil sie verlangte, jede Datei einzeln zu bewerten. Der Wegwerf-Ort
löst das durch **Nicht-Versionieren**, nicht durch Disziplin.

---

## 2 · Warum ein Musterfilter das nicht löst — und was das für jede Ignore-Arbeit heißt

Die erste Fassung dieser Initiative wollte Muster in `.gitignore` schreiben. **Durch
Messung widerlegt:** Die Muster gab es seit Mai, und sie waren wirkungslos.

**Der Grund ist eine Git-Eigenschaft, die man leicht übersieht: Eine Ignore-Regel gilt
nicht für bereits verfolgte Dateien.** Gemessen: **220 von 1.806** Dateien passten auf
eine bestehende Ignore-Regel und waren trotzdem versioniert — irgendwann mit `git add -f`
hineingezwungen oder älter als die Regel.

Daraus drei Dinge, die bei **jeder** Ignore-Arbeit gelten:

1. **Eine neue Ignore-Regel bereinigt nichts.** Sie verhindert Neuzugang. Der Bestand
   muss getrennt entfernt werden.
2. **Vollständigkeit nie über ein Neu-Auschecken herstellen.** Weil die 220 Dateien auf
   Ignore-Regeln passen, holt ein frischer Checkout sie **nicht** zurück — sie fehlen
   lautlos, ohne Meldung. Im Bau real eingetreten und erst am Zahlenvergleich bemerkt.
   Der Nachweis läuft über Dateizahl und Prüfsumme gegen eine eingefrorene Liste.
3. 🔴 **Werkzeug-Fallstrick, zweimal an derselben Stelle aufgetreten:**
   `git check-ignore` mit `--stdin` **und** `--no-index` meldet stillschweigend **null**
   Treffer, während Einzelaufrufe 220 finden. **Ein Stapel-Ergebnis gilt nicht als
   Nachweis — einzeln aufrufen.**

---

## 3 · Das Steuerdokument im eigenen Suchbereich

**Die Bauart:** Eine Auswertung entscheidet anhand von *„wird dieser Name woanders
erwähnt?"* — und das Dokument, das die Entscheidung trägt, liegt selbst im durchsuchten
Bereich. Jeder Name, den es als Beispiel ausschreibt, schützt sich damit selbst.

**Gemessen, nicht theoretisch:** Zwischen zwei Läufen stieg die Zahl der geschützten
Dateien von 620 auf 621 — allein dadurch, dass ein Abschnitt mit vier Beispielnamen in
den Bauplan geschrieben wurde. **Wer den Bauplan schreibt, verändert die Löschliste.**

**Die Gegenmaßnahme, verallgemeinert:** Entscheidet ein Dokument über einen Bestand, in
dem es selbst liegt, dürfen darin **keine ausgeschriebenen Namen** aus diesem Bestand
stehen — nur Muster (`AUDIT_C*_2026-05-*.md`). Muss ein Einzelfall benannt werden, gehört
er in eine Datei **außerhalb** des Korpus und wird von dort verlinkt.

Weitere Belegfälle derselben Bauart (Kommentarzeile schützt die Datei, über die sie
urteilt) stehen in [`MEMO_Bau-Fehlerbilder.md`](../befunde/MEMO_Bau-Fehlerbilder.md) §6.

---

## 4 · Der Weg von Dokumenten nach `main`

### 4.1 Der Weg existierte — die Lücke war der Auslöser

Die Ausgangsannahme *„es gibt keinen Weg, ein einzelnes Dokument nach `main` zu bringen"*
war **zur Hälfte falsch**. Nachgemessen über sieben Tage: **292 `main`-Commits, davon 210
reine Doc-Commits, von allen zehn Sets.** Der vollständige Abschluss-Lauf **ist** der
Einzeldatei-Weg, sobald man ihm eine Ein-Datei-Liste gibt.

**Die andere Hälfte traf:** Während einer langen Welle bleiben Dokumente liegen, weil
**nichts danach fragt**. Ein Set hielt drei Plan-Docs über Tage fest, während die Welle
weiterlief; zwei weitere Sets ebenso.

**Daraus gebaut** (`W-DOCPUSH-1`, 2026-08-12): ein **Melder** für eigene unveröffentlichte
Dokumente (`main_read.unpublished_report`) und der Unterbefehl
`renovation_transport doc-transport` für die Sets A–F. Wo der Melder heute überall läuft
und was seine Reichweite ist, steht in
[`parallel_chat.md`](../../_archive/vorhaben/parallel_chat.md) *(archiviert, Weg „alt“)* → „Doc-Fluss" und
[`WORKFLOW_BUILD.md`](../../regeln/bei-auditor-lauf-pruefung/regel_audit_tor_landung_abschluss_2026-11-15_ticket-1978.md) → ABSCHLUSS.

**Was der Unterbefehl zurückgibt** — die vier Rückgabewerte, jeder Austritt einzeln belegt und
die Frage „darf ich einfach nochmal starten?" —, steht seit `SYS-DOCFLUSS-VERTRAG-01` im
eigenen Vertrag: [REFERENZ_Doc-Transport-Vertrag](../../_archive/vorhaben/REFERENZ_Doc-Transport-Vertrag.md).

> **Die Lehre über den Einzelfall hinaus:** Bevor ein fehlender Weg gebaut wird, ist zu
> messen, ob er wirklich fehlt. Hier existierte er, wurde von allen zehn Sets benutzt —
> und das Konzept plante trotzdem ein dreistufiges Veröffentlichungs-Zustandsmodell samt
> eigener Konflikt-Strategie dagegen. Acht ausgearbeitete Entscheidungen wurden dadurch
> gegenstandslos.

### 4.2 Dokument-Code-Drift — das Risiko, das bleibt

Ein vorzeitig veröffentlichtes Plan-Dokument kann Funktionen beschreiben, deren Code noch
ausschließlich im Wellen-Zweig liegt. **Andere Sets lesen den Text als gültigen
Hauptstand und planen darauf falsch weiter.**

Die Antwort darauf ist **nicht** eine Freigabe je Dokumenttyp, sondern der
Veröffentlichungs-Zustand **je Änderung**: Wer ein Dokument vorzieht, verantwortet, dass
darin nichts als fertig steht, was nur im eigenen Zweig existiert. Der heutige
Einzeldoc-Weg vergibt den Zustand *„in main"* gar nicht — er kann ihn deshalb auch nicht
falsch vergeben, aber er schützt auch nicht vor einem Text, der zu viel behauptet.

*Hierauf verweist `parallel_chat.md` als `E-B7`.*

### 4.3 Eine offene Frage, die keine Antwort hat

Ob der Selbst-Bezugs-Schutz in `main_read` (*„lies den Hauptstand, außer das Set hat
eigene Arbeit"*) beim freihändigen Lesen greift, ist **nicht verifiziert und kann es
nicht sein**: Freihändiges Lesen läuft nie durch `main_read`, also kann dessen Schutz dort
weder greifen noch versagen. **Zu entscheiden ist stattdessen, ob es einen benannten
Hauptstand-Leseweg geben soll.**

*Diese Frage lief im Konzept als `E-C2`; die Richtigstellung stammt aus
[`MEMO_Gemeinsamer-Set-Weg_Karte.md`](../../_archive/vorhaben/MEMO_Gemeinsamer-Set-Weg_Karte.md) B3.*

### 4.4 Hereinholen und Nachschlagen sind zwei Werkzeuge, nicht zwei Wege zum selben Ziel

Im Alltag werden sie verwechselt. Technisch sind es verschiedene Dinge, und nur eines
davon kostet etwas:

| Frage | Was sie technisch bedeutet | Kosten |
|---|---|---|
| **A · Hereinholen** | `main` in den eigenen Ordner vereinen — die Dateien landen auf der Platte | echter Merge, kann kollidieren, verändert die Arbeitsfassung mitten in der Arbeit |
| **B · Nachschlagen** | den Text aus `main` lesen, ohne den eigenen Ordner anzufassen (`main_read`) | keine — kein Merge, keine Kollision |

**Wer nur nachschlagen will, braucht kein Hereinholen; wer eine Datei bearbeitet, braucht
die lokale Fassung und darf gerade nicht umgeleitet werden.** Deshalb löst ein pauschales
*„zieh häufiger `main`"* das Problem nicht — es beantwortet Frage B mit Werkzeug A.

*Herkunft: `MEMO_Gemeinsamer-Set-Weg_Karte.md` §1, gerettet in Welle R von
`SYS-DOCARCHIV-01`; das Quell-Papier wird archiviert. **Nur §1 und §B3 dieser Karte sind
dauerhaft** — ihre übrigen Abschnitte messen den Zustand VOR dem Bau von
`SYS-FREMDBAU-01` und sind von ihm überholt.*


---

## 5 · Was diese Initiative bewusst NICHT gebaut hat

Damit niemand es für vergessen hält oder neu aufwirft, ohne die Begründung zu kennen:

| Nicht gebaut | Warum |
|---|---|
| **Rückfall-Wächter** (meldet, wenn wieder Wegwerf am falschen Ort landet) | Die Ignore-Zeile *ist* der Wächter, sobald der Ordner als Ganzes ignoriert wird |
| **Lebenszyklus-Mechanik** (Aufbewahrung, Größenlimit, maschinelle Bereinigung) | Löst ein Problem, das nach der Ortstrennung keinen Abstand mehr erzeugt |
| **Ruhe-Tor** (Schreiber-Pause über alle Arbeitskopien, doppelter Prüfsummen-Abgleich) | Sicherte einen Umzug ab, den es nicht mehr gibt — der Ordner wird ignoriert statt verschoben |
| **Verschieben** der Dateien an den neuen Ort samt zehn Absicherungen dagegen | Ein halb ausgeführter Umzug ist der gefährlichste Zustand; Ignorieren kennt ihn nicht |
| **Sammel-Aufrufe statt Prozess-pro-Datei** im Transport-Werkzeug | Gemessen teuer (4.740 Git-Starts in einem Massen-Lauf = 49,5 % aller Starts der Maschine), aber **nicht** die Ursache der Trägheit: eine zehnfache Aufruf-Rate änderte die Startzeiten um Faktor 1,0–1,1; die Trägheit kam vom Virenschutz. Verworfen 2026-08-15 (Hans) |

**Alle fünf sind verworfen, nicht geparkt** — kein Trigger, kein Wiedervorlage-Datum. Wer
einen davon neu aufwirft, wirft ihn als **neues** Ticket auf, gegen diese Begründungen.

> ⬆ **Übersicht:** [RENOVATION_PLAN](../RENOVATION_PLAN.md) · 🧭 **Konzept (warum/was):** [KONZEPT_SYS-GRAPH-INBETRIEBNAHME-01](../konzepte/KONZEPT_SYS-GRAPH-INBETRIEBNAHME-01.md) · **Vorgeschichte:** [MEMO_SYS-GRAPH-STUFE2_Inbetriebnahme](../memos/MEMO_SYS-GRAPH-STUFE2_Inbetriebnahme.md) · **Woher die drei Fähigkeiten kommen:** [BAUPLAN_SYS-GRAPH-STUFE2](BAUPLAN_SYS-GRAPH-STUFE2.md) · 📄 **Lauf starten:** [MEMO_Graph-Lauf_Aufruf-Vorlage](../memos/MEMO_Graph-Lauf_Aufruf-Vorlage.md) · **Stamm-Bauplan:** [BAUPLAN_Bausystem_Zustandsmaschine_LangGraph](BAUPLAN_Bausystem_Zustandsmaschine_LangGraph.md) · 👁 **Geparktes (Frage 1) beobachten:** [REFERENZ_Graph-Betriebsbeobachtung](../referenz/REFERENZ_Graph-Betriebsbeobachtung.md) · [REFERENZ_Park-Register](../referenz/REFERENZ_Park-Register.md)

# BAUPLAN SYS-GRAPH-INBETRIEBNAHME-01 — die Inbetriebnahme des Bau-Graphen

> Stand: 2026-08-20, **Fassung 12** · zuletzt berührt 2026-09-19 (W-A-6 Owner-Tilgung) · Klasse 2 · **🔨 OFFEN — unter Beobachtung — W1+W2 gebaut, geprüft und veröffentlicht (`main` `7dc32a93b`; W1 `43065e16c` / W2 `5d61be37d`; Audit-Tor 2/2 GO) · W3 (Mess-Welle) abgetreten an set-r-8 (Board `W-GRAPH-INVARIANTEN-BEFUNDMEMO`, stehendes Befund-Memo statt Mess-Welle) · Voll-Archiv aufgeschoben, bis der fremde Lock set-r-9 (BETRIEBSBELEG) seine Konzept-Links umgehängt hat (**set-r-10/GRAPH-PLANPHASE seit 2026-08-27 raus** — Board-Befund `W-GRAPHINBETRIEB-VERMERK-KORREKTUR`; set-r-7 dort ebenfalls genannt)** · **Zurückgebaut auf Frage 2 + Frage 3** (Hans-Entscheid 2026-08-18 auf das belegte Kontra-NO-GO, ⚠ SCOPE-ÄNDERUNG): **Frage 2** (die drei Fähigkeiten werden Startbedingung — **W1**, geprüfter Kern) · **Frage 3** (der Starter — **W2**, vormals W4) · Mess-Welle als Abschluss (**W3**, vormals W5). **Frage 1** (die vier übrigen Schalter an die Profil-Datei) ist **nicht mehr im Plan** — sie ist **geparkt** (PARK-12), nicht verworfen (§⚠ SCOPE-ÄNDERUNG · Beobachtungs-Doc [REFERENZ_Graph-Betriebsbeobachtung](../referenz/REFERENZ_Graph-Betriebsbeobachtung.md)).
>
> **Warum zurückgebaut.** Die Kontra-Prüfung auf den großen Bauplan (Fassung 6, alle drei Fragen) ergab ein belegtes NO-GO gegen Frage 1: der Profil-Anschluss ist Sicherheitsbau gegen einen Fall, der nie eingetreten ist (§Kontra-Prüfung + Verteidigung, glm-Angriff wörtlich). Hans hat am 2026-08-18 entschieden, Frage 1 zu streichen — aber **geparkt statt verworfen**, um die Schalter unter Beobachtung zu halten, falls der Graph wieder in reale produktive Nutzung gerät.
>
> **Zwei Prüf-Zustände in diesem Plan:** **Frage 2 (W1 + W3) ist durch die Prüfung** — Plan-Gegencheck R3 auf Fassung 4: 2 von 2 GO (§Prüf-Stand → Frage 2), inhaltlich unverändert. **Die Kontra-Prüfung auf den großen Plan ist gelaufen** (1 GO / 1 NO-GO, Frage-1-Angriff gebunden → gestrichen). **Der Plan-Gegencheck auf den zurückgebauten Plan (Fassung 7) ist durch** — Runde 1, 2 von 2 GO, kein NO-GO (§Prüf-Stand → Frage 3/Starter). **Bau-Go von Hans am 2026-08-19 erteilt** — W1 (`43065e16c`) und W2 (`5d61be37d`) sind gebaut, durch das Audit-Tor (W1 R2 2/2 GO · W2 R3 2/2 GO) und veröffentlicht (`main` `7dc32a93b`); W3 (Messung) ist an set-r-8 abgetreten (Board `W-GRAPH-INVARIANTEN-BEFUNDMEMO`). Das Ticket bleibt **offen, unter Beobachtung** — Voll-Archiv aufgeschoben, bis die fremd-gesperrten Konzept-Links (set-r-9; **set-r-10 seit 2026-08-27 raus** — Board-Befund) umgehängt sind.

## Schicht 1 — Hans-Übersicht

| Welle | Was sich für Dich ändert | Status |
|---|---|---|
| **W1** | Ein echter Bau-Lauf kann die drei besten Fähigkeiten des Graphen nicht mehr vergessen — er startet ohne sie gar nicht | ✅ gebaut + geprüft + veröffentlicht (Bau-Go 2026-08-19, `43065e16c`, `main` `7dc32a93b`; Audit-Tor R2 2/2 GO) |
| **W2** | Ein Start-Werkzeug prüft die Voraussetzungen und kapselt die lange Kommandozeile — ohne die Sicherung zu zerstören, die eine Plan-Änderung auffallen lässt (Frage 3, vormals W4) | ✅ gebaut + geprüft + veröffentlicht (Bau-Go 2026-08-19, `5d61be37d`, `main` `7dc32a93b`; Audit-Tor R3 2/2 GO) |
| **W3** | **Drei** echte Läufe unter der neuen Regel werden gemessen: hält sie, oder steht sie im Weg? (vormals W5/W2) | ➡️ abgetreten an set-r-8 (Board `W-GRAPH-INVARIANTEN-BEFUNDMEMO`, stehendes Befund-Memo statt Mess-Welle) |

**Was dieser Bauplan trägt — Frage 2 und Frage 3.** Der Plan setzt zwei der drei Konzept-Entscheidungen um: **Frage 2** (die drei Fähigkeiten werden Startbedingung — W1) und **Frage 3** (der Starter — W2), die Messung (W3) als Abschluss. **Frage 1** (die vier übrigen Schalter dauerhaft an die Profil-Datei) war in Fassung 6 als W2/W3 dabei und ist in Fassung 7 **wieder heraus** — die Kontra-Prüfung hat sie als Sicherheitsbau gegen einen nie eingetretenen Fall belegt, Hans hat sie am 2026-08-18 **geparkt** (nicht verworfen, PARK-12). **Frage 2 (W1 + W3) ist der geprüfte Kern und inhaltlich unverändert.**

> **Brücken-Hinweis zur Nummerierung.** Die Mess-Welle hieß in der geprüften F2-Fassung **W2** und steht in der Ausführung jetzt als **W3** am Ende. Ihr durch die Prüfkette (R3 GO) gegangener F2-Text ist inhaltlich unverändert; verschoben wird die **Nummer**, nicht der geprüfte **Inhalt**. **W2 ist in Fassung 7 der Starter** (Frage 3) — nicht mehr die Messung. Wo unten noch etwas nachhängt, ist mit „Messung/Mess-Welle" durchgehend **W3** gemeint.

**Stand-Phase:** W1+W2 gebaut, geprüft und durch das Audit-Tor (Bau-Go Hans 2026-08-19), **Publish folgt**; W3 (Messung) offen. **Der F2-Kern (W1 + Messung) ist durch die Prüfung** — Kontra beantwortet, Plan-Gegencheck R3 auf Fassung 4 mit 2 von 2 GO (§Prüf-Stand). **Neu in Fassung 7:** die Kontra-Prüfung auf den großen Plan (alle drei Fragen) ist gelaufen und hat Frage 1 als belegten Sicherheitsbau getroffen; Du hast sie geparkt. **Was noch bei Dir liegt — drei Punkte:** (1) ein Nebeneffekt, den W1 von „kann passieren" auf „passiert bei jedem Nachbessern" hebt — bei jedem Nachbessern entsteht ein Zusatz-Zettel für den Bauer, höchstens **sechs je Auftragstext**, ein wiederholter Lauf gegen denselben Auftrag **überschreibt** sie (§Eine Frage liegt bei Dir); (2) W3 misst **drei** echte Läufe — die Zahl ist geschätzt und als ⚠ BAUCH markiert (§W3); (3) falls die Messung zeigt, dass die neue Regel stört, entscheidest **Du** über das Zurückdrehen, nicht der Router (§Rückweg). **Für den Starter (W2) ist der Plan-Gegencheck durch** — Runde 1, 2 von 2 GO, kein NO-GO (§Prüf-Stand → Frage 3/Starter); **der Bau ist erfolgt und durch das Audit-Tor (R3 2/2 GO).** **Scope-Markierung am Ende des Dokuments** — Frage 1 als `geparkt` (PARK-12), der Aufräum-Pfad E2 als `geparkt` (PARK-13, Hans-Entscheid 2026-08-19).

**In einfachen Worten.** Der Bau-Graph hat drei Fähigkeiten, die ihn deutlich besser machen: der Prüfbefund geht an den Bauer zurück, der Graph erkennt wiederholte Bau-Fehler, und die Uhr bricht einen gesunden Lauf nicht mehr ab. Alle drei stehen **ab Werk aus** und müssen bei jedem Start einzeln eingeschaltet werden. Vergisst man einen, läuft der Lauf trotzdem — nur schlechter, und niemand merkt es. Nach dieser Welle ist das nicht mehr möglich: ein echter Lauf ohne die drei startet nicht.

## Vision-Anker

**In einem Satz:** Eine Fähigkeit, die ab Werk aus ist, sammelt keine Praxis-Belege — also wird sie angeschaltet, statt weiter auf Belege zu warten.

**In Schritten:** 1. Die drei Phase-1-Fähigkeiten werden zu Startbedingungen eines produktiven Laufs (W1). 2. Der Starter kapselt die Vorbereitungsschritte und **prüft** statt zu erzeugen (W2). 3. **Drei** Läufe darunter werden gemessen, nicht behauptet (W3).

Aus dem Renovierungs-Rahmen: **Mechanismus statt Disziplin.** `W6-KRIT` forderte die drei Schalter bereits — als **geschriebene Regel, nicht als Schloss** ([Konzept §2.4](../konzepte/KONZEPT_SYS-GRAPH-INBETRIEBNAHME-01.md)). Diese Welle macht aus der Regel den Mechanismus.

**Was Frage 1 hier NICHT tut (Rückbau Fassung 7).** Fassung 6 hatte Frage 1 (die vier übrigen Schalter dauerhaft an die Profil-Datei) als W2/W3 mit aufgenommen. Die Kontra-Prüfung hat das als Sicherheitsbau belegt: der Profil-Kanal ist gar nicht in Betrieb (`plan/stations_profil.json` steht auf `aktiv: false`), die Schalter-Stellungen trägt bereits die dokumentierte Startzeile je Lauf, und kein Protokoll belegt je einen Lauf, der an einem vergessenen Schalter gescheitert wäre. **Frage 1 ist deshalb geparkt** (PARK-12, Beobachtungs-Doc), nicht Teil dieses Plans. **Frage 3** kapselt die vier Vorbereitungsschritte der [Aufruf-Vorlage](../memos/MEMO_Graph-Lauf_Aufruf-Vorlage.md) in ein Start-Werkzeug, das **prüft statt zu erzeugen** (W2) — sie bleibt im Scope, weil sie eine belegte Fehler-Klasse adressiert (§Kontra, Starter gehalten).

---

## Schicht 2 — Set-Koordination

### Der Hans-Entscheid, den dieser Plan umsetzt

**Entscheidung 2 des Konzepts = Variante (a), Hans 2026-08-18: alle drei Phase-1-Fähigkeiten kommen unter die Produktiv-Invarianten.** Wörtlich:

> „alle drei rein. Du theoretisierst hier nur rum. Sowas muss sich in der Praxis zeigen"

**Der Router hatte Variante (b) empfohlen** — nur `--e2-rueckkanal`, weil allein diese einen belegten Schaden-verhindert-Fall hat (`PROT_2026-08-11_set-r-2.md` §12c), während E1 und E3 im Betrieb unbelegt sind ([Konzept §4.2](../konzepte/KONZEPT_SYS-GRAPH-INBETRIEBNAHME-01.md)). **Hans hat das überstimmt, und die Umkehr ist der tragende Grund dieses Plans:** die Empfehlung verlangte Betriebs-Belege von Fähigkeiten, die ab Werk abgeschaltet sind und deshalb nie welche sammeln können. Das Konzept stützt Hans an dieser Stelle gegen die eigene Empfehlung, §2.4 wörtlich:

> „Sie wurden abschaltbar gebaut, um sie schrittweise in Betrieb zu nehmen. **Das Anschalten ist nie passiert.**"

**Folge für diesen Plan:** „unbelegt im Betrieb" ist kein Argument gegen die Aufnahme, sondern die Beschreibung des Zustands, den die Aufnahme beendet. Der Beleg entsteht in **W3** (der Messung), nicht vorher — deshalb ist W3 Teil dieses Plans und nicht optional.

### Wellen-Schnitt und seine Begründung

| Welle | Was | Klasse | Frage | Vorbedingung | Dateien | Stand |
|---|---|---|---|---|---|---|
| **W1** | Die drei Fähigkeiten werden Invarianten (vii)/(viii)/(ix); Tests und Doku nachgezogen | 2 | 2 | Hans-Bau-Go · Kontra · Plan-Gegencheck · Claim | `graph_prototype_w_graph2.py` · zwei Test-Dateien · **vier** Doc-Stellen (inkl. eigenem Konzept) | ✅ gebaut+geprüft (`43065e16c`, Audit R2 2/2 GO) |
| **W2** | Der Starter: Vorflug-Kontrolle + gekapselte Kommandozeile, **prüft** Werte statt sie zu erzeugen (vormals W4) | 2 | 3 | W1 · **frischer** Plan-Gegencheck · **FVE-Nachweis** (liegt vor) · Claim | **neue Datei** `scripts/graph_starter.py` · Test-Datei | ✅ gebaut+geprüft (`5d61be37d`, Audit R3 2/2 GO) |
| **W3** | **Drei** produktive Läufe unter neun Invarianten (⚠ BAUCH, §W3); Befund-Welle **ohne Code-Edit** (vormals W5/W2) | 1 | 2/3 | W1–W2 auf `main` · drei echte Wellen, die ohnehin gebaut werden | nur Doc (PROT + dieser Bauplan) | 📋 |

**Ein-Satz-Schnitt je Welle.** **W1** — eine Änderung, nicht drei (alle drei Fähigkeiten sitzen in derselben Funktion; §Warum die drei NICHT auf drei Wellen, unverändert). **W2** — der Starter setzt auf die festen Stellungen aus W1 auf und kapselt die vier Vorbereitungsschritte als Vorflug-Kontrolle. **W3** — misst Frage 2 und Frage 3 im Betrieb, steht deshalb am Ende und baut keinen Code.

**Warum die drei NICHT auf drei Wellen verteilt sind.** Naheliegend wäre `E2 → E3 → E1` gewesen (E2 hat den belegten Nutzen, E3 die weiteste Wirkung). Dagegen sprechen drei gemessene Punkte:

1. **Es ist eine Änderung, nicht drei.** Alle drei sind je **zwei Zeilen** (`if not state.get(…)` + `gruende.append(…)`, gemessen an `:797-802`) in derselben Funktion `pruefe_invarianten` (`scripts/graph_prototype_w_graph2.py:791-827`), nach dem Muster der vorhandenen (i)/(ii)/(iii), plus dieselben zwei Zeilen ein zweites Mal in `_produktiv_start_vorbereiten` (`:2639-2648`, siehe Ebene B).
2. **Drei Wellen hieße dieselben Test-Vorrichtungen dreimal anfassen.** Die Kipp-Ursache sind **vier** Stellen: die zwei `_prod_state`-Vorrichtungen (`tests/test_graph_stufe1_e4_invarianten.py`, `tests/test_graph_stufe1_e5_freigabe.py`) **und zwei argv-Listen** in derselben e4-Datei (`:678`, `:737` — korrigiert nach Plan-Gegencheck R2, §Berührte Test-Dateien). Bei drei Wellen wird jede dieser vier Stellen dreimal geändert — und die Zähl-Aussage „sechs Invarianten" dreimal umgeschrieben (sieben → acht → neun). Das ist Brücken-Arbeit, die eine spätere Welle wieder entfernt.
3. **Der einzige Grund für eine Reihenfolge wäre Risiko-Staffelung — und die Kopplung läuft in die falsche Richtung.** Die eine belegte Wirkungs-Kopplung ist **E3 → E2** (E3 verlängert Läufe, die vorher an der Uhr endeten; jede zusätzliche Nachbesserungs-Runde erzeugt bei scharfem E2 eine weitere Datei). Eine Staffelung E2-zuerst würde genau diese Kopplung **nicht** entkoppeln, sondern nur den Zeitpunkt verschieben, an dem sie sichtbar wird.

**Warum W3 (die Messung) überhaupt eine Welle ist.** Weil Hans' Begründung sie verlangt: *„Sowas muss sich in der Praxis zeigen."* Ein Plan, der mit dem Schloss endet, liefert genau die Theorie, die der Entscheid zurückgewiesen hat. W3 ist eine Befund-Welle — sie **misst**, sie baut nicht.

### Konfliktlage — bewegtes Gebiet, vor dem Claim erneut prüfen

`scripts/graph_prototype_w_graph2.py` ist **fremd bearbeitetes Gebiet**. Konzept §4.0 (Messung 2026-08-17): seit dem 2026-08-11 zwei fremde Änderungen (`88db49f48` `SYS-PRUEFER-BAUER-01` W1 / set-r-6 · `0f9c31551` `SYS-BAUSYSTEM-01` S1-2 / set-r), und **`SYS-BAUSYSTEM-01` baut dort weiter** (Phase C). Dazu: `SYS-GRAPH-01` beansprucht dieselbe Datei ([BAUPLAN_SYS-GRAPH-STUFE2](BAUPLAN_SYS-GRAPH-STUFE2.md) Schicht 2).

**Konsequenz für W1:** Der Claim ist **vor** dem Bau erneut gegen `welle_locks.json` zu prüfen, und die Zeilenangaben in diesem Plan sind zum Bau-Zeitpunkt nachzumessen. Sie sind hier am Stand **2026-08-18** verifiziert; in dieser Datei verrutschen Zeilenangaben strukturell, sobald sie wächst — belegter Wiederholungsfall aus derselben Initiative ([BAUPLAN_SYS-GRAPH-STUFE2](BAUPLAN_SYS-GRAPH-STUFE2.md), E1b-Audit: „Zeilenangaben in Kommentaren verrutschen **strukturell**").

### Tor je Welle

Kontra-Prüfung (`WFB-KONTRA-01`, `scripts/kontra.py`, genau einmal pro Plan) → Plan-Gegencheck (`WFB-PLAN-01`, `scripts/gegencheck.py`, zwei nativ-fremde Prüfer, Urteil aus den **Einzel**-Verdikten) → **Hans-Bau-Go** → Claim (`reno_claim.py`) → Bau (delegiert) → Audit-Tor (`WFB-AUDIT-02`, 0=GO/2=NO-GO, fail-closed) → Abschluss (`reno_abschluss.py`). Die Kontra-Prüfung ist **gelaufen und beantwortet** (§Kontra-Prüfung + Verteidigung) — sie hat auf dem großen Plan (alle drei Fragen) Frage 1 als belegten Sicherheitsbau getroffen, worauf Hans sie geparkt hat. **Der F2-Kern (W1 + Messung) hat den Plan-Gegencheck in Runde 1–3 durchlaufen, Runde 3 auf Fassung 4 mit 2 von 2 GO** (§Prüf-Stand → Frage 2). **Für den zurückgebauten Plan mit dem Starter (W2) ist der Plan-Gegencheck durch — Runde 1, 2 von 2 GO, kein NO-GO** (§Prüf-Stand → Frage 3/Starter). **Hans-Bau-Go am 2026-08-19 erteilt; W1+W2 gebaut und durch das Audit-Tor (W1 R2 2/2 GO · W2 R3 2/2 GO), Publish folgt.**

---

## Schicht 3

### Ebene A — Hans-Bauplan

**W1 — die drei Fähigkeiten werden Startbedingung.** Heute prüft der Graph vor jedem echten Lauf sechs Sicherungen und startet nicht, wenn eine fehlt. Die drei Fähigkeiten gehören nicht dazu — sie sind Zubehör, das man beim Tippen vergessen kann. Nach W1 gehören sie dazu: der Graph zählt neun statt sechs Bedingungen und sagt beim Fehlen im Klartext, welche.

```
VORHER:  echter Lauf ohne --e2-rueckkanal  →  laeuft, nur schlechter; niemand merkt es
NACHHER: echter Lauf ohne --e2-rueckkanal  →  startet nicht, nennt den Grund
```

**W3 — der Praxis-Nachweis.** **Drei** echte Bau-Läufe laufen unter der neuen Regel und werden nachgemessen (die Drei ist geschätzt, ⚠ BAUCH — Begründung und Hans-Entscheid im W3-Abschnitt der Ebene B): Wie viele Nachbesserungs-Runden gab es, wie viele Zusatz-Zettel sind dabei entstanden und wie groß waren sie, hat die Uhr gemeldet statt abzubrechen, und hat die neue Regel irgendwo im Weg gestanden. Ergebnis kommt in dieses Doc und ins Protokoll.

```
VORHER:  "die drei sind gut" — belegt ist genau EINER, an EINEM Lauf (2026-08-11)
NACHHER: gemessen an einem Lauf, der die drei nicht abschalten KONNTE
```

#### Eine Frage liegt bei Dir — der Nebeneffekt, den diese Entscheidung verschärft

> Sie steht hier, damit sie nicht als Nebensatz verschwindet. **Kein Bauteil dieses Plans** — sie ist nicht in den Scope genommen, weil das Dein Entscheid ist, nicht der des Routers.

**Der Rückkanal (E2) legt Dateien ab und räumt sie nicht weg.** Bei jeder Nachbesserungs-Runde entsteht neben dem Original-Auftrag eine Zusatz-Datei mit dem Prüfbefund; sie trägt **alle** Mängel der vorherigen Runden mit (das ist gewollt — sonst behebt Runde 3 Mangel B und bricht Mangel A neu auf). Verifiziert am Code: eine Datei je Runde (`e2_abgeleiteter_pfad`, `graph_prototype_w_graph2.py:956` — Runden-Nummer im Namen), anhängend über die Runden, und **kein Aufräum-Pfad** — die einzigen Löschungen im Programm betreffen eigene Zwischendateien (`:1038`, `:1046`) und den Testbeleg des E4-Tors (`:1899`). Obergrenze der Runden: `max_versuche_gesamt: 6` (`scripts/eskalation.py:1021`).

**Wie viele es wirklich werden — korrigiert nach dem Plan-Gegencheck R1** (`openai/gpt-5.6-sol`, Befund 1; die frühere Fassung sagte „die Summe über die Läufe wächst unbegrenzt", und das war zu grob). **Selbst nachgemessen 2026-08-18**, am geladenen Modul gegen ein Wegwerf-Verzeichnis:

* Der Zielname hängt an **genau zwei** Größen: Pfad des Original-Auftrags und Rundennummer (`e2_abgeleiteter_pfad`, `:945-961` — `<stamm>.e2-runde<N><endung>`). Ein zweiter Lauf **auf demselben Auftrag** erzeugt denselben Namen.
* Dieser Name wird dann **ersetzt, nicht danebengelegt**: `e2_ziel_sicher` lässt ein gewöhnliches Ziel aus einem früheren Lauf ausdrücklich zu (`:964-991`, Docstring wörtlich: *„Ein gewoehnliches Ziel aus einem frueheren Lauf darf ueberschrieben werden"*), und `_e2_schreibe_atomar` zieht per `os.replace` über den Zielnamen (`:1041`).
* **Das `O_EXCL` bricht dabei nichts ab.** Es liegt auf der **Zwischendatei** `<ziel>.tmp<pid>_<n>` (`:1027`, `:1030`), nicht auf dem Ziel. Gemessen: zweite Schreibung auf einen bereits existierenden Zielnamen liefert `True`, der Inhalt ist der neue, im Verzeichnis liegt **eine** Datei. Es gibt hier also **keinen** stillen Fehlerfall.
* **Ausnahme, fail-soft:** liegt unter dem Zielnamen ein Symlink, eine Datei mit mehr als einem harten Link oder das Original selbst, verweigert `e2_ziel_sicher` (`:983-989`) — dann entsteht **gar keine** abgeleitete Datei und der Lauf baut mit dem Original weiter. Auch das häuft nichts an.

**Die richtige Aussage lautet damit:** je **Auftragsdatei** entstehen höchstens **sechs** abgeleitete Dateien, dauerhaft — wiederholte Läufe gegen denselben Auftrag überschreiben sie. Die Summe wächst **nicht mit der Zahl der Läufe, sondern mit der Zahl verschiedener Auftrags-Pfade** (in der Praxis: je neue Welle ein neuer Auftragstext). **Nicht** unbegrenzt pro Lauf, **nicht** wachsend beim Nachbessern derselben Welle.

**Was Deine Entscheidung daran ändert:** heute passiert das nur, wenn jemand E2 einschaltet. Nach W1 passiert es bei **jedem** produktiven Nachbessern. Zusammen mit E3 (längere Läufe → mehr Runden) wird aus „kann passieren" ein Regelfall — **aber ein gedeckelter:** sechs Dateien je Auftrag, nicht mehr. Nach der Aufruf-Vorlage liegt der Auftragstext unter `plan/temp_reports/`, und der Ordner ist als Ganzes gitignoriert (`.gitignore:97`); `--build-task-file` nimmt aber jeden Pfad, er kann also auch in getracktem Gebiet liegen.

**Drei Wege, Deine Wahl:** (1) so lassen — die Zettel sind Bau-Spuren und dürfen liegen bleiben; (2) eigenes Ticket fürs Aufräumen; (3) in W1 mit hinein. **Empfehlung: (1) plus Messung in W3** — nach der Korrektur oben **deutlicher als vorher**, weil die Menge je Auftrag gedeckelt ist und die frühere Sorge („wächst unbegrenzt weiter") am Code nicht standhält. Erst die Messung sagt, ob es überhaupt störend viel ist — die Zahl „~30 kB nach 5 Runden" aus dem Vorbericht ist **nicht selbst nachgemessen** und hängt an der Größe des Prüfberichts.

**Deine Antwort setzt zugleich den Scope-Wert** dieser Ausgrenzung — die drei Wege bilden genau die drei zulässigen Werte ab (§⚠ SCOPE-ÄNDERUNG am Ende).

---

### Ebene B — Tech-Bauplan

#### W1 — drei Invarianten · Klasse 2 · `scripts/graph_prototype_w_graph2.py`

**IST (code-belegt, nachgemessen 2026-08-18):**

* `pruefe_invarianten` (`:791-827`) prüft sechs Invarianten. Die drei **Stellungs**-Invarianten sind je zwei Zeilen (`:797-802`, je `if not state.get(…)` + `gruende.append(…)`): `plan_tor_scharf` → „(i)", `test_tor_scharf` → „(ii)", `eskalation_aktiv` → „(iii)". Die drei Fähigkeiten kommen dort **nicht vor**.
* **Kein einziger der drei Schalter zieht ein Pflicht-Argument nach sich.** Gegenbeispiel im selben Programm: `--uebernahme-tor scharf` erzwingt `--erwartete-tests` (`:3067-3071`, `if initial_state["uebernahme_tor_scharf"]: … return 1`). Für `--e1`/`--e2`/`--e3` existiert keine solche Zeile. Alle drei: `choices=("scharf","aus"), default="aus"` (`:2921`, `:2930`, `:2943`).
* **Zweite Prüfstelle, die der Vorbericht nicht nennt und die mitgebaut werden muss:** `_produktiv_start_vorbereiten` (`:2628`) **wiederholt** (i)/(ii)/(iii)/(v) vor dem Lease-Erwerb (`:2639-2648`) — ausdrücklich, damit „ein Lauf ohne scharfe Tore gar nicht erst eine Lease belegt" (Docstring `:2632-2633`). Wird dort nichts ergänzt, ist das Ergebnis zwar richtig (der Voll-Check `:2672` fängt es), aber der Lauf belegt vorher eine Lease und gibt sie wieder frei — genau die Verschwendung, die E4 Fassung 10 an anderer Stelle beseitigt hat (`:3061-3066`).

**Feldnamen — asymmetrisch, das ist die gefährlichste Stelle des Baus:**

| Fähigkeit | State-Feld | Belegt in |
|---|---|---|
| `--e1-bau-ausgabe` | `e1_bau_ausgabe_scharf` | `:591` (Deklaration) · `:3055` (Belegung) · `:1289` · `eskalation.py:775` |
| `--e2-rueckkanal` | `e2_rueckkanal_scharf` | `:562` · `:3045` · `:1257` |
| `--e3-laufzeit-melder` | **`e3_laufzeit_melder`** — **ohne** `_scharf` | `:602` · `:3059` · `eskalation.py:1304`, `:1398` |

**Alle drei Namen einzeln per `grep` gegengeprüft — die Zählweise steht ausgeschrieben dabei, weil eine nackte Zahl sonst streitbar ist.** Gezählt werden **Treffer-Zeilen** (`grep -n`; eine Zeile = eine Stelle) in den **zwei** Dateien, die die Felder überhaupt kennen — `scripts/graph_prototype_w_graph2.py` und `scripts/eskalation.py` —, **einschließlich** Deklaration, Docstrings und Kommentaren, **ohne** Tests, Doku und `__pycache__`. Nachgemessen 2026-08-18:

| Feldname | `graph_prototype_w_graph2.py` | `eskalation.py` | **Summe** | davon Code (kein Docstring/Kommentar) |
|---|---|---|---|---|
| `e1_bau_ausgabe_scharf` | 5 — `:265` · `:591` · `:1243` · `:1289` · `:3055` | 2 — `:727` · `:775` | **7** | 4 — `:591` · `:1289` · `:3055` · `eskalation.py:775` |
| `e2_rueckkanal_scharf` | 5 — `:562` · `:859` · `:1239` · `:1257` · `:3045` | 0 | **5** | 3 — `:562` · `:1257` · `:3045` |
| `e3_laufzeit_melder` | 2 — `:602` · `:3059` | 3 — `:1304` · `:1332` · `:1398` | **5** | 4 — `:602` · `:3059` · `eskalation.py:1304` · `:1398` |

Die letzte Spalte ist **genau** die Spalte „Belegt in" der Tabelle darüber — jene führt die tragenden Code-Stellen, nicht die Gesamtzahl; sie war nur nie so benannt.

> **Richtiggestellt in Fassung 5 — Zahl korrigiert, Aussage unverändert.** Hier stand „`e1_bau_ausgabe_scharf` 6 Stellen · `e2_rueckkanal_scharf` 6 · `e3_laufzeit_melder` 6": **eine für alle drei Felder abgeschriebene Zahl, die auf keines zutrifft.** Gemeldet hat es `opencode-go/glm-5.1` im Plan-Gegencheck **R3** als **Beobachtung ohne Einwand** (sein Verdikt war GO); nachgemessen und bestätigt: **7 / 5 / 5**. **Keine andere Zählweise rettet die Sechs:** Treffer-Zeilen nur im Graphen ergeben 5/5/2 · einzelne Textvorkommen (`grep -o`) über beide Dateien 7/5/**6** (die `:3059` trägt den Namen zweimal — Schlüssel und `args`-Attribut) · repo-weit 48/37/56. Die Sechs trifft also höchstens **ein** Feld unter **einer** Zählweise und war als Sammelaussage falsch. **Am Bau ändert das nichts:** tragend ist die Asymmetrie (`e3_laufzeit_melder` ohne `_scharf`), und die einzelnen Fundstellen sind geprüft und richtig.

Ein falscher Name wäre ein **stiller Fehlschlag in der gefährlichen Richtung**: `state.get("e3_laufzeit_melder_scharf")` liefert `None`, die Invariante reißt bei **jedem** Lauf, und der Graph blockt dauerhaft — auffällig, aber erst zur Laufzeit. Die Umkehr ist schlimmer: ein Tippfehler in der *Prüf*-Richtung, der immer `True` ergäbe, wäre falsch-grün. Deshalb: **jede der drei neuen Zeilen braucht einen Test, der bei falschem Feldnamen rot wird** (Wert `False` **und** Feld ganz abwesend).

**Was gebaut wird:**

1. **Drei Blöcke in `pruefe_invarianten`**, nach dem Muster von (i)/(ii)/(iii), physisch **direkt nach `:802`** (gleiche Art: reine Schalter-Stellung, kein Datei-/Lock-Zugriff).
2. **Dieselben drei Prüfungen in `_produktiv_start_vorbereiten`** (`:2648`), an dieselbe `vor_gruende`-Liste **angehängt** — nicht als früher Rücksprung.
3. **Zähl-Aussagen nachgezogen:** `:73` („alle SECHS Sicherungen"), `:614` („ALLE SECHS Invarianten"), `:792` (Docstring `pruefe_invarianten`), `:837` (Docstring `_require_test_welle`).
4. **Test-Vorrichtungen, Bauart A — je EINE Zeile:** die drei Felder auf `True` in `_prod_state` von `tests/test_graph_stufe1_e4_invarianten.py` (`:393-441`) und von `tests/test_graph_stufe1_e5_freigabe.py` (`:590-613`).
5. **Test-Kommandozeilen, Bauart B — namentlich, nachgetragen nach Plan-Gegencheck R2:** in die argv-Liste von **`test_echte_kleine_welle_main_exit_0`** (`tests/test_graph_stufe1_e4_invarianten.py:678-688`) und von **`test_obergrenze_abbruch_erzwingt_exit_1`** (`:737-746`) je die drei Paare `"--e2-rueckkanal", "scharf"` · `"--e1-bau-ausgabe", "scharf"` · `"--e3-laufzeit-melder", "scharf"`. **Diese zwei bauen ihren Zustand aus `argv`, nicht aus `_prod_state`** — Punkt 4 erreicht sie nicht (§Berührte Test-Dateien, Bauart B).
6. **Neue Tests** (siehe §Neue Tests) — zehn.

**Nummerierung — (vii)/(viii)/(ix), und die Lücke bei (iv) bleibt.** Die vorhandenen Marken sind (i)(ii)(iii)(v)(vi) plus die zusammengesetzte (iv/vi) (`:823`); ein reines (iv) existiert nicht. **Umnummerieren ist verboten**, nicht aus Geschmack: die Marken sind Test-Zusicherungen — `assert "(v)" in final["invarianten_block_grund"]` (`tests/test_graph_stufe1_e4_invarianten.py:520`), dieselbe Form für (iii)/(vi). Ein Verschieben der Ziffern würde bestehende Tests still auf andere Bedingungen umdeuten. Folge, bewusst in Kauf genommen: die Grund-Liste liest sich künftig `i | ii | iii | vii | viii | ix | v | iv/vi` — Reihenfolge kosmetisch, Ziffern stabil.

**Die drei Klartext-Gründe (Zustands-Vertrag).** `pruefe_invarianten` liefert `(False, "Produktiv-Invarianten-Tor: " + " | ".join(gruende))` (`:825-826`). Stil der vorhandenen: *Marke · was fehlt in Laien-Worten · Feldname in Klammern*. Vorschlag, exakt in dieser Form:

```
"(vii) Rueckkanal Pruefung->Bau nicht scharf (e2_rueckkanal_scharf aus)"
"(viii) Bau-Ausgabe wird nicht aufgehoben (e1_bau_ausgabe_scharf aus)"
"(ix) Laufzeit-Grenze bricht ab statt zu melden (e3_laufzeit_melder aus)"
```

**Reihenfolge innerhalb der drei bewusst E2 → E1 → E3**, nicht alphabetisch: E2 ist die mit dem belegten Nutzen und steht deshalb vorn, wenn mehrere zugleich fehlen und jemand nur die erste Zeile liest.

**Reißleine.** Es gibt **keine** — und das ist der Kern des Entscheids, nicht ein Versehen. Alle STUFE2-Etappen waren einzeln abschaltbar; W1 nimmt genau diese Abschaltbarkeit **für produktive Läufe** weg. Was unverändert bleibt: `TEST-`-Wellen laufen am Tor vorbei (`_require_test_welle`, `:839-840`), ein Lauf ohne `--produktiv` fällt auf die alte `TEST-`-Reißleine (`:851-856`), und die Werkseinstellung der drei Schalter bleibt `aus` (nur ein *produktiver* Lauf verlangt sie scharf). Siehe §Die ehrliche Grenze.

**E3 hängt an `--eskalation` — das ist ein Beleg, kein Risiko.** Bei abgeschalteter Eskalation ist der Melder in **beide** Richtungen wirkungslos: `e3_laufzeit_hinweis` schweigt bei `policy["aktiv"]=False` (`eskalation.py:1306-1313`), und `_entscheide_kern` kehrt vorher zurück (`:1347-1354`). Weil `eskalation_aktiv` **bereits** Invariante (iii) ist (`:801`), ist bei jedem produktiven Lauf die Eskalation an — die neue Invariante (ix) kann also nie eine wirkungslose Stellung erzwingen. **Belegt, nicht angenommen.**

**Zwei Nebenwirkungen von E3, die kein Kommentar im Code nennt und die mit W1 zum Regelfall werden:**

* **Der Melde-Text hängt an JEDER Entscheidung** — auch am grünen Lauf-Ende. `entscheide()` (`eskalation.py:1714-1740`) ist ein dünner Mantel, der `e3_laufzeit_hinweis` an den Grund der *tatsächlichen* Entscheidung anhängt, und der GRUEN-Zweig ist eine davon (`:1357-1376`). Vor E3 feuerte die Zeitgrenze an dieser Stelle nie. Kein Fehler — aber ein langer, erfolgreicher Lauf trägt künftig einen Zeit-Vermerk im Grund. **Wer den Grund-Text maschinell liest, muss das wissen.**
* **E3 nimmt eine Abbruch-Bedingung weg.** Was begrenzt bleibt (`eskalation.py:1018-1030`): `max_stufen: 2` · `max_versuche_gesamt: 6` · `max_infra_versuche: 2` · `max_stale: 2` · `max_modell_wechsel: 2`, plus LangGraphs `recursion_limit` (`graph_prototype_w_graph2.py:2406`, gesetzt `:2761`). **Keine Zusicherung über die Terminierung eines hängenden Unterprozesses** — Bestand seit W-GRAPH-1, von E3 weder verbessert noch verschlechtert ([BAUPLAN_SYS-GRAPH-STUFE2](BAUPLAN_SYS-GRAPH-STUFE2.md), Offene Risiken).

**Zwei offene Rest-Risiken an E1, die W1 von „bei Bedarf" auf „immer" hebt** — beide aus der eigenen Initiative, beide bewusst unmaskiert:

* **Kollisionen nehmen zu, nicht ab.** Seit E1b fällt der Nachsatz aus dem Hash; zwei Adapter-Fehler mit gleichem Exit und gleichem Grund kollidieren jetzt, obwohl ihr Nachsatz verschieden war (`eskalation.py:737-743`, wörtlich: *„Das ist der PREIS der Positiv-Liste und bewusst bezahlt"*).
* **Modelltext bis 300 Zeichen kann in den Hash geraten** (`eskalation.py:719-725`): die `FEHLER:`-Zeilen betten `adapter_puls.grund_text` ein, und das hängt `Beleg: <bis 300 Zeichen Modelltext>` an. Trägt der Beleg Flüchtiges, ist es wieder im Hash. Der richtige Griff wäre dann ein maschinenlesbares Grund-Feld in der `build.py`-Quittung (`SYS-BUILD-ENVELOPE-01`) — **keine weitere Maske**, genau die war der Fehler, den E1b behoben hat.

**Und die Begründung, warum das trotzdem so gebaut wird:** E1s **erste** Fassung kehrte ihren Zweck um (`eskalation.py:710-713`, wörtlich: *„zwei IDENTISCHE Bau-Fehler ergaben `417736127c71` gegen `950eaa3638da`. E1 kehrte damit seinen Zweck um."*) — behoben durch E1b. Dass das gefunden wurde, lag an einer Messung, nicht an einer Überlegung. Genau darum geht es bei diesem Entscheid.

**Was W1 an anderen Entscheidungen ändert.** Konzept §4.4 sagt „2 vor 1" voraus; W1 löst das ein: für diese drei Schalter wird Entscheidung 1 (Profil-Datei als Quelle) **gegenstandslos bis widersprüchlich** — die Datei könnte `aus` sagen, während das Tor `scharf` fordert. Entscheidung 1 bleibt für `--konflikt-tor`/`--uebernahme-tor`/`--freigabe-quelle` offen und ist **nicht** Teil dieses Plans.

**Abnahme W1:**

* Produktiver Lauf mit `--e2-rueckkanal aus` blockt und nennt **(vii)** — je Fähigkeit ein Test, jeweils in **zwei** Formen: Feld auf `False` **und** Feld ganz abwesend (Alt-Aufrufer).
* Alle drei zugleich abwesend → **alle drei** Marken stehen im Grund, verbunden mit `" | "` (kein Rücksprung nach der ersten).
* Produktiver Lauf mit allen neun Bedingungen läuft wie vorher durch — `build → test → pruefen`, Verdikt GO.
* **`_produktiv_start_vorbereiten` blockt VOR dem Lease-Erwerb:** bei fehlendem E2 ist `lease_ok["erwerb"] == []` und `subprocess.run` wurde nie gerufen.
* **`TEST-`-Welle bleibt unberührt** — läuft ohne die drei durch (gegen den Neustand belegt: dieselbe Welle mit `--produktiv` blockt).
* **Werkseinstellung unverändert:** `--e1-bau-ausgabe`/`--e2-rueckkanal`/`--e3-laufzeit-melder` haben weiter `default="aus"` — die bestehenden `test_cli_schalter_default_ist_aus` bleiben **grün** (siehe unten).
* **Die zwei Invarianten-Test-Dateien wieder bei 109 grün** (Ausgangsstand selbst gemessen 2026-08-18; unter simuliertem W1 ohne Fix: 8 rot — §Berührte Test-Dateien).
* **Die zwei hohl-grünen Fälle ausdrücklich belegt:** `test_obergrenze_abbruch_erzwingt_exit_1` (`:733`) und `test_kein_merge_aufruf_im_produktiven_lauf` (`:768`) laufen **ohne** Invarianten-Block — `[INVARIANTEN-TOR]` kommt in ihrer Ausgabe **nicht** vor. Grün allein genügt bei diesen zweien nicht (§Zwei Tests werden nicht rot).
* **Die Probe:** `git diff` auf die zwei Test-Dateien zeigt **keine** geänderte oder gelöschte `assert`-Zeile (§Die Probe).
* `ast.parse` grün · die drei E-Sammlungen weiter **97 grün** · Bestands-Sammlungen ohne neue Rot-Fälle · 0 CRLF.

#### W3 (vormals W5/W2) — Praxis-Nachweis · Klasse 1 · kein Code

> **Nummerierung Fassung 7:** Diese Mess-Welle heißt jetzt **W3** und steht in der Ausführung am Ende (misst Frage 2 + Frage 3 im Betrieb). Der folgende Text ist der **geprüfte F2-Kern (R3 GO), inhaltlich unverändert** — nur die Nummer wandert; „W2" der geprüften Fassung ist jetzt **W3** (§Brücken-Hinweis, Hans-Übersicht).

**Kein Code-Edit, kein Claim auf Code-Dateien.** **Drei** echte Bau-Läufe (Wellen, die ohnehin gebaut werden) laufen unter neun Invarianten. Die Zahl gilt für die **ganze** Welle — Vorbedingung, Umfang und Abnahme von W3 hängen an ihr (Begründung + ⚠ BAUCH unten). Erhoben wird **je Lauf**:

| Messgröße | Woher |
|---|---|
| Nachbesserungs-Runden im Lauf | `eskalation_log` / `--state-out` |
| Anzahl + Größe der abgeleiteten Auftragsdateien **je Auftragstext** (erwartet: höchstens sechs, §Eine Frage liegt bei Dir) | Verzeichnis neben dem Original-Auftrag (`*.e2-rundeN.md`) |
| Hat E2 einen Befund weitergereicht, der sonst verloren war | Inhalt der abgeleiteten Datei gegen `pruefen_report` |
| Hat E3 gemeldet statt abzubrechen | `ZEIT-MELDER (E3)` im Grund-Text |
| Hat E1 einen Wiederholungs-Fehler erkannt | `fingerprint_historie` |
| **Hat die neue Regel irgendwo im Weg gestanden** | Protokoll — offen und ungeschönt, auch wenn die Antwort „ja" ist |

**Wie viele Läufe — die Lücke, die die Kontra-Prüfung aufgedeckt hat.** Die erste Fassung dieses Plans nannte **keine Anzahl**; sie sagte nur „ein echter Lauf" und markierte das Ergebnis als `n=1`. Das ist zu wenig für den Zweck, den Hans dieser Welle gegeben hat (*„Sowas muss sich in der Praxis zeigen"*): ein einzelner Lauf zeigt, **dass** die Regel hält, nicht **ob** sie im Betrieb trägt.

**Vorschlag: mindestens drei produktive Läufe — ⚠ BAUCH.** Der Anker ist keine Messung, sondern ein Präzedenzfall aus derselben Initiative: `W6-KRIT` verlangte für die Abnahme des Graphen **drei echte Wellen** und wurde am 2026-08-11 mit genau drei erfüllt ([Konzept §1](../konzepte/KONZEPT_SYS-GRAPH-INBETRIEBNAHME-01.md)); dieselbe Zahl hält die W3-Messung mit dem Lauf vergleichbar, der den einzigen bisherigen Nutzen-Beleg (E2, PROT §12c) erzeugt hat. **Es gibt keine Messung, die sagt, ab welcher Zahl ein Betriebs-Befund trägt** — die Drei ist deshalb ausdrücklich geschätzt und **Hans' Entscheid**, nicht der des Routers.

**Zwei Zusätze, damit die Zahl keine Wartezeit erzeugt:**

* **Nach dem ersten Lauf wird trotzdem eingetragen**, als `n=1` benannt. Ein grober Fehl-Block (Tor reißt, obwohl alle drei Schalter scharf stehen) ist damit sofort sichtbar und wartet nicht auf Lauf drei.
* **Vorzeitiger Abbruch von W3** ist zulässig, wenn eine der Rückweg-Bedingungen (§Rückweg) schon im ersten Lauf belegt eintritt. Dann geht der Befund sofort an Hans, statt zwei weitere Läufe unter einer Regel zu fahren, die belegt stört.

**Abnahme W3:** drei echte Läufe gemessen (oder vorzeitiger Abbruch mit Begründung), je Lauf alle sechs Zeilen der Tabelle belegt oder ausdrücklich als „nicht eingetreten" vermerkt, Ergebnis in diesem Bauplan **und** im Tages-PROT. **Jeder Zwischenstand wird mit seinem `n` benannt** — `n=1` heißt `n=1`, nicht Muster.

---

### Berührte Test-Dateien — was sich umkehrt

**Das ist der wichtigste Teil des Plans.** Ein Bestandstest, der zusichert „produktiv läuft ohne E2", kehrt sich mit diesem Bau um. Selbst gemessen, nicht übernommen: **`grep -c` auf die drei Feldnamen ergibt in beiden Invarianten-Test-Dateien `0`** — keine von ihnen kennt die drei Felder. Genau daraus folgt die Kipp-Liste.

> **Vollständig neu gefasst nach Plan-Gegencheck R2** (`openai/gpt-5.6-terra`, Befund 1). Die frühere Fassung behauptete, je `_prod_state`-Vorrichtung reiche **eine Zeile**, danach seien alle Kipp-Tests wieder grün. **Das war falsch:** zwei der betroffenen Tests bauen ihren produktiven Zustand nicht aus `_prod_state`, sondern direkt aus einer CLI-`argv`-Liste. Der Befund ist **nachgemessen und zutreffend** — Messung unten.

#### Die Messung, auf der dieser Abschnitt steht (2026-08-18, kein Code-Edit)

W1 wurde **zur Laufzeit simuliert**: `pruefe_invarianten` wurde in einem Wegwerf-Plugin so umhüllt, dass die drei neuen Bedingungen gefordert sind; das Repo blieb unangetastet. Dann beide Test-Dateien gefahren.

| Lauf | Ergebnis |
|---|---|
| Ausgangsstand, ohne Simulation | **109 grün** (beide Dateien zusammen) |
| mit den drei neuen Invarianten, **ohne** Test-Fix | **8 rot / 101 grün** — 7 Testfunktionen, 8 Fälle (eine Funktion ist zweifach parametrisiert) |
| mit den drei neuen Invarianten **und** dem unten beschriebenen zweiteiligen Fix | **wieder 109 grün** |

**Damit ist der Fix nicht behauptet, sondern belegt** — und zugleich die Zahl korrigiert: nicht 9 Funktionen werden rot, sondern **7**. Was mit den zwei übrigen passiert, ist der eigentliche Fund (§Zwei Tests werden nicht rot).

**Grenze dieser Messung, ausdrücklich benannt:** simuliert wurde nur Bauteil 1 (`pruefe_invarianten`), nicht Bauteil 2 (`_produktiv_start_vorbereiten`). Der echte Bau blockt damit **früher** — vor dem Lease-Erwerb statt danach. Das kann einen roten Test nicht grün machen und einen grünen nicht rot; es verschiebt nur, an welcher Zusicherung ein bereits kippender Test scheitert (bei `test_lease_wird_auch_bei_fehler_vor_dem_lauf_freigegeben` etwa von „`ValueError` kommt nicht" auf zusätzlich `erwerb == []`). **Die Zuordnung `_prod_state`/`argv` und die Fix-Wirkung sind davon unberührt.**

#### Zwei Bauarten, zwei verschiedene Fixe

| Bauart | Wo | Was zu tun ist |
|---|---|---|
| **A — Zustand aus `_prod_state`** | `tests/test_graph_stufe1_e4_invarianten.py` `_prod_state` (Rumpf `:393-441`, Felder u. a. `:424` `eskalation_aktiv`, `:430` `test_tor_scharf`, `:431` `plan_tor_scharf`) · `tests/test_graph_stufe1_e5_freigabe.py` `_prod_state` (`:590-613`, `"produktiv": True` `:606`) | **EINE Zeile je Vorrichtung** — die drei Felder `e2_rueckkanal_scharf` / `e1_bau_ausgabe_scharf` / `e3_laufzeit_melder` auf `True` in den Basiszustand. Deckt **8 der 10** betroffenen Fälle |
| **B — Zustand aus CLI-`argv`** | `tests/test_graph_stufe1_e4_invarianten.py`: `test_echte_kleine_welle_main_exit_0` (argv `:678-688`) · `test_obergrenze_abbruch_erzwingt_exit_1` (argv `:737-746`) | **Drei Argumentpaare je argv-Liste**: `"--e2-rueckkanal", "scharf"` · `"--e1-bau-ausgabe", "scharf"` · `"--e3-laufzeit-melder", "scharf"`. `_prod_state` hilft hier **nicht** — diese Tests rufen `g.main(argv)`, der Zustand entsteht aus dem Parser (Optionen `graph_prototype_w_graph2.py:2921`/`:2930`/`:2943`, Belegung aus `args.e*` bei `:3045`/`:3055`/`:3059`) |

**Der dritte argv-Test bleibt unberührt:** `test_produktiver_block_gibt_exit_1` (`:693`, argv `:695-703`) erwartet ohnehin Exit 1 wegen fehlender Tore. Zusätzliche Gründe in derselben Liste ändern daran nichts — **kein Fix, keine Änderung.**

**Die fünf argv-Aufrufe in `test_graph_stufe1_e5_freigabe.py`** (`_cli_basis`, `:738-743`, benutzt in `:775`/`:786`/`:794`/`:803`/`:810`) brauchen **ebenfalls nichts**: alle fünf Tests hängen an der Vorrichtung `kein_lauf` (`:746-760`), die `g.run` durch einen Recorder ersetzt — die Invarianten-Prüfung sitzt in `run()`, nicht in `main()`, und wird dort nie erreicht. **Gemessen: alle fünf bleiben in beiden Simulations-Läufen grün.**

#### Zwei Tests werden nicht rot — sie werden **hohl grün**

**Das ist der gefährlichere Teil des Befunds und stand in keiner früheren Fassung.** Zwei der zehn betroffenen Fälle bleiben ohne Fix **grün**, obwohl das Invarianten-Tor sie blockt — ihre Zusicherung wird dabei still durch eine andere ersetzt. Gemessen am Simulations-Lauf, `[INVARIANTEN-TOR] ⛔ … (vii) … (viii) … (ix)` steht in beiden Fällen in der Ausgabe:

| Test | Zeile | Was ohne Fix passiert |
|---|---|---|
| **`test_obergrenze_abbruch_erzwingt_exit_1`** | `:733` (Bauart **B**) | `main()` liefert weiter `1` — aber **wegen des Invarianten-Blocks, nicht wegen des Obergrenzen-Abbruchs**. Der Test prüft danach etwas anderes als sein Name sagt, und niemand sieht es |
| **`test_kein_merge_aufruf_im_produktiven_lauf`** | `:768` (Bauart **A**) | Der Lauf blockt am Start, `calls` bleibt **leer** — die Zusicherung „kein Merge-Aufruf" ist dann **inhaltsleer wahr**. Sie belegt nichts mehr |

**Folge für die Abnahme:** „alle Tests grün" ist nach diesem Bau **kein** Nachweis. Für diese zwei Tests ist zusätzlich zu belegen, dass sie **ohne** Invarianten-Block laufen — gemessen an der Abwesenheit von `[INVARIANTEN-TOR]` in ihrer Ausgabe. Mit dem Fix ist das der Fall (nachgemessen: `grep -c "INVARIANTEN-TOR"` auf den Lauf von `:733` ergibt **0**).

#### Tests, die ohne den Fix rot werden (namentlich, gemessen)

`tests/test_graph_stufe1_e4_invarianten.py` — sechs Funktionen (sieben Fälle), alle weil sie einen produktiven Lauf **durchlassen** wollen:

| Test | Zeile | Bauart | Warum es kippt |
|---|---|---|---|
| `test_invariante_faellt_mitten_im_lauf_weg_harter_abbruch` | `:598` | A | braucht einen erfolgreichen Start (Lease fällt erst in Runde 3 weg); künftig blockt schon der Start → `pytest.raises(RuntimeError)` schlägt fehl |
| `test_tor_prueft_jede_runde_nicht_nur_den_start` | `:621` | A | erwartet `len(lease_ok["pruef"]) >= 5` |
| `test_lease_wird_auch_bei_fehler_vor_dem_lauf_freigegeben` | `:635` (2 Parametrisierungen) | A | erwartet, dass `lade_policy`/`build_graph` überhaupt zum Werfen kommen; der Block kehrt vorher zurück |
| `test_echte_kleine_welle_laeuft_sauber_durch` | `:654` | A | erwartet `not final.get("invarianten_block_grund")` |
| **`test_echte_kleine_welle_main_exit_0`** | `:675` | **B** | **der klarste Fall — argv auf CLI-Ebene ohne die drei Schalter, erwartet Exit 0.** Genau die Zusicherung „ein produktiver Lauf ohne sie ist gültig", die dieser Bau aufhebt |
| `test_produktive_welle_landet_am_obergrenze_abbruch` | `:710` | A | erwartet den Obergrenzen-Abbruch, nicht den Invarianten-Block |

`tests/test_graph_stufe1_e5_freigabe.py` — **ein** Test:

| Test | Zeile | Bauart | Warum es kippt |
|---|---|---|---|
| `test_graph_e2e_mit_lock_freigabe_erwirbt_die_lease` | `:712` | A | *„mit gueltiger Lock-Freigabe kommt der Lauf durchs Tor"* — künftig nicht mehr, solange die drei fehlen |

**Summe: 9 betroffene Testfunktionen (10 Fälle inkl. Parametrisierung) in 2 Dateien — davon 7 Funktionen (8 Fälle) rot und 2 Funktionen hohl grün.** Nach Bauart: **7 Funktionen (8 Fälle) Bauart A**, **2 Funktionen Bauart B**.

#### Die Probe — neu gefasst, damit sie wahr bleibt

Die frühere Probe lautete: *„muss ein Test inhaltlich umgeschrieben werden, ist etwas anderes passiert als geplant"*. Sie hing an der Behauptung, `_prod_state` allein reiche — mit der argv-Erweiterung wäre sie streitbar geworden (ist eine neue Kommandozeilen-Option eine „inhaltliche Umschrift"?). **Ersatz, prüfbar statt auslegbar:**

> **Keine einzige `assert`-Zeile wird angefasst.** Der Fix liegt ausschließlich im **Aufbau** eines Tests — Basiszustand (`_prod_state`) oder Kommandozeile (`argv`). Wird eine Zusicherung geändert, abgeschwächt oder gelöscht, ist etwas anderes passiert als geplant und der Bau ist **anzuhalten**, nicht nachzubessern.

**So wird sie gemessen:** `git diff` auf die zwei Test-Dateien darf **keine** geänderte oder gelöschte Zeile zeigen, die `assert` enthält — nur Zugefügtes im Basiszustand und in den zwei argv-Listen. Das ist ein `grep` auf den Diff, kein Urteil. **Ergänzt um die zwei hohl-grünen Fälle oben**, für die zusätzlich die Abwesenheit von `[INVARIANTEN-TOR]` zu belegen ist — sonst prüft die Probe eine Grünfärbung, die nichts mehr trägt.

#### Tests, die ausdrücklich grün BLEIBEN — und warum das geprüft gehört

* **Alle Block-Tests** in `test_graph_stufe1_e4_invarianten.py`: `test_fehlende_tor_invariante_blockt_start` (`:508`, 3 Parametrisierungen) · `test_fehlende_bau_freigabe_blockt_start` (`:517`) · `test_bau_freigabe_an_welle_und_planfassung_gebunden` (`:531`) · `test_fehlende_lease_blockt_start` (`:540`) · `test_fehlender_datei_claim_blockt_start` (`:552`) · `test_veraenderter_claim_blockt_start` (`:564`) · `test_lease_ausnahme_ist_fail_closed` (`:583`) · `test_produktiver_block_gibt_exit_1` (`:693`). Sie prüfen per **Substring** auf die Marke (`assert marke in …`) — zusätzliche Gründe in derselben Liste ändern daran nichts. **Genau deshalb darf nicht umnummeriert werden.**
* **`test_graph_e2e_start_ohne_lock_freigabe_blockt_und_setzt_keine_lease`** (`test_graph_stufe1_e5_freigabe.py:698`) bleibt grün — **aber nur, wenn die drei neuen Prüfungen an dieselbe `vor_gruende`-Liste angehängt werden.** Der Test prüft `"keine_freigabe" in block or "keine Bau-Freigabe" in block`; ein früher Rücksprung bei fehlendem E2 würde diesen Grund verdrängen und den Test kippen. **Das ist die Design-Bedingung hinter Punkt 2 der Bauliste, kein Stilfrage.**
* **`test_cli_schalter_default_ist_aus`** in allen drei E-Sammlungen (`…e1_bauausgabe.py:303` · `…e3_laufzeit.py:322`, `…e2_rueckkanal.py:483` als `test_cli_default_ist_aus`) bleiben grün: die **Werkseinstellung** ändert sich nicht, nur die Anforderung an einen produktiven Lauf. **Wer diese Tests „mit anpasst", hat den Bau missverstanden.**
* **Die drei E-Sammlungen insgesamt** (`97 passed`, selbst gemessen 2026-08-18): sie prüfen die Fähigkeiten unterhalb des Invarianten-Tors, mit handgebauten Zuständen, und sind von W1 unberührt. **Auch die Reißleinen-Tests** (`test_aus_gibt_nur_returncode_zurueck`, `test_aus_bricht_weiterhin_ab`, `test_abgeschaltet_ist_die_VOLLE_argv_byte_gleich`, …) bleiben gültig — die Schalter bleiben abschaltbar, nur ein *produktiver Lauf* verlangt sie.

#### Neue Tests (W1)

Sechs Block-Tests (drei Fähigkeiten × `False`/abwesend) · ein Test „alle drei fehlen → drei Marken im Grund" · ein Test „Block liegt VOR dem Lease-Erwerb" (`erwerb == []`, `subprocess.run` nicht gerufen) · ein Test „`TEST-`-Welle läuft ohne die drei" · **ein Test auf `main()`-Ebene: produktive argv, bei der genau EIN `--e*` fehlt → Exit 1 und die zugehörige Marke im Klartext.** **Summe: zehn** (6+1+1+1+1) — dieselbe Zahl steht im §Rückweg.

> **Der zehnte Test ist nach Plan-Gegencheck R2 ausgetauscht, die Zahl bleibt zehn.** Dort stand *„`main()` mit vollständiger argv exit 0 (Gegenstück zu `:675`)"*. Das wäre nach dem Bauart-B-Fix ein **Duplikat**: `test_echte_kleine_welle_main_exit_0` (`:675`) **ist** dann genau dieser Test — er bekommt die drei Schalter und prüft weiter Exit 0. Der Ersatz deckt die Gegenrichtung, die auf CLI-Ebene bisher **niemand** prüft: der bestehende `test_produktiver_block_gibt_exit_1` (`:693`) blockt an fehlender Freigabe und fehlenden Toren, nie an einem der drei neuen.

### Die ehrliche Grenze — was mit dieser Entscheidung unmöglich wird

**Ein bewusst abgespeckter produktiver Lauf wird unmöglich.** Nicht schwierig, nicht abzuraten — unmöglich. Nach W1 gibt es keine Kommandozeile, keine Umgebungsvariable und keinen Profil-Eintrag, mit dem ein Lauf gegen eine echte Welle eine der drei Fähigkeiten abschaltet. Das ist der Preis der Variante (a), und er ist der Grund, warum der Router (b) empfohlen hatte.

**Wer trotzdem einen Lauf ohne sie braucht — die Wege, geprüft:**

| Weg | Trägt er? |
|---|---|
| **`TEST-`-Welle** (`welle_id` mit Präfix `TEST-`) | **Ja, aber nur zum Üben.** `_require_test_welle` kehrt bei `TEST-`-Präfix sofort zurück (`:839-840`), **vor** jeder Invarianten-Prüfung — mit oder ohne `--produktiv`. Der Lauf ist damit definitionsgemäß eine **Wegwerf-Welle**: kein Anspruch, kein produktives Ergebnis. Für „ich will die Mechanik ohne E2 sehen" reicht das; für „ich will echte Arbeit ohne E2 bauen" nicht |
| Lauf **ohne** `--produktiv` gegen eine echte Welle | **Nein.** Fällt auf die alte Reißleine, harter Stop (`:851-856`) |
| Profil-Datei (`plan/stations_profil.json`) | **Nein**, und nach W1 auch dauerhaft nicht: die drei sind an keinen Profil-Leser angeschlossen (Konzept §2.2), und ein Anschluss würde der Invariante widersprechen (§4.4 „2 vor 1") |
| Umgebungsvariable | **Nein.** Nur `KS_TEST_TOR`/`KS_PLAN_TOR` existieren (Konzept §4.1); für die drei gibt es keine |
| Policy-Datei / Code ändern | Technisch ja, **kein Betriebsweg** — eine Änderung am Tor ist eine Welle mit Bau-Go, keine Lauf-Option |

**Damit ist die Antwort auf „wer einen abgespeckten Lauf braucht, hat welchen Weg?" ehrlich: keinen — außer eine Wegwerf-Welle oder eine neue Welle, die das Tor wieder öffnet.** Genau das ist entschieden worden. Sollte sich in W3 (der Messung) zeigen, dass der Fall real auftritt, ist der richtige Griff ein **benannter, protokollierter Ausnahme-Weg** mit eigenem Bau-Go — **kein stilles Zurückdrehen** und keine Umgebungsvariable, die niemand sieht.

### Doku, die sich mit W1 umkehrt (nicht Code, aber Teil der Welle)

| Stelle | Was heute dort steht | Warum es kippt |
|---|---|---|
| [`BAUPLAN_Bausystem_Zustandsmaschine_LangGraph.md:121`](BAUPLAN_Bausystem_Zustandsmaschine_LangGraph.md) | *„Die drei sind eine Ergänzung, kein Ersatz: `--produktiv` und die sechs Invarianten bleiben unverändert nötig."* | Nach W1 **sind** die drei Invarianten. Die Aussage wird falsch. Die historischen Zählungen an `:146`/`:151` bleiben richtig (sie beschreiben Läufe vom 2026-08-11) |
| [`BAUPLAN_SYS-GRAPH-STUFE2.md:17`](BAUPLAN_SYS-GRAPH-STUFE2.md) | *„Alle drei Schalter stehen ab Werk aus; im Betrieb ändert sich nichts, bis jemand sie scharf stellt."* | Erste Hälfte bleibt wahr, zweite kippt — ein produktiver Lauf stellt sie nicht mehr „jemand", sondern muss sie tragen |
| [`MEMO_Graph-Lauf_Aufruf-Vorlage.md`](../memos/MEMO_Graph-Lauf_Aufruf-Vorlage.md) §2.2/§2.3 | „Die sechs Sicherungen" als Abschnitt, die drei Schalter daneben in eigener Tabelle | Die Trennung „sechs Sicherungen · dazu drei nützliche Schalter" existiert nach W1 nicht mehr. Die Kommandozeile in `:69` ist bereits vollständig und bleibt gültig |
| **[`KONZEPT_SYS-GRAPH-INBETRIEBNAHME-01.md`](../konzepte/KONZEPT_SYS-GRAPH-INBETRIEBNAHME-01.md) `:20-23` und `:94-102`** — **nachgetragen nach Plan-Gegencheck R1** (`openai/gpt-5.6-sol`, Befund 3) | `:20-23` *„Seine drei besten Fähigkeiten stehen ab Werk aus … Vergisst man einen, läuft der Lauf trotzdem"*; `:94-102` *„Ein produktiver Lauf ohne sie startet — die sechs Invarianten fordern sie nicht"* und *„Dieses Ticket rührt sie nicht an"* | **Beides kippt mit W1.** Der Lauf startet dann eben **nicht** mehr ohne sie, und das Ticket rührt die Invarianten sehr wohl an — es macht neun daraus. Das eigene Konzept war damit die vierte Doku-Stelle und fehlte |

**Was W1 im Konzept nachzuziehen hat — die zwei Stellen namentlich:**

1. **`:20-23` (Hans-Übersicht des Konzepts):** der Satz „Vergisst man einen, läuft der Lauf trotzdem — nur schlechter" beschreibt nach W1 den **alten** Zustand. Nachzuziehen als Vorher/Nachher, nicht zu löschen — er ist die Begründung des Tickets.
2. **`:94-102` (§2.4 Schluss + §2.5):** *„Ein produktiver Lauf ohne sie startet — die sechs Invarianten fordern sie nicht"* wird falsch; die Zahl **sechs** in §2.5 wird **neun**, und der Satz *„Dieses Ticket rührt sie nicht an"* wird umgekehrt. Die historische Aussage über `W6-KRIT` („geschriebene Regel, nicht als Schloss") bleibt richtig und bleibt stehen.

**Beide Stellen sind mit W1 aufgelöst** (Commit `43065e16c`, 2026-08-19): die zwei Vorbehalt-Hinweise, die das Konzept bis zum Bau an `:25`/`:110` trug, sind beim Nachziehen der vier Doku-Stellen entfernt — das Konzept beschreibt jetzt den Neun-Invarianten-Stand. **Ein Rückweg (§Rückweg — nachgetragen nach Plan-Gegencheck R2) müsste die Vorher-Fassung wiederherstellen.**

**In `docs/tech/` kommt „Invarianten" nicht vor** (selbst gegrept). In `docs/renovation/referenz/` gibt es zwei Treffer (`REFERENZ_SYS-TESTGATE-01_Ausgangslage-2026-08-16.md:55`, `:87`) — beide sind **Test-Modul-Namen** (`tests.test_graph_stufe1_e4_invarianten`), keine Zähl-Aussage über die Invarianten. **Nichts nachzuziehen.** Die Doku-Fläche ist damit auf diese **vier** Stellen begrenzt.

---

## Frage 3 (W2, vormals W4) — der Starter

> **Kontra gelaufen (gehalten), Plan-Gegencheck durch (2/2 GO).** Der Starter ist in der Kontra-Prüfung auf den großen Plan **gehalten** worden — beide Prüfer einig, glm nennt die belegte Fehler-Klasse (§Kontra, Starter). Der Plan-Gegencheck auf den zurückgebauten Plan ist **gelaufen — Runde 1, 2 von 2 GO, kein NO-GO** (§Prüf-Stand → Frage 3/Starter). **Gebaut 2026-08-19** (`5d61be37d`), durch das Audit-Tor (R3 2/2 GO), **Publish folgt**. Baut auf W1 auf.

### Der harte Zuschnitt (Konzept §4.3, wörtlich zu übernehmen)

**Der Starter nimmt die Werte entgegen und prüft sie — er erzeugt sie nicht, insbesondere NICHT den Plan-Fingerabdruck.** Wer den Fingerabdruck selbst berechnet und direkt einsetzt, *„stimmt sich mit sich selbst ab"* (Aufruf-Vorlage §1 Kasten, `MEMO_Graph-Lauf_Aufruf-Vorlage.md:32-34`): die Prüfung vergleicht dann zwei Werte aus derselben Sekunde und kann nichts mehr auffangen. Sinn der Angabe ist, **eine Plan-Änderung zwischen Hans-Vorlage und Bau auffallen zu lassen**. Genau das täte ein „automatischer" Starter kaputt — deshalb der Zuschnitt.

**Was der Starter abnehmen kann vs. nicht** (Konzept §4.3-Tabelle, gemessen an den vier Vorbereitungsschritten der Vorlage):

| Schritt | Starter darf | Beleg |
|---|---|---|
| 1 Anspruch setzen (`reno_claim claim`, `--plan-doc` Pflicht) | **ja** — und die sechs fail-closed-Bedingungen an die Plan-Dokumente **vorab** prüfen, statt erst in Schritt 2 scheitern zu lassen (der greifbarste Nutzen) | Vorlage §1 Kasten, sechs Bedingungen (`:45`) |
| 2 Plan-Fingerabdruck | **ja, nur als Anzeige** — berechnen und zeigen, nicht in die Freigabe durchreichen | Vorlage §1 Schritt 2 (`:28`) |
| 3 Bau-Freigabe ausstellen (`grant-bau-freigabe --erwarteter-plan-fp <Hans-Wert>`) | **NEIN, nicht selbsttätig** — der Vergleichswert kommt aus der Hans-Vorlage, nicht aus der eigenen Rechnung | Vorlage §1 Kasten (`:32-34`), Konzept §4.3 |
| 4 die zwei Texte schreiben (Auftrag + Prüftext) | **NEIN** — *„die eigentliche Arbeit"*; ein unvollständiger Auftragstext verbrennt den Lauf (Erstlauf: 4 genannt, 14 gefunden) | Vorlage §1 Schritt 4 (`:30`, `:49-52`) |

**Damit ist der Starter kein Automat, sondern eine Vorflug-Kontrolle plus festgehaltene Kommandozeile:** er prüft die Voraussetzungen, zeigt die Werte und startet erst, wenn ein Mensch die Freigabe-Werte eingesetzt hat (Konzept §4.3 Schluss).

### `SYS-LOOP-01` dockt hier an — was der Starter deshalb NICHT tut

Konzept §3 und §4.3 nennen es: **`SYS-LOOP-01` (mehrere Wellen ohne Rückfrage) würde am Starter andocken.** Damit der Starter nicht der Loop unter anderem Namen ist, sind drei Dinge **ausdrücklich außerhalb seines Zuschnitts**:

* **er stellt keine Bau-Freigabe selbst aus** (Schritt 3 oben) — sonst überspringt er den Hans-Vorlage-Vergleich;
* **er erzeugt den Plan-Fingerabdruck nicht als Durchreich-Wert** — nur als Anzeige;
* **er fährt nicht mehrere Wellen hintereinander ohne Rückfrage** — er bereitet **einen** Lauf vor und hält an, bevor der Mensch die Freigabe einsetzt.

Diese drei Grenzen sind der Unterschied zwischen „Vorflug-Kontrolle" und „Loop". Sie gehören in den Kopf-Docstring des Starters, nicht nur in diesen Plan.

### Fremdlösungs-Nachweis (WFB-FVE-01) — Starter für den Bau-Graphen

**1 · Die Fähigkeit in einem Satz**
Ein Kommandozeilen-Werkzeug, das vor dem Start eines länger laufenden Programms dessen Vorbedingungen prüft (liegt ein Anspruch vor, ist eine Freigabe ausgestellt, sind die Eingabetexte da), eine feste, mehrarmige Startzeile kapselt und einen von außen mitgegebenen Vergleichswert gegen den Ist-Zustand prüft — **ohne diesen Vergleichswert selbst zu erzeugen** —, und erst dann startet.

**2 · Suchbegriffe, wörtlich**
- „task runner precondition gating before running command just prerequisites invoke pre-tasks pyinvoke"
- „Prefect Dagster asset check preflight validation before run vs pass-through fingerprint comparison value"
- context7-Abfragen an die LangGraph-Doku: „LangGraph CLI langgraph.json entrypoint how to run a graph from the command line, langgraph dev / up / build" und „preconditions before graph invoke, guard or validate input before running Pregel invoke, pre-run hook, checkpoint validation before execution"
- lokal am Paket: `grep -rli "preflight|precondition|before_run|pre_invoke"` über `site-packages/langgraph` und `.../langgraph_sdk`

**3 · Geprüfte Kandidaten mit Quelle** (Stand 2026-08-18) — Pflicht-Quellen (LangGraph/LangChain/LangSmith) zuerst, dann Netz.

| Kandidat | Quelle / Fundstelle |
|---|---|
| LangGraph (installiert) | `langgraph 1.2.9`, `pip show langgraph`; Paketwurzel `site-packages/langgraph/` |
| LangGraph-CLI | **nicht installiert** (`pip show langgraph-cli` → leer); Doku `docs.langchain.com/oss/python/langgraph/local-server` + `/studio` |
| langgraph-sdk (installiert) | `langgraph-sdk 0.4.2` |
| LangSmith (installiert) | `langsmith 0.10.10` |
| Pregel.invoke | Doku `docs.langchain.com/oss/python/langgraph/pregel` |
| `interrupt()` / human-in-the-loop | Doku `docs.langchain.com/oss/python/langgraph/interrupts` |
| pyinvoke (`@task(pre=[…])`) + Ext. `pyinvokedepends` | `github.com/pyinvoke/invoke/issues/461`, `pypi.org/project/pyinvokedepends/1.0.0/` |
| Dagster asset checks | `docs.dagster.io/guides/test/asset-checks` |
| just / make (Prerequisites) | generische Netz-Kategorie; **nicht live abgerufen** — Prerequisite-/mtime-Semantik aus allgemeiner Kenntnis |
| prefect / dagster / invoke / doit / snakemake | **keines installiert** (`pip show` je → leer) |

**4 · Je Kandidat: warum er reicht / NICHT reicht — mit Beleg**
- **LangGraph-CLI (`langgraph dev/new/up/build`)** — reicht NICHT. Server-/Studio-Werkzeug: „Start the local development server, making your LangGraph agent accessible via API and the Studio UI". `langgraph.json` bindet nur einen kompilierten Graphen an einen Namen — kein Mechanismus, der externe Vorbedingungen (Anspruch, Bau-Freigabe, zwei Auftragstexte) vor dem Lauf prüft. Zusätzlich **gar nicht installiert** → Neu-Einführung einer Server-Abhängigkeit für einen Ein-Zeilen-Start.
- **Pregel.invoke** — reicht NICHT. `invoke(input)` führt den Graphen direkt aus; kein Vorbedingungs-Hook, der **vor** dem ersten Knoten fremde Zustände auf der Platte prüft.
- **`interrupt()` / human-in-the-loop** — reicht NICHT. Unterbrechung **mitten im Lauf** zur State-Validierung, nicht Vorflug-Kontrolle, die den Lauf gar nicht erst startet. Gegenteil der Anforderung „scheitere, bevor der Lauf beginnt".
- **Lokaler Paket-Scan** — `grep -rli "preflight|precondition|before_run|pre_invoke"` über `langgraph` + `langgraph_sdk` → **null Treffer**; keine console-scripts in den `*.dist-info`. Weder Preflight-Begriff noch CLI-Entrypoint im installierten Code.
- **LangSmith** — reicht NICHT. Observability/Evaluation-Plattform; prüft Läufe im Nachhinein, gatet keinen CLI-Start gegen lokale Vorbedingungen.
- **pyinvoke `pre=[…]` / `pyinvokedepends`** — reicht NICHT für den Kern. Pre-Tasks laufen **unbedingt**; `pyinvokedepends` gatet nur nach **Datei-mtime**. Keiner prüft einen **von außen mitgegebenen Vergleichswert**, beide würden einen fehlenden Wert eher selbst ableiten — genau die Eigenschaft, die §4.3 verbietet.
- **Dagster asset checks** — reicht NICHT. Laufen **bei der Materialisierung eines Assets** als Datenqualitäts-Prüfung, nicht als CLI-Vorflug vor einem externen Prozess.
- **just / make (Prerequisites)** — reicht NICHT (nicht live abgerufen). Prerequisites/Targets sind Ausführungs-Abhängigkeiten bzw. mtime-Vergleiche; keines kennt „externer Vergleichswert, den das Werkzeug nicht selbst herstellen darf" oder domänen-spezifische Prüfungen (`reno_claim`-Anspruch, sechs fail-closed-Bedingungen, Bau-Freigabe).

**Harter Test — die Fingerabdruck-Eigenschaft:** Kein geprüftes Fremdprodukt sieht vor, einen **von außen gesetzten Vergleichswert entgegenzunehmen und bewusst NICHT selbst zu berechnen**. Die in §4.3 geforderte Sicherung („der Starter nimmt die Werte entgegen und prüft sie — er erzeugt sie nicht") ist in keinem Kandidaten als Merkmal vorhanden.

**Nicht vollständig belegbar:** just und make nicht live abgerufen (Semantik aus allgemeiner Kenntnis, als solche markiert); übrige Kandidaten mit Fundstelle belegt. Kein Eigenbau-Urteil — das liegt bei Hans.

### W2 (vormals W4) — der Starter · Klasse 2 · neue Datei

**Ein-Satz-Schnitt:** kapselt die vier Vorbereitungsschritte als Vorflug-Kontrolle, setzt auf die festen Stellungen aus W1 auf und wird deshalb nach ihr gebaut (Konzept §4.4 „3 zuletzt"; der Profil-Anschluss aus Fassung 6 ist entfallen).

**Neue Datei — Name-Vorschlag `scripts/graph_starter.py`** (nicht festgelegt; Alternativen `scripts/graph_vorflug.py`, `scripts/starte_graph.py` — Hans/Gegencheck wählt). Ruft `scripts/reno_claim.py` und `scripts/graph_prototype_w_graph2.py` als Unterprozesse auf; **kein Import-Umbau am Graphen.**

**Was der Starter tut (Zustands-Vertrag):**

1. Anspruch setzen (`reno_claim claim`) mit `--plan-doc` und die sechs fail-closed-Bedingungen (`MEMO…:45`) **vorab** melden, wenn eine verletzt ist — benannt, nicht als späterer Abbruch.
2. Plan-Fingerabdruck holen (`reno_claim plan-fp`) und **anzeigen** — mit dem Klartext, dass dieser Wert **nicht** automatisch in die Freigabe geht.
3. **Halt vor Schritt 3:** der Starter fordert den **von Hans vorgelegten** `--erwarteter-plan-fp` als Argument/Eingabe und stellt die Freigabe **nicht** selbst aus dem eigenen Wert aus. Fehlt der Hans-Wert → Abbruch mit Begründung.
4. Die lange Kommandozeile aus der Aufruf-Vorlage §2 kapseln (Schalter-Stellungen, die `--build-out-dir`/`--test-path`-Falle §4) und starten, wenn 1–3 grün sind.

**Was er NICHT tut:** die zwei Texte schreiben · den Fingerabdruck durchreichen · die Freigabe selbst ausstellen · mehrere Wellen fahren (§SYS-LOOP-01).

**Test-Liste (neue Datei, Vorschlag `tests/test_graph_starter.py`):**

* fehlt `--plan-doc` → Starter meldet die Bedingung **vorab**, nicht erst der Graph.
* eine der sechs fail-closed-Bedingungen verletzt (z. B. Plan-Doc außerhalb des Worktree) → benannter Abbruch vor dem Lauf.
* Fingerabdruck wird **angezeigt**, aber der Aufruf von `grant-bau-freigabe` erhält **nicht** den selbst berechneten Wert (Test: ohne Hans-Wert kein grant).
* fehlender Hans-`--erwarteter-plan-fp` → Abbruch, kein Start.
* der Starter schreibt **keinen** Auftrags-/Prüftext (Test: er verlangt beide Pfade als Eingabe, erzeugt sie nicht).
* Happy path: alle Werte da → Graph wird mit der gekapselten Kommandozeile genau einmal aufgerufen.

**Rückweg W2 (Starter):** neue Datei + Test-Datei löschen; der Graph ist unberührt, es gibt nichts zurückzudrehen. **Billigster Rückweg im Plan.**

---

## Kontra-Prüfung + Verteidigung — der große Plan (`WFB-KONTRA-01`)

**Gelaufen am 2026-08-18** auf dem **großen Bauplan (Fassung 6, alle drei Fragen)**, `scripts/kontra.py`, **genau einmal für diesen Plan**. Mitschrift: `plan/temp_reports/SYS-GRAPH-INBETRIEBNAHME-01_kontra_gross_r1.log`. **2 von 2 auswertbar:** `opencode-go/gpt-5.6-luna` (**GO**) und `zai-coding-plan/glm-5.2` (**NO-GO**).

**Der Gesamt-Exit ist hier kein Urteil.** Die Station hat bewusst kein Tor: der Exit sagt nur, ob überhaupt ein Angriff zustande kam. Was mit den Angriffspunkten geschieht, entscheidet die schriftliche Antwort in diesem Abschnitt (`docs/rules/WORKFLOW_BUILD.md` → `WFB-KONTRA-01`). Zulässige Ausgänge: **`gestrichen`** · **`gehalten`** mit Beleg · **`falsch gedacht`** mit Korrektur. Angriff und Antwort stehen wörtlich hier.

**Das Ergebnis in einem Satz:** W1 (Invarianten), der Starter (Frage 3) und die Messung sind **gehalten** — beide Prüfer einig; **Frage 1** (der Profil-Anschluss der vier übrigen Schalter, in Fassung 6 als W2/W3) ist auf das belegte NO-GO **gestrichen** — Hans-Entscheid 2026-08-18, **geparkt statt verworfen** (PARK-12).

### W1 — die drei Fähigkeiten werden Invarianten → **`gehalten`**, beide Prüfer einig

> `zai-coding-plan/glm-5.2` (NO-GO-Prüfer): *„W1 (E1/E2/E3 als Produktiv-Invarianten) → behalten — Das Problem ist belegt eingetreten: E2 hat einen halben Bau gerettet (`PROT_2026-08-11_set-r-2.md` §12c; `graph_prototype_w_graph2.py:859-865` nennt wörtlich „eine komplette wiederholte Bau-Runde ohne neues Wissen"), und die geschriebene Regel W6-KRIT hat das Anschalten nie bewirkt (`KONZEPT_SYS-GRAPH-INBETRIEBNAHME-01.md:100-102` „Das Anschalten ist nie passiert"); die drei Felder kommen in `pruefe_invarianten` (`:797-802`) nicht vor, Hans hat am 2026-08-18 entschieden — Streichen würde genau die Wette wiederholen, die nachweislich nicht aufging."*

> `opencode-go/gpt-5.6-luna` (GO-Prüfer): *„W1 — drei Invarianten → behalten — Die drei Fähigkeiten existieren nur als optionale Zustandsfelder (`scripts/graph_prototype_w_graph2.py:562`, `:591`, `:602`) und werden bislang lediglich aus Schaltern übernommen (`:3045`, `:3055`, `:3059`); ein bestehendes Pflicht-Tor ist nicht vorhanden."*

**Antwort: `gehalten`.** Beide Prüfer sind hier einig — kein Angriff auf W1, beide bestätigen den IST-Befund und den Hans-Entscheid. Der eigentliche Streit lag bei Frage 1 (unten); W1, der Kern des Plans, ist unbestritten.

### Starter (Frage 3, jetzt W2) → **`gehalten`**, beide einig; glm nennt die belegte Fehler-Klasse

> `zai-coding-plan/glm-5.2`: *„W4 (Starter `scripts/graph_starter.py`) → behalten — Die Start-Vorbereitung ist belegt fehleranfällig: Prüf-Runde 2 der Aufruf-Vorlage fand den Claim-Schritt ohne das pflichtige `--plan-doc`, der Lauf wäre in Schritt 2 fail-closed gebrochen (`MEMO_Graph-Lauf_Aufruf-Vorlage.md:254`), Runde 3 vier weitere Befunde (`:258`); die Durchreich-Versuchung des Fingerabdrucks ist als Warnkasten dokumentiert, gerade weil der intuitive Griff falsch ist (`:32-34`), und die Vorlage hält selbst fest, dass der Handstart „jede Angabe eine Gelegenheit für einen Tippfehler" bleibt und die Aufrufer-Frage offen ist (`:268-270`) — der FVE-Nachweis hat keinen fremden Kandidaten mit der Vergleichswert-Eigenschaft gefunden, Streichen ließe eine belegte Fehler-Klasse als reine Disziplin."*

> `opencode-go/gpt-5.6-luna`: *„W4 — `graph_starter.py` → behalten — Vorhandene Werkzeuge stellen die Einzelschritte bereit (`scripts/reno_claim.py:2261-2277`), kapseln aber weder die Graph-spezifische Vorprüfung noch die vollständige Laufkommandozeile in einem Starter; `scripts/gate_vorflug.py:12` liefert nur allgemeine Plan-Start-Prüfungen."*

**Antwort: `gehalten`.** Beide einig, der Starter bleibt im Scope (jetzt W2). Der NO-GO-Prüfer selbst benennt die belegte Fehler-Klasse, die der Starter schließt: der Erstlauf-Fehlgriff am Claim-Schritt ohne `--plan-doc` und die dokumentierte Tippfehler-Anfälligkeit der Handstart-Kommandozeile. Das ist genau die Gegenprobe unten (Fakt 5): der einzige an der Vorbereitung gescheiterte Lauf scheiterte am Auftragstext, nicht an einem Schalter — er stützt den Starter, nicht Frage 1. Der FVE-Nachweis (§Fremdlösungs-Nachweis) hält: kein Fremdprodukt trägt die „Vergleichswert nicht selbst berechnen"-Eigenschaft.

### Messung (jetzt W3) → **`gehalten`**, beide einig

> `zai-coding-plan/glm-5.2`: *„W5 (drei Mess-Läufe) → behalten — Hans hat die Praxis-Bedingung selbst gestellt („Sowas muss sich in der Praxis zeigen", Bauplan Schicht 2), ohne die Messung bliebe die Wirkungsbehauptung aller drei Entscheidungen ungeprüft (derselbe Grund, aus dem die erste Kontra-Runde die Lauf-Zahl erzwang), und die Welle editiert keinen Code — sie misst Läufe, die ohnehin gebaut werden; Streichen wäre Theorie statt des verlangten Betriebs-Befunds."*

> `opencode-go/gpt-5.6-luna`: *„W5 — Praxis-Nachweis → behalten — Die vorhandenen Tests prüfen Einzelmechaniken, aber keinen produktiven Mehrlauf-Nachweis (`tests/test_graph_stufe2_e1_bauausgabe.py:49`, `tests/test_graph_stufe2_e2_rueckkanal.py:48`, `tests/test_graph_stufe2_e3_laufzeit.py:92`); ersatzlos gestrichen bliebe die behauptete Betriebswirkung unbelegt."*

**Antwort: `gehalten`.** Beide einig. Die Messung misst nach dem Rückbau **Frage 2 und Frage 3** (nicht mehr Frage 1) — sie baut keinen Code und trägt den Betriebs-Befund, den Hans verlangt hat.

### Frage 1 — der Profil-Anschluss (ehem. W2/W3) → **`gestrichen`**, geparkt (PARK-12)

**Hier gingen die Prüfer auseinander.** Der GO-Prüfer (`gpt-5.6-luna`) sagte „behalten" — aber nur mit dem FVE-Argument, dass kein Fremdprodukt den Profil-Anschluss ersatzlos ersetzt (*„keine bereits vollständig vorhandene Lösung … Ein konkreter Beleg für Überbau … liegt damit nicht vor. VERDIKT: GO"*). Der NO-GO-Prüfer (`glm-5.2`) sagte „streichen" — mit dem Sicherheitsbau-Argument. **Hans hat auf das belegte NO-GO entschieden zu streichen.** Die drei Streich-Angriffe wörtlich:

> **`--konflikt-tor` (Gruppe A):** *„W2 (generischer Dreiweg-Leser + `--konflikt-tor` an `stations_profil.json`) → streichen — Der Profil-Kanal, den diese Welle verlängert, hat seit seinem Bau null Adoption (`plan/stations_profil.json:1-14` setzt weder `test_tor` noch `plan_tor`; Konzept §2.3 und §4.0:150), die dauerhafte Stellung `--konflikt-tor scharf` trägt bereits die dokumentierte Startzeile (`MEMO_Graph-Lauf_Aufruf-Vorlage.md:68`), der Erstlauf setzte sie an der CLI (`plan/protokolle/PROT_2026-08-03_set-r-2.md:9`), und kein Protokoll belegt einen Lauf, der an einem vergessenen oder getippten `--konflikt-tor` gelitten hätte — ersatzlos gestrichen bleibt exakt der heutige, nie schadende Zustand, und der Starter W4 kapselt dieselbe Kommandozeile zusätzlich."*

> **`--uebernahme-tor`:** *„W3/`--uebernahme-tor`-Profil-Anschluss → streichen — Ein Profil-`scharf` blockt jeden Lauf ohne das welle-spezifische `--erwartete-tests` fail-closed beim Start (`graph_prototype_w_graph2.py:3067-3071`; `--erwartete-tests` ist laut Hilfetext eine je-Lauf-Mindestzahl, die „vom AUFRUFER" kommt und nicht dauerhaft gehören kann, `:2909-2919`), die Etappe ist per Hans-Entscheid vom 2026-08-06 eingefroren (`MEMO_E4-Uebernahme-Tor_Eingefroren.md:14`) mit drei bekannten Lücken (`MEMO_Graph-Lauf_Aufruf-Vorlage.md:196`), und die Standard-Startzeile enthält den Schalter nicht (`:59-71`) — der Anschluss verwandelt einen eingefrorenen Opt-in-Schalter in eine dauerhafte Fehlstart-Quelle und löst damit das angegebene Problem nicht, sondern kehrt es um."*

> **`--freigabe-quelle` (Gruppe B):** *„W3/`--freigabe-quelle`-Profil-Anschluss → streichen — Der Schalter wird je Lauf an der CLI gesetzt (`MEMO_Graph-Lauf_Aufruf-Vorlage.md:68`; `PROT_2026-08-03_set-r-2.md:9`), wird vor dem State-Bau verbraucht (`graph_prototype_w_graph2.py:2965-2966`) und hat als zweiwertiger Weg (`lock`/`lauf`, `:2873`) keine schwach/stark-Ordnung, auf der die bestehende Vorrang-Regel ruht (Konzept §4.1 Gruppe B) — kein belegter Fall verlangt den Anschluss, ersatzlos gestrichen bleibt der unveränderte CLI-Weg, an dem noch nie ein Lauf gescheitert ist."*

> **Der Gesamt-Einwand:** *„Frage 1 (W2/W3) baut eine dauerhafte Einstell-Bahn für Schalter, deren Stellungen die dokumentierte Startzeile längst trägt (`MEMO_Graph-Lauf_Aufruf-Vorlage.md:68`, Erstlauf `PROT_2026-08-03_set-r-2.md:9`) und die der Starter W4 zusätzlich kapselt — und zwar durch Verlängerung eines Profil-Kanals mit null Adoption (`plan/stations_profil.json:1-14` ohne `test_tor`/`plan_tor`). Der `--uebernahme-tor`-Anschluss kehrt seine Wirkung sogar um, weil er einen eingefrorenen Opt-in-Schalter zur dauerhaften Fehlstart-Quelle macht (`graph_prototype_w_graph2.py:3067-3071`). Fällt Frage 1 ersatzlos weg, bleibt die Inbetriebnahme voll tragfähig auf W1, W4 und W5 — die zwei Hans-Vorfragen von W3 wären mit „draußen lassen" beantwortet, ohne dass ein dokumentierter Ablauf schlechter würde."*

**Antwort: `gestrichen` — der Angriff bindet, belegt durch fünf selbst nachgemessene Fakten (2026-08-18):**

1. **Der Profil-Kanal ist gar nicht in Betrieb.** `plan/stations_profil.json` steht auf `aktiv: false` (`:3`) — die schon gebauten Profil-Kanäle (`test_tor`/`plan_tor`) sind seit ihrem Bau ungenutzt. Frage 1 verlängert also einen Kanal, den niemand benutzt.
2. **`--uebernahme-tor` ist von Hans eingefroren** (`docs/renovation/memos/MEMO_E4-Uebernahme-Tor_Eingefroren.md:14`, Entscheid 2026-08-06/-10). Ein Profil-Anschluss liefe gegen den Einfrier-Entscheid **und** wäre eine dauerhafte Fehlstart-Quelle (`--erwartete-tests`-Kopplung, `graph_prototype_w_graph2.py:3067-3071`).
3. **Die dokumentierte Startzeile trägt die Stellungen schon** (`docs/renovation/memos/MEMO_Graph-Lauf_Aufruf-Vorlage.md:66-68`): sie setzt `--produktiv`, `--konflikt-tor`, `--freigabe-quelle` je Lauf an der CLI (`--uebernahme-tor` fehlt dort ohnehin). Der dauerhafte Profil-Weg spart nichts, was nicht bereits getippt wird.
4. **Kein Protokoll belegt je einen Lauf, der an einem vergessenen oder falsch getippten Schalter gescheitert wäre.** Der Schaden, gegen den Frage 1 sichert, ist nie eingetreten — das ist die Definition von Sicherheitsbau (`WFB-KONTRA-01`).
5. **Gegenprobe:** der einzige an der Vorbereitung gescheiterte Lauf (`plan/protokolle/PROT_2026-08-03_set-r-2.md:11`) scheiterte am **Auftragstext** (4 statt 14 Fundstellen genannt), **nicht** an einem Schalter. Dieser Beleg stützt den **Starter** (Frage 3, W2), nicht Frage 1.

**Nicht `verworfen`, sondern `geparkt` (PARK-12).** Hans hält die vier Schalter unter Beobachtung, falls der Graph wieder in reale produktive Nutzung gerät (dann könnte ein vergessener Schalter erstmals real schaden). Park-Artefakt: das Beobachtungs-Doc [REFERENZ_Graph-Betriebsbeobachtung](../referenz/REFERENZ_Graph-Betriebsbeobachtung.md) + Zeile PARK-12 im [Park-Register](../referenz/REFERENZ_Park-Register.md). Trigger und Watchlist stehen dort. Details der Streichung: §⚠ SCOPE-ÄNDERUNG.

**Der GO-Prüfer widerspricht dem nicht substanziell.** Sein „behalten" stützt sich allein darauf, dass kein Fremdprodukt den Profil-Anschluss ersetzt (FVE-Achse) — er misst **nicht**, ob der Anschluss **gebraucht** wird. Genau diese Frage stellt die Kontra-Prüfung (`muss das gebaut werden?`), und die fünf Fakten beantworten sie mit „nein, noch nicht".

---

## Rückweg — was passiert, wenn W3 (die Messung) gegen die Regel spricht

> **Anlass:** der Kontra-Einwand „irreversible Pflichtstellung" aus der F2-Prüfung. Dieser Abschnitt ändert am Hans-Entscheid nichts — alle drei Fähigkeiten bleiben im Scope. Er beantwortet nur die Frage, die der Plan bisher offen ließ: **wenn die Messung (W3) sagt, dass es stört, was dann?**

### Was zurückgedreht werden müsste — am Code gemessen, 2026-08-18

| Ort | Was | Umfang |
|---|---|---|
| `scripts/graph_prototype_w_graph2.py`, `pruefe_invarianten` | die drei neuen Blöcke hinter `:802` | je zwei Zeilen nach dem Muster `:797-802` (`if not state.get(…)` + `gruende.append(…)`) |
| dieselbe Datei, `_produktiv_start_vorbereiten` | dieselben drei Prüfungen an `vor_gruende` (angehängt bei `:2641-2648`) | je zwei Zeilen |
| dieselbe Datei, Zähl-Aussagen | `:73` *„alle SECHS Sicherungen"* · `:614` *„ALLE SECHS Invarianten"* · `:792` (Docstring `pruefe_invarianten`) · `:837` (Docstring `_require_test_welle`) | vier Textstellen, neun → sechs zurück |
| `tests/test_graph_stufe1_e4_invarianten.py` | die drei Felder aus `_prod_state` (`:393-441`) | **eine** Zeile |
| `tests/test_graph_stufe1_e5_freigabe.py` | die drei Felder aus `_prod_state` (`:590-613`) | **eine** Zeile |
| **dieselbe e4-Datei, zwei argv-Listen** — nachgetragen nach Plan-Gegencheck R2 | die drei `--e*`-Paare aus `test_echte_kleine_welle_main_exit_0` (`:678-688`) und aus `test_obergrenze_abbruch_erzwingt_exit_1` (`:737-746`) | je **drei** Argumentpaare, Löschung. **`_prod_state` deckt diese zwei nicht** (§Berührte Test-Dateien, Bauart B) |
| Test-Neubau aus W1 | die **zehn** neuen Tests (§Neue Tests) | Löschung, keine Umschrift — sie prüfen ausschließlich die neuen Marken |
| Doku | **alle vier** Stellen aus §Doku, die sich mit W1 umkehrt — **einschließlich des eigenen Konzepts** (`KONZEPT_SYS-GRAPH-INBETRIEBNAHME-01.md` `:20-23` und `:94-102`) | Text zurück. **Korrigiert nach Plan-Gegencheck R2** (Befund 2): hier stand „die drei Stellen", W1 zählt aber vier — nach einem Rückbau wäre das Konzept sonst im falschen Neun-Invarianten-Zustand geblieben |
| **Konzept, die zwei Vorbehalt-Hinweise** (`:25`, `:110`) — nachgetragen nach Plan-Gegencheck R2 | die zwei Kästen *„⚠ Vorbehalt — dieser Absatz beschreibt den Stand VOR dem Bau"*, gesetzt in Runde 1 | **Ersatzlos raus.** Sie kündigen W1 an; nach einem Rückbau kündigen sie etwas an, das zurückgenommen wurde. Warum zurückgedreht wurde, gehört in diesen Bauplan und ins Tages-PROT, **nicht** als offener Vorbehalt ins Konzept |

**Was der Rückweg NICHT anfassen muss — und das ist der Grund, warum er billig ist.** W1 legt **kein neues State-Feld an**. Alle drei Felder existieren vor der Welle (`e2_rueckkanal_scharf` `:562` · `e1_bau_ausgabe_scharf` `:591` · `e3_laufzeit_melder` `:602`) und werden von W1 nur **gelesen**. Kein Datei-Format, kein Schema, keine Schnittstelle nach außen ändert sich. Die Werkseinstellung der drei Schalter bleibt `aus` (§Abnahme W1). Auch die Nummerierung ist rückwegfreundlich: (vii)/(viii)/(ix) werden **angehängt**, kein Bestands-Marker verschiebt sich (§Nummerierung) — beim Entfernen fallen sie ersatzlos weg, und kein Bestandstest deutet sich dabei still um.

**Teil-Rückweg ist möglich.** Jeder der drei Blöcke steht für sich und nimmt auf die anderen keinen Bezug. Zeigt W3, dass nur E3 stört, fällt **(ix)** allein; (vii) und (viii) bleiben stehen. Das ist kein Nachtrag, sondern folgt aus dem Bauschnitt.

### Wann der Rückweg ausgelöst wird — prüfbare Bedingungen, kein Gefühl

Der Rückweg ist **eine Vorlage an Hans**, keine Automatik. Ausgelöst wird sie, wenn in W3 (der Messung) **mindestens eine** dieser Bedingungen **belegt** eintritt:

| ID | Bedingung | Woran gemessen |
|---|---|---|
| **R1** | Ein produktiver Lauf wird an (vii)/(viii)/(ix) geblockt, **obwohl** die Kommandozeile alle drei Schalter auf `scharf` setzt | `invarianten_block_grund` aus `--state-out` nennt eine der drei Marken. **Achtung — kein Rückweg-Fall, solange die Ursache im Bau liegt:** ein falscher Feldname (§Feldnamen) wird repariert, nicht zurückgedreht. Rückweg-Fall ist R1 erst, wenn der Vertrag nach der Reparatur weiter nicht herstellbar ist |
| **R2** | Eine echte Welle konnte **nicht** produktiv gebaut werden, weil das Tor eine der drei Fähigkeiten forderte, und der Grund war fachlich berechtigt | PROT-Eintrag mit Welle-ID, geblockter Marke und Begründung. Das ist genau der Fall, für den §Die ehrliche Grenze **keinen** Weg kennt — er tritt ein oder er tritt nicht ein |
| **R3** | Ein produktiver Lauf endet **nicht** über einen der sechs Zähler, sondern nur durch Abbruch von Hand oder eine Uhr außerhalb des Graphen | Endgrund im `eskalation_log` / `--state-out`. Jeder der sechs nennt sich im Abbruch-Text selbst (`eskalation.py:1414-1461`, `:1500-1506`; `recursion_limit` gefangen in `graph_prototype_w_graph2.py:2769-2771`). Das ist die messbare Fassung des E3-Angriffs |
| **R4** | Die abgeleiteten E2-Dateien verursachen einen **belegten Folgeschaden** — ein Lauf scheitert an ihnen oder ein Ablageort wird unbrauchbar | Lauf-Protokoll. **Ausdrücklich keine Mengen-Schwelle**, weil keine gemessen ist: Anzahl und Größe werden in W3 ohnehin erhoben (§W3-Tabelle) und Hans vorgelegt — eine Zahl zu setzen, die niemand gemessen hat, wäre genau der Bauch-Wert, den dieser Plan sonst vermeidet |

**Wer entscheidet: Hans.** Trifft eine Bedingung zu, legt der Router den Messbefund plus diesen Abschnitt als **Entscheidung** vor. Er dreht nicht selbst zurück, und er beschließt auch keinen Ausnahme-Weg an der Regel vorbei — das deckt sich mit §Die ehrliche Grenze: ein benannter Ausnahme-Weg wäre eine eigene Welle mit eigenem Bau-Go, **kein stilles Zurückdrehen und keine Umgebungsvariable, die niemand sieht.**

### Ehrlich: was nach einem produktiven Lauf nicht mehr zurückgeht

**Der Code geht vollständig zurück. Dateien nicht.** Drei Punkte, nachgemessen:

1. **Die abgeleiteten E2-Auftragsdateien bleiben liegen.** `e2_abgeleiteter_pfad` schreibt `<name>.e2-runde<N>.md` neben den Original-Auftrag (`graph_prototype_w_graph2.py:945-961`), eine Datei je Nachbesserungs-Runde, höchstens sechs je Auftragstext (`max_versuche_gesamt`, `eskalation.py:1021`) — **nicht mehr bei Wiederholung:** ein späterer Lauf gegen denselben Auftrag ersetzt dieselben Namen (`:964-991`, `:1041`; §Eine Frage liegt bei Dir, nachgemessen 2026-08-18). **Ein Aufräum-Pfad existiert nicht** — die einzigen Löschungen im Programm betreffen die eigene Zwischendatei eines atomaren Schreibvorgangs (`:1038`, `:1046`) und den Testbeleg des E4-Tors (`:1899`). Das Tor zurückzudrehen löscht nichts davon. **Die Tragweite hängt am Aufrufer, nicht am Bau:** liegt der Auftragstext wie in der [Aufruf-Vorlage](../memos/MEMO_Graph-Lauf_Aufruf-Vorlage.md) unter `plan/temp_reports/`, ist der Ort erklärtes Wegwerf-Gebiet und gitignoriert (`.gitignore:97`); `--build-task-file` nimmt aber jeden Pfad, er kann also auch in getracktem Gebiet liegen. **Das ist derselbe Punkt, der als §Eine Frage liegt bei Dir offen ist — der Rückweg hebt ihn nicht auf, er erbt ihn.**
2. **Die Fingerabdruck-Historie überlebt, wenn `--state-out` gesetzt ist.** `fingerprint_historie` (`:512`, angelegt `:2134` / `:3004`) wandert mit dem Zustand in die geschriebene Datei (`:2781-2782`). Kein Schaden, aber wieder eine Datei, die vorher nicht entstand — und wieder vom Aufruf-Pfad bestimmt, nicht von dieser Welle.
3. **Der produktive Lauf selbst** — Commits, gebauter Code, Prüfberichte. Das gilt für **jeden** produktiven Lauf und ist keine Folge von W1; hier nur genannt, damit die Liste vollständig ist.

**Kurz gesagt:** der Rückweg im Code ist billig und vollständig; was bleibt, sind **Dateien, kein Verhalten** — und wo sie liegen, entscheidet die Kommandozeile des Laufs, nicht diese Welle.

---

## Prüf-Stand

> **Zwei offene Prüf-Zustände, eine Streichung.** **Frage 2 (W1 + W3, die Messung) ist durch die Prüfung** — Kontra beantwortet, Plan-Gegencheck R1–R3 mit R3-GO (unten). **Frage 3 (der Starter, jetzt W2) ist in der Kontra gehalten und der Plan-Gegencheck auf den zurückgebauten Plan (Fassung 7) ist gelaufen — Runde 1, 2 von 2 GO, kein NO-GO (unten).** **Frage 1 (der Profil-Anschluss) ist auf das belegte Kontra-NO-GO gestrichen und geparkt** (PARK-12, §⚠ SCOPE-ÄNDERUNG) — kein Prüf-Zustand mehr, weil kein Bauteil mehr. **Keine erfundenen Ergebnisse.**

### Audit-Tor (`WFB-AUDIT-02`) — ✅ gelaufen 2026-08-19 nach dem Bau

**Hans-Bau-Go am 2026-08-19.** W1 und W2 delegiert gebaut, je durch das Audit-Tor (`gegencheck.py`, Exit-Vertrag 0=GO/2=NO-GO). Der Plan-Gegencheck/Kontra-Record darunter bleibt als **historischer** Prüf-Stand stehen — er beschreibt die Plan-Phase vor dem Go.

| Welle | Commit | Audit-Tor | Abnahme |
|---|---|---|---|
| **W1** — drei Fähigkeiten → Invarianten (vii)/(viii)/(ix) | `43065e16c` | **Runde 2: 2/2 GO** — Runde 1 hatte 1 NO-GO (Kommentar-Aufzählungen hinkten der Zahl „neun" hinterher), behoben | **119 grün** (die zwei Invarianten-Dateien) + **97 grün** (drei E-Sammlungen) |
| **W2** — der Starter `scripts/graph_starter.py` (prüft statt erzeugt) | `5d61be37d` | **Runde 3: 2/2 GO** — Runde 1 NO-GO (build-cli-Vorabcheck + absolute Pfade fehlten), Runde 2 NO-GO (`--main-root` erreichte die Vorprüfung, nicht das Graph-Kommando — Split-Brain), beide behoben | **9 grün** (`tests/test_graph_starter.py`) |

**W3 (Messung) bleibt offen** — sie misst Frage 2 + Frage 3 im Betrieb (§W3). **Publish folgt** über `reno_abschluss`.

### Kontra-Prüfung (`WFB-KONTRA-01`) — ✅ gelaufen 2026-08-18 auf dem großen Plan

`scripts/kontra.py`, **genau einmal für diesen Plan**, auf dem großen Bauplan (Fassung 6, alle drei Fragen). **2 von 2 auswertbar:** `opencode-go/gpt-5.6-luna` **GO** · `zai-coding-plan/glm-5.2` **NO-GO**. Mitschrift: `plan/temp_reports/SYS-GRAPH-INBETRIEBNAHME-01_kontra_gross_r1.log`. Wortlaut von Angriff und Antwort: §Kontra-Prüfung + Verteidigung.

| Angriffspunkt | Prüfer | Ausgang |
|---|---|---|
| W1 — die drei Fähigkeiten als Invarianten | beide (glm + luna) | **`gehalten`** — beide einig |
| Starter (Frage 3, jetzt W2) | beide (glm + luna) | **`gehalten`** — beide einig; glm nennt die belegte Fehler-Klasse |
| Messung (jetzt W3) | beide (glm + luna) | **`gehalten`** — beide einig |
| Frage 1 / `--konflikt-tor`-Profil-Anschluss | `glm-5.2` (NO-GO) | **`gestrichen`** — belegter Sicherheitsbau, geparkt (PARK-12) |
| Frage 1 / `--uebernahme-tor`-Profil-Anschluss | `glm-5.2` (NO-GO) | **`gestrichen`** — kehrt den eingefrorenen Schalter zur Fehlstart-Quelle um |
| Frage 1 / `--freigabe-quelle`-Profil-Anschluss | `glm-5.2` (NO-GO) | **`gestrichen`** — kein belegter Fall, CLI-Weg unverändert |

**Ein GO, ein NO-GO — der Frage-1-Angriff bindet.** Der GO-Prüfer (`luna`) stützte „behalten" bei Frage 1 allein auf die FVE-Achse (kein Fremdprodukt ersetzt den Anschluss), nicht auf einen belegten Bedarf; der NO-GO-Prüfer (`glm`) belegte, dass der Anschluss gegen einen nie eingetretenen Fall sichert. **Hans hat gestrichen und geparkt** (§⚠ SCOPE-ÄNDERUNG, PARK-12). W1, Starter und Messung sind unbestritten gehalten. **Der Gesamt-Exit (NO-GO) ist an dieser Station kein Urteil** — das Urteil ist die schriftliche Antwort.

### Frage 3 (der Starter, W2) + zurückgebauter Plan — Plan-Gegencheck ✅ gelaufen 2026-08-18, 2 von 2 GO

> **Eigener Plan-Gegencheck auf den zurückgebauten Plan (Fassung 7) — klar getrennt von der F2-Prüfung darunter und von der Kontra-Runde auf dem großen Plan (oben).** Der Starter ist in der Kontra **gehalten**; dieser Plan-Gegencheck auf den **zurückgebauten** Plan (nach dem Frage-1-Streichen) deckt den Starter (W2) und den zurückgebauten Gesamt-Plan. **Runde 1: 2 von 2 GO, kein NO-GO, kein bindender Befund.** Die frühere F2-Prüfung (Runde 1–3, R3 GO für die drei Fähigkeiten) bleibt gültig und wird **nicht** neu gezählt — sie deckt W1 + die Messung (W3).

`scripts/gegencheck.py --native claude --prompt-file <dieses Doc>`, zwei nativ-fremde Prüfer, auf dem zurückgebauten Bauplan (Fassung 7). Mitschrift `plan/temp_reports/SYS-GRAPH-INBETRIEBNAHME-01_bauplan_schlank_r1.log` (`findings[].raw_output`, Gesamt-Exit 0). **Gelesen werden die Einzel-Urteile, nicht der Gesamt-Exit-Code.**

| Prüfer | Urteil | Was der Prüfer nachgemessen / angemerkt hat |
|---|---|---|
| `opencode-go/glm-5.1` | **GO** | Voll-Durchmessung am Code: die Feldnamen-Asymmetrie (`e3_laufzeit_melder` ohne `_scharf`) · `pruefe_invarianten` und `_produktiv_start_vorbereiten` samt der Stellungs-Invarianten `:797-802` · alle drei CLI-Defaults `default="aus"` (`:2921`/`:2930`/`:2943`) und die Belegung (`:3045`/`:3055`/`:3059`), kein Pflicht-Argument (gegen `--uebernahme-tor` `:3067-3071`) · die E2-Datei-Mechanik (`:945-961` · `:964-991` · `O_EXCL` auf der Zwischendatei `:1027`/`:1030` · `os.replace` `:1041`) · die Test-Struktur (`_prod_state` kennt die drei Felder nicht, die argv-Tests bauen aus `argv`). **Kein Einwand** |
| `openai/gpt-5.5` | **GO** | *„Keine bindenden Einwände gefunden."* Eine **nicht-bindende** Beobachtung: `:65` sagte „je drei Zeilen", die Blöcke sind praktisch je zwei Code-Zeilen (`:797-802`), der Rückweg (`:519`) beschreibt es selbst korrekt — **behoben in Fassung 8** (§Warum die drei NICHT auf drei Wellen · §W1-IST). Gegengeprüft: die drei E-Felder sind heute nicht Teil von `pruefe_invarianten`, die zweite Prüfstelle existiert, die Test-Schnittstellen stimmen, `reno_claim`-Freigabe-Verben und PARK-12 sind belegt |

**Der Starter (Frage 3) ist damit plan-geprüft — kein Bau-Go.** Vor dem Bau bleibt: Hans-Bau-Go → Claim (`reno_claim.py`) → Bau (delegiert) → Audit-Tor → Abschluss. **Offen bleibt allein die eine Namens-Wahl** (Starter-Dateiname `scripts/graph_starter.py` oder Alternative, §W2) — das ist Bauphase, kein Plan-Einwand.

### Frage 2 (W1 + W3, die Messung) — Prüfung bestanden

> **Beide Stationen sind gelaufen, der F2-Kern ist durch die Prüfung.** Die Kontra-Prüfung ist erledigt und vollständig beantwortet (oben). Der Plan-Gegencheck stand in **Runde 1** und in **Runde 2** je bei 1 GO / 1 NO-GO; alle sechs bindenden Befunde sind nachgemessen und eingearbeitet, keiner musste als unzutreffend zurückgewiesen werden. **Runde 3 auf Fassung 4 stand bei 2 von 2 GO — kein NO-GO, kein bindender Befund offen.** Die zwei zulässigen Überarbeitungsrunden waren nach Runde 2 verbraucht; Fassung 4 ging als letzte zulässige Überarbeitung in die Prüfung und hat bestanden. **Fassung 5 war die Richtigstellung einer falschen Zahl nach GO** (§Runde 3). Der F2-Kern ist über Fassung 6 und 7 inhaltlich unverändert. **Kein Bau-Go.**

### Plan-Gegencheck (`WFB-PLAN-01`) — drei Runden gelaufen, die dritte bestanden

`scripts/gegencheck.py --native claude --prompt-file <dieses Doc>`, zwei nativ-fremde Prüfer. **Gelesen werden die Einzel-Urteile, nicht der Gesamt-Exit-Code.** Höchstens **zwei** Überarbeitungs-Runden, danach blockierter Entscheidungspunkt an Hans. Werkzeug-Ausfall ist kein Einwand (dann Wiederholung + Zeile in `docs/befunde/MEMO_Pruefer-Ausfaelle.md`). Mitschrift in eine Datei umleiten, nicht durch einen Schwanz-Filter abholen.

| Runde | Prüfer | Urteil | was band |
|---|---|---|---|
| **1** (2026-08-18) | `agy/gemini-3.5-flash-low` | **GO** | nichts — Befund bestätigt IST-Messung, Wellen-Schnitt, Nummerierungs-Entscheid und Rückweg |
| **1** (2026-08-18) | `openai/gpt-5.6-sol` | **NO-GO** | **vier bindende Befunde + ein Zählwiderspruch** — alle benennen konkret eine falsche Aussage, alle binden. Einzeln unten |
| **2** (2026-08-18) | `agy/gemini-3.1-pro-high` | **GO** | nichts — bestätigt ausdrücklich die R1-Korrektur zur Dateianhäufung („pro Auftragstext gedeckelt"), den Rückweg und die Scope-Markierung |
| **2** (2026-08-18) | `openai/gpt-5.6-terra` | **NO-GO** | **zwei bindende Befunde** — Test-Schnitt unvollständig · Rückweg-Doku widersprüchlich. Beide nachgemessen, beide zutreffend, beide eingearbeitet. Einzeln unten |
| **3** (2026-08-18, auf Fassung 4) | `agy/gemini-3.5-flash-medium` | **GO** | nichts — bestätigt Hans-Entscheid-Umsetzung, beide Einbau-Stellen, die Test-Bauarten A/B, die zwei hohl-grünen Fälle, die E2-Deckelung und den Rückweg |
| **3** (2026-08-18, auf Fassung 4) | `opencode-go/glm-5.1` | **GO** | nichts Bindendes — **eine Beobachtung ohne Einwand**: die Feldnamen-Zählung „6 · 6 · 6" ist falsch (7/5/5). Nachgemessen, zutreffend, **richtiggestellt in Fassung 5**. Einzeln unten |

Mitschriften: Runde 1 `plan/temp_reports/SYS-GRAPH-INBETRIEBNAHME-01_bauplan_planpruefung_r1.log` · Runde 2 `…_r2.log` (beide Gesamt-Exit 2) · Runde 3 `…_r3.log` (Gesamt-Exit 0). **Der Exit ist in keiner Runde das Urteil** — gelesen wurden je die zwei Einzel-Verdikte.

#### Runde 1 — die fünf Punkte von `gpt-5.6-sol`

| # | Befund (`gpt-5.6-sol`) | Nachgemessen? | Wie behandelt |
|---|---|---|---|
| **1** | Dateianhäufung falsch verallgemeinert: Zielname hängt nur an Auftrags-Pfad + Rundennummer (`:945-961`), spätere Schreibung ersetzt denselben Namen (`:994-1042`) — kein Wachstum über Läufe beim gleichen Auftrag | **ja, zutreffend** — am geladenen Modul gemessen 2026-08-18: zweite Schreibung auf existierenden Zielnamen liefert `True`, eine Datei im Ordner. Das `O_EXCL` liegt auf der Zwischendatei (`:1027`/`:1030`), **kein** Abbruchfall | **eingearbeitet** an drei Stellen: §Eine Frage liegt bei Dir (Herleitung + Messung), §Kontra-Antwort zur Dateianhäufung (Nachtrag), §Rückweg Punkt 1. Die offene Hans-Entscheidung ist auf der korrigierten Grundlage neu formuliert |
| **2** | Die Mess-Welle (damals W2, jetzt W3) hatte zwei Umfänge: „einen/den nächsten Lauf" gegen „mindestens drei" | **ja, zutreffend** | **vereinheitlicht auf drei Läufe**, ⚠ BAUCH bleibt. Nachgezogen in Hans-Übersicht, Vision-Anker, Wellen-Tabelle, Ebene A und Ebene B |
| **3** | Doku-Fläche unvollständig: das eigene Konzept (`:20-23`, `:94-102`) behauptet weiter das Gegenteil und fehlt in der Dateiliste | **ja, zutreffend** | **Konzept in `reno:dateien` aufgenommen**, eigene Zeile in §Doku + die zwei nachzuziehenden Stellen namentlich. Im Konzept steht seit heute an beiden Stellen ein **Vorbehalt-Hinweis**; der Text selbst bleibt bis zum Bau-Go unverändert (er beschreibt den IST vor W1) |
| **4** | Scope-Ausgrenzung (`:89`) nicht regelkonform markiert; „Park-Marker: keine" (`:14`) genügt nicht | **ja, zutreffend** | **Überschrift ⚠ SCOPE-ÄNDERUNG am Dokument-Ende ergänzt.** Der **Wert** ist dort **nicht gesetzt**, sondern als blockierter Hans-Entscheidungspunkt geführt — Begründung dort |
| **Zusatz** | §Neue Tests zählt zehn (`:237`), §Rückweg elf (`:355`) | **ja** — 6+1+1+1+1 = **zehn** | **auf zehn vereinheitlicht**, Summe an beiden Stellen ausgeschrieben |

**Nichts widerlegt.** Alle fünf Punkte hielten der Nachmessung stand; keiner musste als unzutreffend zurückgewiesen werden.

#### Runde 2 — die zwei Punkte von `gpt-5.6-terra`

| # | Befund (`gpt-5.6-terra`, wörtlich verkürzt) | Nachgemessen? | Wie behandelt |
|---|---|---|---|
| **1** | **Test-Schnitt unvollständig.** Der Plan behauptet, je `_prod_state`-Vorrichtung reiche eine Zeile, danach seien alle Kipp-Tests wieder grün (`:207-214` der Fassung 3). Zwei betroffene Tests bauen ihren produktiven Zustand aber direkt aus CLI-`argv`: `test_echte_kleine_welle_main_exit_0` (`tests/test_graph_stufe1_e4_invarianten.py:675-690`) und `test_obergrenze_abbruch_erzwingt_exit_1` (`:733-748`). Der Plan nennt sie selbst als kippend, führt ihre Anpassung aber nicht im Bauschnitt | **ja, zutreffend — und der Befund reicht weiter, als der Prüfer schreibt.** Eigene Messung 2026-08-18 (W1 zur Laufzeit simuliert, kein Code-Edit): Ausgangsstand **109 grün** → mit den drei Invarianten **8 rot**, darunter der erste der zwei genannten Tests. **Der zweite wird nicht rot, sondern hohl grün:** `test_obergrenze_abbruch_erzwingt_exit_1` liefert weiter Exit 1 — nur wegen des Invarianten-Blocks statt wegen des Obergrenzen-Abbruchs. Denselben stillen Wechsel zeigt ein dritter, vom Prüfer nicht genannter Test: `test_kein_merge_aufruf_im_produktiven_lauf` (`:768`) prüft dann auf einer **leeren** Aufrufliste | **§Berührte Test-Dateien vollständig neu gefasst.** Zwei Bauarten getrennt (A `_prod_state` / B `argv`) mit vollständiger Zuordnung je Test · die zwei argv-Tests namentlich in den Bauschnitt (Punkt 5) und in den Rückweg · eigener Abschnitt §Zwei Tests werden nicht rot · zwei zusätzliche Abnahme-Zeilen. **Fix gegengemessen: mit beiden Teilen wieder 109 grün** |
| **2** | **Rückweg-Doku widersprüchlich.** W1 zählt vier umzudrehende Doku-Stellen inklusive des eigenen Konzepts (`:266-282` der Fassung 3), der Rückweg plant nur „die drei Stellen" zurück (`:371-379`). Damit bliebe das Konzept nach einem Rückweg im falschen Neun-Invarianten-Zustand | **ja, zutreffend** — beide Listen nachgezählt: §Doku führt **vier** Zeilen, der Rückweg sagte **drei** | **Vereinheitlicht auf vier**, das Konzept in der Rückweg-Zeile ausdrücklich benannt. **Zusätzlich nachgetragen, weil dieselbe Lücke:** die **zwei Vorbehalt-Hinweise**, die Runde 1 ins Konzept gesetzt hat (`:25`, `:110`), gehören beim Rückweg ebenfalls heraus — eigene Rückweg-Zeile. Auch die Zähl-Aussage im §Rückweg-Vorspann („zwei Test-Zeilen und drei Doc-Stellen") ist korrigiert |

**Nichts widerlegt — auch in Runde 2 nicht.** Beide Punkte hielten der Nachmessung stand. **Ein Punkt wurde über den Befund hinaus verschärft:** der Prüfer schreibt, beide argv-Tests „blocken vor ihrem bisherigen Prüfpfad" — gemessen ist nur einer davon rot, der andere bleibt grün und wird dadurch **inhaltsleer**. Das ist die gefährlichere Hälfte und steht jetzt als eigener Abschnitt im Plan.

#### Runde 3 — Fassung 4 geprüft und bestanden, 2 von 2 GO

Gelaufen auf **Fassung 4**, Mitschrift `plan/temp_reports/SYS-GRAPH-INBETRIEBNAHME-01_bauplan_planpruefung_r3.log` (Gesamt-Exit 0). **Beide Einzel-Urteile GO, kein NO-GO, kein bindender Befund.**

| Prüfer | Urteil | Was der Prüfer nachgemessen hat |
|---|---|---|
| `agy/gemini-3.5-flash-medium` | **GO** | Umsetzung des Hans-Entscheids („alle drei rein") als Startbedingung · die asymmetrischen Feldnamen · den Einbau in `pruefe_invarianten` (`:791`) **und** in `_produktiv_start_vorbereiten` (`:2628`) vor dem Lease-Erwerb · die Trennung der Test-Bauarten A (`_prod_state`) / B (`argv`) · die zwei hohl-grünen Fälle (`:733`, `:768`) samt der Abnahme-Forderung, ihre Freiheit vom Invarianten-Block zu belegen · die Deckelung der E2-Dateien auf sechs je Auftragstext · den Rückweg samt Doku-Nachpflege inklusive Konzept. Urteil wörtlich: *„technisch ausgereift, in sich konsistent"* |
| `opencode-go/glm-5.1` | **GO** | eine lange Bestätigungsliste, jede Zeile am Code nachgezählt: Lage und Zeilen von `pruefe_invarianten` (`:791-827`, Stellungs-Invarianten `:797-802`) und `_produktiv_start_vorbereiten` (`:2628`, `:2641-2648`) · die Feldnamen-Asymmetrie samt Folge eines falschen Namens · alle drei CLI-Optionen auf `default="aus"` und dass **keine** ein Pflicht-Argument zieht (gegen `--uebernahme-tor` `:3067-3071`) · den Test-Ausgangsstand **selbst gefahren**: 109 grün in den zwei Invarianten-Dateien, 97 grün in den drei E-Sammlungen · dass beide `_prod_state` die drei Felder nicht kennen und die zwei argv-Tests ihren Zustand aus `argv` bauen · **beide hohl-grünen Fälle**, samt der Begründung, dass `test_kein_merge_aufruf_im_produktiven_lauf` auf leerer Aufrufliste inhaltsleer wahr wird · die E2-Datei-Mechanik (`:945-961` · `:964-991` · `O_EXCL` auf der Zwischendatei `:1027`/`:1030` · `os.replace` `:1041`) · die E3-Analyse samt der sechs bleibenden Zähler · die E1-Rest-Risiken · die **vier** Zähl-Aussagen im Code (`:73`, `:614`, `:792`, `:837`) · alle **vier** Doku-Stellen inklusive eigenem Konzept und die zwei Vorbehalt-Hinweise · `.gitignore:97`. Urteil wörtlich: *„Der Plan ist strukturell tragend"* |

**Die eine Beobachtung — nicht bindend, trotzdem korrigiert.** `opencode-go/glm-5.1` führte unter der eigenen Überschrift „Beobachtung (kein bindendes NO-GO)", die Feldnamen-Zählung „6 Stellen · 6 · 6" sei falsch; nachgemessen 7/5/5. Er nennt sie selbst *„ein nicht-tragender Zusammenfassungs-Fehler"* und hält ausdrücklich fest, dass die danebenstehenden Fundstellen alle korrekt sind und die Asymmetrie-Warnung unabhängig davon gilt. **Gebunden hat der Befund damit nicht — eine falsche Zahl bleibt trotzdem falsch.** Eigene Nachmessung bestätigt 7/5/5; richtiggestellt in Fassung 5, **mit ausgeschriebener Zählweise** (§Feldnamen). Genau die fehlende Zählweise war der Grund, warum die Zahl überhaupt strittig werden konnte.

**Wie Fassung 5 einzuordnen ist — ausdrücklich, damit später niemand eine umgangene Regel vermutet.** Die **zwei** von `WFB-PLAN-01` erlaubten Überarbeitungsrunden waren nach Runde 2 verbraucht. Fassung 4 ging als letzte zulässige Überarbeitung in Runde 3 und hat **bestanden** (2 von 2 GO). Fassung 5 entsteht **nicht** aus einem Einwand und **nicht**, um ein NO-GO abzuräumen — es lag keines vor. Sie ist eine **Richtigstellung einer Zahl nach GO** und rührt an keiner Bau-Aussage, keiner Welle, keinem Hans-Entscheid und nicht an der Scope-Markierung. **Das ist keine dritte Überarbeitungsrunde.** Wäre in Runde 3 ein bindendes NO-GO gefallen, wäre der Weg **blockierter Entscheidungspunkt an Hans** gewesen — dieser Fall ist nicht eingetreten.

**Stand: Prüfung bestanden, Überarbeitungs-Kontingent nicht überschritten.** Die zwei zulässigen Runden (`WFB-PLAN-01`: höchstens zwei) sind mit Fassung 3 und Fassung 4 verbraucht; Fassung 5 zählt nicht dagegen, weil kein Einwand sie ausgelöst hat. **Kein Bau-Go** — die Prüfung ist durch, das Go gibt Hans.

### Hinweis für den Prüf-Text (selbsttragend)

Dieser Plan nennt jede Behauptung mit `datei:zeile`. Die Zeilenangaben sind am **2026-08-18** gegen den Arbeitsstand gemessen; `scripts/graph_prototype_w_graph2.py` ist bewegtes Gebiet (Schicht 2), Nachmessen ist dem Prüfer ausdrücklich erlaubt und erwünscht. **Nicht selbst nachgemessen und deshalb hier nicht als Zahl geführt:** die Größe der abgeleiteten E2-Auftragsdateien über mehrere Runden (im Vorbericht mit „~30 kB nach 5 Runden" angegeben) — sie hängt an der Größe des Prüfberichts und wird in W3 (der Messung) gemessen statt geschätzt.

---

## Berührte Dateien

**Frage 2 — W1** ändert eine Code-Datei, zwei Test-Dateien und **vier** Doc-Stellen (die vierte ist das eigene Konzept, §Doku, die sich mit W1 umkehrt); **W3** (die Messung) ändert keinen Code. **Frage 3 — W2 (der Starter)** legt eine **neue** Datei (`scripts/graph_starter.py`, Name-Vorschlag) plus eine neue Test-Datei an und **ändert den Graphen nicht** (er wird nur aufgerufen). **`plan/stations_profil.json` steht nicht mehr in der Liste** — sie gehörte zu Frage 1 (Profil-Anschluss), die geparkt ist. `scripts/eskalation.py` steht **nicht** in der Liste: sie wird gelesen (Feldnamen, Zähler-Grenzen, Melde-Weg), aber nicht angefasst. **Die Zeilenangaben in diesem Plan sind zum Bau-Zeitpunkt je Welle neu zu messen** — `graph_prototype_w_graph2.py` ist bewegtes Gebiet (Schicht 2).

<!-- reno:dateien -->
scripts/graph_prototype_w_graph2.py
scripts/graph_starter.py
tests/test_graph_stufe1_e4_invarianten.py
tests/test_graph_stufe1_e5_freigabe.py
tests/test_graph_starter.py
docs/renovation/bauplaene/BAUPLAN_Bausystem_Zustandsmaschine_LangGraph.md
docs/renovation/bauplaene/BAUPLAN_SYS-GRAPH-STUFE2.md
docs/renovation/memos/MEMO_Graph-Lauf_Aufruf-Vorlage.md
docs/renovation/konzepte/KONZEPT_SYS-GRAPH-INBETRIEBNAHME-01.md
<!-- /reno:dateien -->

---

## ⚠ SCOPE-ÄNDERUNG

> **Neu gefasst in Fassung 7** (Hans-Entscheid 2026-08-18 auf das belegte Kontra-NO-GO). Fassung 6 hatte Frage 1 + Frage 3 als `rein` aufgenommen. Frage 1 ist jetzt **wieder heraus** — geparkt, nicht verworfen; Frage 3 (der Starter) bleibt im Scope. „Bleibt bewusst draußen"/„wird geparkt" ist von der Regel ausdrücklich erfasst (`agents/_kernel.md` P0 · `docs/rules/scope_control.md` §1).

### Geparkt — Frage 1: die vier Graph-Schalter an die Profil-Datei

| Was | Wert |
|---|---|
| **Frage 1** — die vier übrigen Graph-Schalter (`--konflikt-tor`, `--freigabe-quelle`, `--uebernahme-tor` dauerhaft an die Profil-Datei; `--produktiv` gehört nie in eine Datei) einstellbar machen. War in Fassung 6 W2/W3, ist in Fassung 7 aus dem Plan | **`geparkt`** |

- **Wer** macht es weiter: **Hans / set-r-4**.
- **Trigger** (Rückhol-Bedingung): der Graph geht **wieder in reale produktive Nutzung** — dann kann ein vergessener/falsch getippter Schalter erstmals real schaden, und Frage 1 ist neu zu bewerten.
- **Park-Artefakt:** das Beobachtungs-Doc [`REFERENZ_Graph-Betriebsbeobachtung`](../referenz/REFERENZ_Graph-Betriebsbeobachtung.md) **+** Zeile **PARK-12** im [`REFERENZ_Park-Register`](../referenz/REFERENZ_Park-Register.md). Die vier übrigen Park-Felder (Grund · Nutzen · Risiko-wenn-nicht · Review-Datum) trägt das Beobachtungs-Doc.

**Grund der Streichung (belegt in §Kontra):** der Profil-Kanal ist gar nicht in Betrieb (`plan/stations_profil.json:3` `aktiv: false`), `--uebernahme-tor` ist von Hans eingefroren (`MEMO_E4-Uebernahme-Tor_Eingefroren.md:14`), die Startzeile trägt die Stellungen bereits je Lauf (`MEMO_Graph-Lauf_Aufruf-Vorlage.md:66-68`), und kein Protokoll belegt je einen Lauf, der an einem vergessenen Schalter gescheitert wäre. Das ist Sicherheitsbau gegen einen nie eingetretenen Fall — deshalb geparkt, nicht gebaut. **Geparkt ≠ Baupflicht.**

**`--produktiv` bleibt zusätzlich hart draußen** — nicht als eigener Scope-Wert, sondern als Teil desselben geparkten Blocks: die Reißleine (Gruppe C) gehört **nie** in eine Datei, weil dauerhaft in einer Datei der bewusste Akt pro Lauf entfiele. Auch wenn Frage 1 je aufgetaut wird, bleibt `--produktiv` von einem Profil-Anschluss ausgenommen.

### Rein — Frage 3 (der Starter) bleibt im Scope

| Was | Wert | Grund |
|---|---|---|
| **Frage 3** (der Starter — jetzt W2) bleibt in diesem Bauplan | **`rein`** | In der Kontra **gehalten** (beide Prüfer einig, glm nennt die belegte Fehler-Klasse — der Erstlauf scheiterte am Auftragstext, nicht an einem Schalter, `PROT_2026-08-03_set-r-2.md:11`). Plan-Gegencheck durch (Runde 1, 2 von 2 GO, kein NO-GO), **kein Bau-Go** |

### Aufräum-Pfad E2 — `geparkt` (PARK-13, Hans-Entscheid 2026-08-19)

| Was | Wert |
|---|---|
| **Aufräum-Pfad für die abgeleiteten E2-Auftragsdateien** (`*.e2-runde<N>.md` werden nach einem Bau-Lauf nicht weggeräumt) — nicht in W1 enthalten (§Eine Frage liegt bei Dir) | **`geparkt`** |

- **Wer** macht es weiter: **Set-R**.
- **Trigger** (Rückhol-Bedingung): die **W3-Messung** oder eine spätere Beobachtung zeigt ein **reales Anwachsen** der `*.e2-runde<N>.md`-Dateien bzw. deren **Landung in getracktem Gebiet** (nicht `plan/temp_reports/`, `.gitignore:97`) — dann Aufräumer bauen.
- **Park-Artefakt:** Beobachtungspunkt **B6** im [`REFERENZ_Graph-Betriebsbeobachtung`](../referenz/REFERENZ_Graph-Betriebsbeobachtung.md) **+** Zeile **PARK-13** im [`REFERENZ_Park-Register`](../referenz/REFERENZ_Park-Register.md). Die vier übrigen Park-Felder (Grund · Nutzen · Risiko-wenn-nicht · Review-Datum **2026-09-19**) trägt der Beobachtungspunkt.

**Grund (Hans-Entscheid 2026-08-19):** nicht `verworfen`, weil W3 nur endlich misst und die Zettel via `--build-task-file` auch in getracktem Gebiet landen können — ein stehender Wächter soll verhindern, dass sich still Müll sammelt. **Geparkt ≠ Baupflicht.** (Frühere Fassung: offener Hans-Entscheidungspunkt mit drei Wegen `verworfen`/`geparkt`/`rein`; gewählt ist `geparkt` über ein Park-Artefakt.)

### Abgetreten — W3 (die Mess-Welle) an set-r-8 (Hans-Entscheid 2026-08-19)

| Was | Wert |
|---|---|
| **W3 — die Mess-Welle** (drei produktive Läufe unter neun Invarianten, ⚠ BAUCH) fällt aus diesem Bauplan **heraus** und geht als stehendes Befund-Memo an set-r-8 | **`rein`** (bei set-r-8) / **heraus** (bei set-r-4) |

- **Wohin:** set-r-8, Board-Handoff **`W-GRAPH-INVARIANTEN-BEFUNDMEMO`** (geschrieben 2026-08-19).
- **Grund:** statt einer endlichen Mess-Welle (die Drei war ausdrücklich geschätzt, ⚠ BAUCH) trägt ein **stehendes Befund-Memo** für die Graph-Produktiv-Invarianten im Betrieb besser — in der Form von `SYS-BEFUNDAKTEN-01` (R8-Eigentum). Inhalt: die vier Rückweg-Bedingungen R1–R4 (§Rückweg) + die E2-Zettel-Anhäufung (PARK-13).
- **Folge:** W3 ist **kein Set-R4-Bauteil mehr**; W1/W2 bleiben wie verbucht (veröffentlicht `main` `7dc32a93b`). Der geprüfte F2-Text von W3 (Ebene B) bleibt als Vorlage für das R8-Memo stehen.

**Sonst nichts:** außer der **Parkung von Frage 1** (`geparkt` PARK-12, oben), dem Verbleib von Frage 3 (`rein`, oben), der **Parkung des E2-Aufräum-Pfads** (`geparkt` PARK-13, oben) und der **Abtretung von W3 an set-r-8** (oben) kommt kein weiterer Punkt in den Scope hinein oder fällt heraus. Der Hans-Entscheid vom 2026-08-18 zu Frage 2 (**alle drei** Fähigkeiten) ist unverändert; W1 und W2 stehen inhaltlich unverändert.

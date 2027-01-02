---
name: Welle-Bilanz und Stopp-Zusammenfassung — Inhalt und Form
description: "[P1] Welle-Bilanz = Stopp-Zusammenfassung (Gebaut, Warum, Änderung, bei Dir, Modelle je Rolle); Ende Ja/Nein, bei Entscheidung 2-4 Optionen, Platz 1 empfohlen"
metadata:
  type: regel
lagen:
  - Bei Stopp-Zusammenfassung / Welle-Bilanz an Hans
  - Gilt immer
bindung: P1
maschinell geprüft: ""
---

# Welle-Bilanz und Stopp-Zusammenfassung — Inhalt und Form

Die Welle-Bilanz ist die Stopp-Zusammenfassung am Welle-Ende: Pflicht-Template mit Was gebaut, Warum, Was ändert sich für Dich, Was jetzt bei Dir liegt und der Zeile Modelle je Rolle (fünf Rollen); jeder Stopp endet mit einem Ja/Nein-Vorschlag, bei Entscheidung mit 2-4 nummerierten Optionen und der Empfehlung auf Platz 1. Diese Regel trägt den **Inhalt**, den der Kern („Antwort-Disziplin", „Stopp-Zusammenfassung") nur andeutet. Sie gilt werkzeugneutral: jedes CLI schlägt hier die exakte Wortwahl nach, statt sie zu erfinden. Bei Widerspruch zwischen einem Werkzeug-Text und dieser Regel gilt **diese Regel** für den Wortlaut des Formats (Abschnitt „Hans-Welle-Bilanz — Pflicht-Template").

## Form jeder Antwort am Stopp

- **Laien-Sprache zuerst**, Technik als Anhang.
- **Zusammenfassungs-Block nur am Stopp.** Ein Stopp: alles steht, nichts läuft im Hintergrund, der Router wartet. Gebündelt am Ende (Hans liest nur das Ende): was passiert · Entscheidungen mit Wirkung auf Ziel, Umfang oder Ergebnis, zusammenhängende zu einem Eintrag gebündelt, Einzelheiten in PR-Text, Issue-Stand oder ADR (`docs/decisions/`) verlinkt (nichts weggelassen, nur verlinkt; keine Mini-Entscheidungsliste, keine feste Zahlengrenze) · Scope vollständig unter „⚠ SCOPE-ÄNDERUNG" · Probleme mit Auflösung · offene Fragen im Wortlaut mit Empfehlung und „Wenn Du nichts sagst" (bei jedem Halt, jeder Klärungsfrage, jedem Go und jeder Abnahme — dort nur „nichts, das Set wartet"; dort wird nicht geraten) · Links auf die Papiere.
  Dazwischen höchstens eine Zeile je Anstoß, kein Options-Block; „Update" bringt einen kurzen Zwischenstand. **Zwischenstand-Zeile:** Sie kommt nur, wenn sich für Hans etwas ändert (Neues liegt bei ihm, Erwartetes ist fertig), genau eine Zeile `#<nr>: <was bei Dir liegt oder was fertig ist>`; ändert sich nichts, kommt keine Nachricht, der Stand bleibt am Ticket (Grund: Hans: „weniger Zwischenstand, der kommt zu oft“; Ausnahme: ein Stopp der Halte-Liste oder eine Frage, die Hans nur im Chat beantworten kann, bekommt trotzdem ihre Zeile, im Zweifel entscheidet der Schreibende und sagt es in einem Satz).
  Ein Turn-Ende, während noch etwas läuft, ist kein Stopp. Vorausgesetzt wird: Hans hat nichts aus dieser Sitzung gelesen (kein Chat, kein Sub-Bericht, kein Papier außer der Hans-Übersicht eines Bauplans). Zum Inhalt gehören auch revidierte Entscheidungen (was galt, was gilt, warum). Sofort gemeldet wird nur, was selbst ein Stopp-Grund ist.
  **Konkret statt allgemein:** Dateien, Ereignisse und Befehle beim Namen, je mit Halbsatz-Zweck; kurze Absätze, Listen, schmale Tabellen. Erklärt oder verlinkt wird Sitzungs-Spezifisches (neue Kennungen, Sub-Befunde, wie eine Entscheidung zustande kam).
  Die offene Frage wird am Stopp im Wortlaut wiederholt, auch wenn sie schon im Chat stand. Die Form gilt gleich für Stopp, Welle-Bilanz, Orient und Exit.
  Leitprinzip: **Vollständigkeit als Anspruch, bedingt gerendert** — jeder Punkt erscheint nur mit Inhalt; ein leerer Punkt entfällt ganz (kein Leerfeld, kein „—", kein Roh-Dump).
  Merkliste der möglichen Punkte:
  - **Was passiert** (immer) — was bis zu diesem Stopp getan wurde und welche Entscheidungen Ziel, Umfang oder Ergebnis berühren (gebündelt).
  - **Probleme / Lösungen** — nur bei Bau: was brach, wie gefixt.
  - **Unter der Schwelle geblieben** — nur falls Prüfer-Einwände unter der Schwelle der Prüf-Stufe blieben: je Einwand · Klasse · warum darunter (Regel „Prüf-Stufe") (ab W3, siehe `regel_pruef_stufe` „Wirksam ab"); ergänzt die Ausweisung nach Halt (5) (Einwand · Gegenposition · Beleg), ersetzt sie nicht.
  - **Abweichung von einer Regel** — nur falls vorliegend: je Abweichung eine Zeile `Regel · Zweck · Abweichung · Grund` (`regel_hinweis_statt_grenze`); sie ist ein Ausweis, kein Antrag, und nichts hält an.
  - **Scope-Änderung** — nur falls vorliegend, dann mit **⚠** markiert; rechtzeitig (schon in der Start-Meldung) und nie durch einen Relevanzfilter versteckt.
  - **Offen in der Abhak-Ansicht: n** — Zahl der offenen Protokoll- und Handgriff-Zeilen (`python scripts/halte_tafel.py offen`); nur, wenn ein Schalter nicht auf `an` steht.
  - **Links zum aktuellen autoritativen Doc** — nur soweit sie tragen (kein Zurückscrollen).
  - **Wichtigster stehender Kontext** — nur was zum Weiterentscheiden gebraucht wird.
  - **(Sonderfall Kontra+Gegencheck)** Nach Kontra+Gegencheck trägt der Block mehr. Maßstab: Hans ohne Code-Kenntnis versteht danach, was die Prüfrunden ergaben und was jetzt bei ihm liegt. Die Länge folgt dem Umfang der Runden, bleibt aber lesbar (kein Log-Abwurf).
- **Vorschlag und Folge-Optionen:** Jeder Stopp endet mit einem Vorschlag für den nächsten Schritt als Ja/Nein-Frage mit der Empfehlung des Sets, so dass „ja“ genügt; die Bilanz-Zeile „Was jetzt bei Dir liegt“ steht davor. Steht eine Entscheidung an, treten an die Stelle der Ja/Nein-Frage 2-4 nummerierte Folge-Optionen, die Empfehlung markiert und immer auf Platz 1, so dass „1“ genügt. Kein offenes Ende, kein Popup; außerhalb des Stopps kein Options-Block (gilt nur am Stopp, Begriff wie im Kern). Der Vorschlag ist kein eigener Halt: Das Set hält nie nur an, um ihn zu stellen, und legt weder als Frage noch als Option eine Wahl vor, die es nach Regel selbst entscheidet — keine Schein-Optionen. Eine Frage-Box des Werkzeugs (z. B. Claude Codes Next-Step-Box) ist Zusatz: Frage und Optionen stehen trotzdem vollständig und nummeriert im Text.
- **Block „Bei Dir:“ (Ende jeder Nachricht, die Hans etwas zur Entscheidung vorlegt; Manager, Planer, Chef-Bot und Stopp-Zusammenfassung):** Offene Entscheidungen stehen gebündelt am Ende, unter der Zeile `Bei Dir:`, nummeriert, je eine kurze Zeile mit Ja/Nein-Vorschlag und dem Bauplan-Link; hat eine Entscheidung mehrere Wege, stehen unter ihrer Zeile die 2-4 nummerierten Optionen mit der Empfehlung auf Platz 1 (im Stopp-Ende genau die Form aus „Vorschlag und Folge-Optionen“, keine zweite Form daneben) des Tickets, anklickbar, oder dem Wort „kein Bauplan“ statt eines erfundenen Links. Beispiel (erfunden): `Bei Dir:` · `1. #4703 starten? Ja/Nein — Plan: <Link zum Bauplan>` · `2. #4710 schließen? Ja/Nein — kein Bauplan`. Grund: Hans soll offene Entscheidungen nicht im Text suchen und nicht nach dem Plan fragen müssen. Ausnahme-Urteil: Ist nur eine Entscheidung offen, genügt die eine Zeile ohne Nummer. Bei einem Stopp mit Halt oder Entscheidung bleibt „Wenn Du nichts sagst: …“ und die Empfehlung auf Platz 1 wie unter „Vorschlag und Folge-Optionen“; der Block ersetzt sie nicht, sondern ist ihre Form, wenn mehrere Entscheidungen offen sind; maßgeblich bleibt die Stopp-Form dort. Die Vorlage nennt den Zeitpunkt, an dem der Stand geprüft wurde (Delegator-Regel `regel_ticket_start_auftrag_mini`, „Frischer Stand“). Den Link nennt, wer den Bauplan kennt: Zeile `Zustand: BAUPLAN_<name>.md` in den Ticket-Kommentaren oder die Nennung im Ticket-Text, jeweils als Link auf die Datei in GitHub; „kein Bauplan“ steht nur, wenn das Ticket sicher keinen hat (etwa eine Reparatur ohne Plan); hat es einen und der Link fehlt, sucht der Schreibende ihn vor der Vorlage (Bauplan-Ordner der Initiative unter `docs/vorhaben/`, Ticket-Text, Kommentare), und nur wenn er ihn nicht findet, steht „Bauplan-Link nicht gefunden“.
- **Welle-Bilanz am Welle-Ende = die Stopp-Zusammenfassung, kein zusätzlicher Block** (Was / Warum / Was-ändert-sich / Was-jetzt-bei-Dir-liegt, ohne Code-Pfade); sie nennt weiter „Modelle je Rolle". **Umfang bei FERTIG:** Die FERTIG-Meldung trägt die übliche Bilanz über die gesamte Arbeit am Ticket, nicht nur über den letzten Bauabschnitt, auch wenn eine frühere Nachricht sie schon enthielt.
  - **Modelle je Rolle — Pflicht-Zeile jeder Welle-Bilanz (der Router schreibt sie).** Die Bilanz nennt fest, welches Modell jede der **fünf** Rollen gefahren hat: **Bau · Kontra · Treue · Plan-Gegencheck · Audit**, je mit Urteil **GO / NO-GO / Ausfall**; bei der Treue steht kein GO/NO-GO, sondern „geprüft von N von 2". **Quelle des Urteils sind die Tor-Ausgaben** (Kontra, Treue, Plan-Gegencheck, Audit), die dem Router ohnehin vorliegen — **nicht das Abschluss-Werkzeug**. Kein Freitext-Ersatz, keine Auslassung: ist eine Rolle nicht gelaufen oder nicht bestimmbar, steht das ausdrücklich hin (`nicht bestimmbar`).
  - **Ergänzend, nicht ersetzend — die Tool-Fuß-Zählung.** Das Abschluss-Werkzeug druckt einen eigenen Block (Kopfzeile `Modelle je Rolle (geplant, geprueft, gebaut):`, aus der Prüfvorgang-Zählung, `scripts/pruefvorgang_zaehler.py`) mit einer **Mengen-Zählung** je Modell (`geplant / geprüft / gebaut`, inkl. nativem Claude-Bau) — **keine Urteile**. Die Zählung ist Beleg, kein Urteil: der Router zieht sie heran, **ersetzt** damit aber nicht die Urteils-Zeile darüber.
- **Nie Sessions zusammenfassen.** Kontext-Füllstand: Kern-Block „Kontext-Füllstand".

## Hans-Welle-Bilanz — Pflicht-Template

Das **Chat-Template** unten gilt für den Status-an-Hans-Output am Welle-Ende (unmittelbar vor der knappen technischen Buchhaltung). In der Übergabe (`Uebergabe.md` → PR-Beschreibung) steht dieselbe Bilanz in Kurzform in deren Pflicht-Abschnitten (u. a. „Was und warum", „Offen bei Hans + nächste Schritte", „Modelle je Rolle"), keine Bilanz-Vollkopie. Der Blockkopf und die vier Feldnamen sind unverändert (`scripts/welle_bilanz.py:59-66` liest sie):

```markdown
**Hans-Welle-Bilanz:**

- **Was wurde gebaut:** 3-5 Sätze Laien-Sprache. Welche Mechanik/Datei/Verhalten ist jetzt anders. KEINE Variablennamen, KEINE Code-Pfade, KEINE Funktionsnamen,
  KEINE Zeilennummern. KEIN Tech-Vokabular ohne sofortige 1-Satz-Übersetzung.
- **Warum:** 1-2 Sätze. Welcher Schmerz wurde geheilt, welche Hans-Direktive umgesetzt, welche Lücke geschlossen. Konkrete Wurzel statt generisches „Verbesserung".
- **Was ändert sich für Dich:** 1-2 Sätze. Nächstes Mal wenn Hans XYZ tut, läuft es so statt so. Bei Klasse-0-Welle erlaubt: „nichts wesentliches für Hans-Workflow —
  Mini-Heilung an interner Mechanik" + 1 Satz was die Heilung tat.
- **Was jetzt bei Dir liegt:** 1-2 Sätze. Welche Entscheidung/Aktion jetzt bei Hans liegt (Router allein, Absichts-Satz — die Maschine lässt das Feld leer).
- **Modelle je Rolle:** feste Zeile — Bau · Kontra · Treue (kein GO/NO-GO, sondern „geprüft von N von 2") · Plan-Gegencheck · Audit, je mit Modell + Urteil
  (GO / NO-GO / Ausfall). Nicht gelaufene/unbestimmbare Rolle: `nicht bestimmbar` statt weglassen.
  Hat wegen `familien=aus` dieselbe Familie geprüft, steht bei der Rolle „gleiche Familie (familien=aus)“.
```

**Reihenfolge-Regel:** Die Bilanz ist die **Stopp-Zusammenfassung am Welle-Ende** und steht VOR der knappen Buchhaltung (Landungs-Status, PR, Ticket-Stand usw.) — nicht umkehrbar, Hans liest die Bilanz zuerst.

**Mess-Stab vor dem Senden:** Würde Hans ohne Code-Kenntnis nach den vier Feldern verstehen, was passiert ist? Wenn nein: neu formulieren.

**Herkunft (Entscheidung mit Begründung, 2026-11-26):** Der Abschnitt „Vorschlag und Folge-Optionen“ beruht auf Hans' Wort im Chef-Chat #867, 2026-11-26. Vorher-Wortlaut der Tool-Fuß-Zeile (W6-E3b 2026-11-30; die Kopfzeile des Werkzeugs lautet laut `scripts/pruefvorgang_zaehler.py:412` anders): „(`Buchhaltung: Modelle je Rolle`, aus der Prüfvorgang-Zählung)“.
Aus dem Regelteil hierher verschoben (W7-E2 2026-12-01): Rollenwort „Drehbuchautor“ (zweimal; der Kern kennt Hans als Bauherrn, `AGENTS.md` §„Projekt“, Ausnahme (a)) · Fallverweis „(Schein-Halte, #1981 Memo K1)“ (Ausnahme (b)).
Abgelöst am 2026-12-02 (W8), Grund: „Akte“ und „Protokoll“ sind kein Ablageweg für Stopp-Einzelheiten mehr (F2): den Verlauf tragen Git und PR-Text, den Status das Issue (`regeln/bei-plan-doc-pflege-bauplan-konzept-memo/regel_plan_doc_ablage_namen_schichten_2026-11-15_ticket-1978.md:73`: „in einem ADR oder PR-Text“; `AGENTS.md:105 @ 3aaa0ead50`); `docs/decisions/` besteht (`ls`); gleiche Variante wie Stapel 5 („in die Akte“); alter Wortlaut: „Gebündelt am Ende (Hans liest nur das Ende): was passiert · Entscheidungen mit Wirkung auf Ziel, Umfang oder Ergebnis, zusammenhängende zu einem Eintrag gebündelt, Einzelheiten in Akte oder Protokoll verlinkt (nichts weggelassen, nur verlinkt; keine Mini-Entscheidungsliste, keine feste Zahlengrenze) · Scope vollständig unter „⚠ SCOPE-ÄNDERUNG" · Probleme mit Auflösung · offene Fragen im Wortlaut mit Empfehlung und „Wenn Du nichts sagst" (bei jedem Halt, jeder Klärungsfrage, jedem Go und jeder Abnahme — dort nur „nichts, das Set wartet"; dort wird nicht geraten) · Links auf die Papiere.“
Zusatz am 2026-12-17 (#4744, E2 von #4669), Grund: Hans (Chat #1839, 2026-12-17) will die offenen Entscheidungen gebündelt am Ende („damit ich nicht suchen muss im Text“) und den Link zum Bauplan („dass ich nicht immer fragen muss“), und weniger Zwischenstand; Sätze 2 und 3 des Bauplans `BAUPLAN_SYS-WORKER-01_LEITUNG-NEU.md`, E2 (E3 geht darin auf).
Zusatz am 2027-01-01 (#6418, AB-4), Grund: Hans (https://github.com/Hans-Henschel/kalter-stern/issues/5136#issuecomment-8282606611): „Wenn ein Ticket Fertig ist und geschlossen werden kann, dann muss es die Bilanz über das gesamte Ticket, die gesamte Arbeit liefern.“

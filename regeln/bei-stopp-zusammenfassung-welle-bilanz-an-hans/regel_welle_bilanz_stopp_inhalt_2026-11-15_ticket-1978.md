---
name: Welle-Bilanz und Stopp-Zusammenfassung — Inhalt und Form
description: "[P1] Die Welle-Bilanz ist die Stopp-Zusammenfassung am Welle-Ende: Pflicht-Template mit Was gebaut, Warum, Was ändert sich für Dich, Was jetzt bei Dir liegt und der Zeile Modelle je Rolle (fünf Rollen); jeder Stopp endet mit einem Ja/Nein-Vorschlag für den nächsten Schritt, bei Entscheidung 2-4 nummerierte Optionen mit der Empfehlung auf Platz 1."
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
  Dazwischen höchstens eine Zeile je Anstoß, kein Options-Block; „Update" bringt einen kurzen Zwischenstand.
  Ein Turn-Ende, während noch etwas läuft, ist kein Stopp. Vorausgesetzt wird: Hans hat nichts aus dieser Sitzung gelesen (kein Chat, kein Sub-Bericht, kein Papier außer der Hans-Übersicht eines Bauplans). Zum Inhalt gehören auch revidierte Entscheidungen (was galt, was gilt, warum). Sofort gemeldet wird nur, was selbst ein Stopp-Grund ist.
  **Konkret statt allgemein:** Dateien, Ereignisse und Befehle beim Namen, je mit Halbsatz-Zweck; kurze Absätze, Listen, schmale Tabellen. Erklärt oder verlinkt wird Sitzungs-Spezifisches (neue Kennungen, Sub-Befunde, wie eine Entscheidung zustande kam).
  Die offene Frage wird am Stopp im Wortlaut wiederholt, auch wenn sie schon im Chat stand. Die Form gilt gleich für Stopp, Welle-Bilanz, Orient und Exit.
  Leitprinzip: **Vollständigkeit als Anspruch, bedingt gerendert** — jeder Punkt erscheint nur mit Inhalt; ein leerer Punkt entfällt ganz (kein Leerfeld, kein „—", kein Roh-Dump).
  Merkliste der möglichen Punkte:
  - **Was passiert** (immer) — was bis zu diesem Stopp getan wurde und welche Entscheidungen Ziel, Umfang oder Ergebnis berühren (gebündelt).
  - **Probleme / Lösungen** — nur bei Bau: was brach, wie gefixt.
  - **Unter der Schwelle geblieben** — nur falls Prüfer-Einwände unter der Schwelle der Prüf-Stufe blieben: je Einwand · Klasse · warum darunter (Regel „Prüf-Stufe") (ab W3, siehe `regel_pruef_stufe` „Wirksam ab"); ergänzt die Ausweisung nach Halt (5) (Einwand · Gegenposition · Beleg), ersetzt sie nicht.
  - **Scope-Änderung** — nur falls vorliegend, dann mit **⚠** markiert; rechtzeitig (schon in der Start-Meldung) und nie durch einen Relevanzfilter versteckt.
  - **Offen in der Abhak-Ansicht: n** — Zahl der offenen Protokoll- und Handgriff-Zeilen (`python scripts/halte_tafel.py offen`); nur, wenn ein Schalter nicht auf `an` steht.
  - **Links zum aktuellen autoritativen Doc** — nur soweit sie tragen (kein Zurückscrollen).
  - **Wichtigster stehender Kontext** — nur was zum Weiterentscheiden gebraucht wird.
  - **(Sonderfall Kontra+Gegencheck)** Nach Kontra+Gegencheck trägt der Block mehr. Maßstab: Hans ohne Code-Kenntnis versteht danach, was die Prüfrunden ergaben und was jetzt bei ihm liegt. Die Länge folgt dem Umfang der Runden, bleibt aber lesbar (kein Log-Abwurf).
- **Vorschlag und Folge-Optionen:** Jeder Stopp endet mit einem Vorschlag für den nächsten Schritt als Ja/Nein-Frage mit der Empfehlung des Sets, so dass „ja“ genügt; die Bilanz-Zeile „Was jetzt bei Dir liegt“ steht davor. Steht eine Entscheidung an, treten an die Stelle der Ja/Nein-Frage 2-4 nummerierte Folge-Optionen, die Empfehlung markiert und immer auf Platz 1, so dass „1“ genügt. Kein offenes Ende, kein Popup; außerhalb des Stopps kein Options-Block (gilt nur am Stopp, Begriff wie im Kern). Der Vorschlag ist kein eigener Halt: Das Set hält nie nur an, um ihn zu stellen, und legt weder als Frage noch als Option eine Wahl vor, die es nach Regel selbst entscheidet — keine Schein-Optionen. Eine Frage-Box des Werkzeugs (z. B. Claude Codes Next-Step-Box) ist Zusatz: Frage und Optionen stehen trotzdem vollständig und nummeriert im Text.
- **Welle-Bilanz am Welle-Ende = die Stopp-Zusammenfassung, kein zusätzlicher Block** (Was / Warum / Was-ändert-sich / Was-jetzt-bei-Dir-liegt, ohne Code-Pfade); sie nennt weiter „Modelle je Rolle".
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
```

**Reihenfolge-Regel:** Die Bilanz ist die **Stopp-Zusammenfassung am Welle-Ende** und steht VOR der knappen Buchhaltung (Landungs-Status, PR, Ticket-Stand usw.) — nicht umkehrbar, Hans liest die Bilanz zuerst.

**Mess-Stab vor dem Senden:** Würde Hans ohne Code-Kenntnis nach den vier Feldern verstehen, was passiert ist? Wenn nein: neu formulieren.

**Herkunft (Entscheidung mit Begründung, 2026-11-26):** Der Abschnitt „Vorschlag und Folge-Optionen“ beruht auf Hans' Wort im Chef-Chat #867, 2026-11-26. Vorher-Wortlaut der Tool-Fuß-Zeile (W6-E3b 2026-11-30; die Kopfzeile des Werkzeugs lautet laut `scripts/pruefvorgang_zaehler.py:412` anders): „(`Buchhaltung: Modelle je Rolle`, aus der Prüfvorgang-Zählung)“.
Aus dem Regelteil hierher verschoben (W7-E2 2026-12-01): Rollenwort „Drehbuchautor“ (zweimal; der Kern kennt Hans als Bauherrn, `AGENTS.md:8`, Ausnahme (a)) · Fallverweis „(Schein-Halte, #1981 Memo K1)“ (Ausnahme (b)).
Abgelöst am 2026-12-02 (W8), Grund: „Akte“ und „Protokoll“ sind kein Ablageweg für Stopp-Einzelheiten mehr (F2): den Verlauf tragen Git und PR-Text, den Status das Issue (`regeln/bei-plan-doc-pflege-bauplan-konzept-memo/regel_plan_doc_ablage_namen_schichten_2026-11-15_ticket-1978.md:73`: „in einem ADR oder PR-Text“; `AGENTS.md:105`); `docs/decisions/` besteht (`ls`); gleiche Variante wie Stapel 5 („in die Akte“); alter Wortlaut: „Gebündelt am Ende (Hans liest nur das Ende): was passiert · Entscheidungen mit Wirkung auf Ziel, Umfang oder Ergebnis, zusammenhängende zu einem Eintrag gebündelt, Einzelheiten in Akte oder Protokoll verlinkt (nichts weggelassen, nur verlinkt; keine Mini-Entscheidungsliste, keine feste Zahlengrenze) · Scope vollständig unter „⚠ SCOPE-ÄNDERUNG" · Probleme mit Auflösung · offene Fragen im Wortlaut mit Empfehlung und „Wenn Du nichts sagst" (bei jedem Halt, jeder Klärungsfrage, jedem Go und jeder Abnahme — dort nur „nichts, das Set wartet"; dort wird nicht geraten) · Links auf die Papiere.“

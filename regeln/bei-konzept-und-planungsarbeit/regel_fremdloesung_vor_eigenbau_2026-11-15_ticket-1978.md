---
name: Fremdlösung vor Eigenbau — Nachweis in vier Angaben
description: "[P0] Neue Fähigkeit: je Fähigkeit ein nachprüfbarer Fremdlösungs-Nachweis (vier Angaben) im Plan; ohne ihn kein Bau, das Eigenbau-Urteil ist Router-Sache."
metadata:
  type: regel
lagen:
  - Bei Konzept- und Planungsarbeit
  - Bevor ein Bau-Plan an Hans geht
bindung: P0
maschinell geprüft: ""
---

# Fremdlösung vor Eigenbau — `WFB-FVE-01`

**Übernehmen ist der Normalfall, Eigenbau die begründungspflichtige Ausnahme.**

**Auslöser.** Die Regel greift, sobald eine Welle eine **Fähigkeit** neu baut — etwas, das ein Produkt am Markt als Merkmal führen könnte: aufzeichnen, bewerten, versionieren, vergleichen, planen, suchen, speichern, Rechte verwalten, ausführen. Sie greift **nicht** bei:

* Anbindungs- und Klebecode **an** ein Fremdprodukt
* Fehlerbehebung an Vorhandenem
* Doku, Protokolle, Pläne
* Änderungen unter etwa fünfzig Zeilen (⚠ BAUCH, Faustwert ohne Messweg), die keine neue Fähigkeit einführen

Für aktive Wege-Suche und Praxisbelege gilt zusätzlich `WFB-PLAN-01` Regel 1; der vollständige Fremdlösungs-Nachweis bleibt bei seinem Auslöser erforderlich.

**Prüfmoment Beschaffung/Angriff: an der Kontra-Station** — vor `WFB-PLAN-01` und weit vor dem Bau · **Vollständigkeits-Pflichtfrage: im Plan-Gegencheck** (`WFB-PLAN-01`); fehlt dort eine Angabe, ist das ein bindendes NO-GO.

**Der Nachweis — vier Angaben. Fehlt eine, gilt er als nicht erbracht:**

1. **Die Fähigkeit in einem Satz** — was soll das Ding können, ohne Bezug auf unsere Architektur.
2. **Die Suchbegriffe, mit denen gesucht wurde — wörtlich**, damit nachvollziehbar ist, ob am Thema vorbei gesucht wurde.
3. **Die geprüften Kandidaten mit Quelle** — Doku-URL, Paketname mit Version, oder `<symbol>() in <datei> @ <Paketversion>` im installierten Paket. Zuerst der **eigene Bestand**: was wir schon einsetzen, **gemessen** an den installierten Paketen und den angebundenen Diensten (Messweg und Fundstelle nennen; ein nur erinnerter Bestand zählt nicht). **Danach** eine Netzsuche.
4. **Je Kandidat: warum er nicht reicht — mit Beleg, und der Beleg ist ein Vergleichslauf** (Abschnitt „Vergleichslauf“ unten). Ein Doku-Zitat oder eine fehlende Funktion allein trägt **keinen Ausschluss**, außer als Beleg eines harten Fakts nach dem vierten Ausschlussweg; sonst dürfen sie den Lauf erklären, nicht ersetzen. **Dazu die Herkunft des Belegs — mit Fundstelle.** Die Herkunft **des Vergleichslaufs** ist immer der **Fundort der Rohausgabe** (siehe unten); die folgenden Quellen — Doku-URL, Verweisform — sind nur die Herkunft **erklärender** Angaben zum Lauf: abgerufene Doku (**URL** — oder, wenn keine URL vorliegt, **Dokument-/Seitentitel plus Abschnitt** —, jeweils mit dem **Stand des Abrufs**; Werkzeugname oder Abschnittsname allein sind **keine** Fundstelle), `<symbol>() in <datei> @ <Paketversion>` im installierten Paket, oder eine eigene Messung **mit Fundort** — **Dateipfad plus Abschnitt** (bzw. Protokoll-Datei plus Zeile), wo Aufbau und Ergebnis stehen; ein bloßer Abschnittsname ohne Datei ist auch hier keine Fundstelle. *Ohne Fundstelle ist der Beleg nicht nachprüfbar — auch dann nicht, wenn er stimmt. „Eigene Messung" ohne Fundort ist keine Herkunft, sondern eine zweite Behauptung.*

**Vergleichslauf — Pflicht für jeden Werkzeug-Ausschluss.** Gilt für jede Stelle im Plan, die ein Werkzeug ausschließt: Fremdlösungs-Tabelle, Ausschluss-Tabelle, Kandidaten-Zeile. Ein Werkzeug ist erst ausgeschlossen, wenn es **praktisch gegen das gewählte Werkzeug gelaufen ist:**

* **Derselbe Eingabesatz** für den Kandidaten und das gewählte Werkzeug — echter Lauf, kein Gedankenspiel.
* **Vergleichsbasis im Eigenbau-Fall:** Gibt es kein gewähltes Fremdwerkzeug, läuft der Kandidat gegen den Eigenbau-Prototyp oder, wenn es noch keinen gibt, gegen die Anforderung (Fähigkeit aus Angabe 1) mit einer festen Probe-Eingabe, die im Plan-Doc steht.
* **Zahlen nebeneinander** im Plan-Doc (Treffer, Fehler, Dauer oder was die Fähigkeit misst), nicht nur ein Urteilswort.
* **Fundort der Rohausgabe:** Dateipfad plus Abschnitt (bzw. Protokoll-Datei plus Zeile); ohne Fundort zählt der Lauf nicht.
* **Wann der Lauf ausschließt:** nur, wenn die Messung zählt und „durchgefallen“ lautet; „nicht entschieden“ lässt den Kandidaten offen (`feedback_n1_fehlschlag_kein_faehigkeitsurteil`, „Wann eine Messung zählt“).
* **Ausnahme — der Lauf geht (noch) nicht** (Konto, Zugangsdaten, Download, Arbeit für Hans): **kein Grund, auf den Lauf zu verzichten oder ihn zu empfehlen.** Was das Set rückholbar selbst erledigen kann (Download und Installation eines Werkzeugs in eine eigene, löschbare Umgebung), erledigt es selbst und fährt den Lauf; das ist weder Verzicht noch Handgriff. Geht es technisch nicht ohne Hans oder berührt es Halt (2) (Konto anlegen, Zugangsdaten), führt der Plan die Zeile als **offen**: Das Set legt den Handgriff vorbereitet ab (`halte_tafel.py handgriff` — Felder *Handgriff*, *Vorbereitet*, *Warum nur Hans* und der Nachweis, bei Konto oder Zugangsdaten `--fester-halt zugang`), Hans erledigt ihn, danach läuft der Vergleich. Bis dahin bleibt der Kandidat im Rennen, die Fähigkeits-Welle geht nicht in den Bau, und das Set arbeitet an allem weiter, was nicht am Lauf hängt. Die Handgriff-Zeile ist nie ein Ausschlussgrund. Konto und Zugangsdaten fasst nur Hans an. Ausschluss oder Verzicht gibt es nur auf einem der **vier Ausschlusswege**: (1) Vergleichslauf mit Zahlen nebeneinander und Fundort der Rohausgabe; (2) Hans' eigener ausdrücklicher Verzicht, von ihm aus gesagt, sein Wort mit Fundort (die Zeile vermerkt dann einen fehlenden Schadensbeleg); (3) eine **Empfehlung** zu verzichten, durch Set oder Prüfer, mit **belegtem Schaden** (Ausgaben mit Wert und Quelle, oder ein benanntes Risiko mit Quelle), **benanntem Messweg** und **Hans' Wort mit Fundort**; (4) ein **harter Fakt mit Quelle** (Fakt-Art und nachschlagbare Quelle, ohne Hans' Wort; Einzelheiten im nächsten Absatz). „Zu aufwendig“ ist nie ein Schaden, und ein bloßes „ja“ auf eine solche Empfehlung heilt sie nicht.
* **Vierter Ausschlussweg — harter Fakt mit Quelle.** Eine Zeile schließt einen Kandidaten ohne Lauf aus, wenn sie eine **Fakt-Art** nennt und eine **Quelle, die ein Dritter nachschlagen kann** (Pfad:Zeile, Commit, URL mit Abrufstand, Paketversion). Der Plan-Gegencheck liest die Quelle (Repo-Pfad oder abrufbare URL); ist sie nicht abrufbar oder trägt sie den Fakt nicht, ist das ein bindendes NO-GO und der Kandidat bleibt offen. Die Erleichterung „eine konkrete URL genügt“ gilt nicht für Fakt-Quellen. Zulässig sind genau diese Fakt-Arten: (a) **Anforderung verfehlt:** Der Kandidat verfehlt nach Doku oder Code eine harte Anforderung des Plans (Ziel-Karten-Feld oder eine als `muss` geführte, benannte Anforderung, die schon vor dem Vergleich im Plan stand); Quellen sind die Fundstelle der Anforderung und die Fundstelle beim Kandidaten. (b) **Plattform:** Der Kandidat läuft nach Doku oder Code nicht auf der Plattform, die der Plan festlegt; eine Zusatz-Umgebung, die das Set rückholbar selbst anlegen kann, zählt nicht. (c) **Lizenz:** Der Lizenztext verbietet die Nutzung im geplanten Einsatz (Fundstelle des Satzes). (d) **Funktion fehlt:** Die gesuchte Funktion fehlt nachweislich, durch eine ausdrückliche Doku-Aussage oder einen Fund im Code oder Schema des installierten Pakets mit Suchbegriff und Fundort; Schweigen der Doku trägt nicht. (e) **Lauf kostet Geld:** Der Probe-Lauf ist nur gegen Bezahlung möglich; die Zeile nennt Betrag und Preisquelle mit Abrufstand, und die Preisquelle zeigt keinen Zugang ohne Bezahlung; wiederkehrende Ausgaben im Betrieb gehören zum dritten Ausschlussweg. Kein harter Fakt ist eine Schätzung („zu aufwendig“, „lohnt nicht“, Ausgaben größer als Nutzen ohne Betrag und Quelle), „nur ein kleiner Teil“, „zusätzliche Abhängigkeit“, Konto oder Zugang. **Vorrang:** Aufwand rechtfertigt keinen Ausschluss, auch nicht über die Anti-Ritual-Reissleine („Kein Prozess zum Selbstzweck“, Kern); harte Fakten tun es.
* **Kein gültiger Ausschluss:** „nur nach Doku“, „nach Beschreibung“, „nicht gemessen“, „nicht getestet“, auch mit benanntem Messweg, solange keiner der vier Ausschlusswege im Absatz „Ausnahme — der Lauf geht (noch) nicht“ greift. Doku trägt einen Ausschluss nur als Beleg eines harten Fakts (vierter Ausschlussweg: eine Doku-Aussage, die das Fehlen eines harten Kriteriums nennt, mit Fundstelle); als Schätzung von Leistung oder Qualität trägt sie nie. Eine solche Zeile ist **offen**, nicht ausgeschlossen: Das Werkzeug bleibt Kandidat, bis es gelaufen ist oder einer der vier Ausschlusswege greift.

Findet die Suche **nichts**, steht das genauso im Plan-Doc: *„gesucht mit ⟨Begriffen⟩, nichts gefunden"* — und ist damit prüfbar.

**Was ausdrücklich NICHT als Begründung zählt.** Diese Sätze sind die üblichen Selbstbau-Begründungen; ohne Messung sind sie wertlos und werden **nicht** akzeptiert:

* *„Passt nicht zu unserer Architektur."*
* *„Wir brauchen nur einen kleinen Teil davon."*
* *„Unser Fall ist speziell."*
* *„Das wäre eine zusätzliche Abhängigkeit."*
* *„Laut Doku kann es das nicht"* oder *„nicht gemessen"* — solange keiner der vier Ausschlusswege im Absatz „Ausnahme — der Lauf geht (noch) nicht“ greift; als Beleg eines harten Fakts zählt eine Doku-Aussage, als Schätzung von Leistung oder Qualität nie.

**Und ausdrücklich auch nicht:** *„Es geht auf fremde Server."* — Hans nimmt dieses Risiko in Kauf; es spricht nicht gegen eine Fremdlösung.

**Wer urteilt: der Router — sichtbar und nur auf Nachweis.** Der Router darf „wir bauen selbst" **nicht ohne vollständigen Nachweis** und nicht vor der Kontra-Prüfung entscheiden. Ist der Nachweis dünn oder fehlt er, geht die Welle **nicht in den Bau**; der Router bessert den Nachweis nach. Der Entscheid (Eigenbau ja oder nein, mit Begründung) steht sichtbar im Plan-Doc und in der Start-Meldung; stellt sich Hans dagegen, gilt sein Wort sofort. „Unseres ist besser" ist kein Nachweis — nur belegte Gründe zählen.

**Folge bei Verstoß:**

1. **Die Welle gilt als nicht geplant.**
2. **Der Stopp bleibt; gebauter Code wird nicht nachträglich legitimiert und nicht automatisch zurückgedreht.** Kein „ist ja schon da" — und auch kein Reflex-`git checkout`/`restore`: erst den Stand sichern, dann den Fund triagieren (A/B/C/D). Eine Rückdreh-Entscheidung ist bewusst getroffen, keine Pauschale (`regeln/bei-werkzeug-shell-und-git-nutzung/feedback_kein_git_restore_bei_fehler.md`).
3. **Eintrag ins Fehlerbild-Memo erst beim Wiederholungsfall** (`docs/befunde/MEMO_Bau-Fehlerbilder.md`, Konstruktionsfehler beim zweiten Mal gebaut; Eintrag nur über `scripts/befunde.py`, nie von Hand, Kern `AGENTS.md` §„Prozess-Gates (P1 — zwingend am Trigger; Skript-Moment siehe Skript-Kette unten)“): Datum, Set, Fähigkeit und das Fremdprodukt, das es gegeben hätte.

**Keine Sicherheitsbauorgien:** Im Regelfall läuft **zuerst das System und danach kommen die Schranken**, damit der Betrieb nicht an Absicherungen scheitert, die noch keinen Schaden belegen:

* Ein Prüf-Fund zur Sicherheit ist im Regelfall **kein automatischer Blocker**: Er wird als Befund notiert und **später** entschieden.
* **Als Blocker gilt im Regelfall, was den Betrieb trifft:** es läuft nicht, es hängt, es misst falsch. Davon unberührt bleiben die harten Regeln des Kerns (Halte-Liste, Secret- und Hauptordner-Regeln, Löschungs-Tor, Draft-first; `AGENTS.md` §„Weitere P0-Regeln“): sie binden auch ohne Betriebsfolge.
* **Ausnahme, die kein Bau ist:** Gibt es den Riegel als Schalter oder Einzeiler im Fremdprodukt, wird er im Regelfall gesetzt, weil das Konfiguration ist und keine Bauorgie.
* **In den Audit-Auftrag gehören keine Angreifer-Prüffragen**, solange kein Angreifer im Anwendungsfall vorkommt (gilt für `WFB-AUDIT-02`).

Abweichung vom Regelfall des Teils „Keine Sicherheitsbauorgien“ (Einleitung und die ersten drei Punkte) mit Grund offen ausweisen (`regel_hinweis_statt_grenze`); der Fremdlösungs-Nachweis, der Vergleichslauf, die Ausschlusswege, „Folge bei Verstoß“ und die Handgriff-Zeile bleiben wörtlich.

**Herkunft (ungeprüfte Praxis, 2026-08-12):**
Abgelöst am 2026-12-25 (#5574), Grund: auch der Fremdlösungs-Handgriff braucht Nachweis, bei Konto oder Zugangsdaten den festen Halt (Nachtrag Runde 2); alter Wortlaut: „Felder *Handgriff*, *Vorbereitet*, *Warum nur Hans*“.
Datum = Tag, an dem die Regel auf `main` ging (Commit `bb2c75481`, „SYS-FVE-01 nach main“); das Datum der Hans-Direktive selbst ist nicht belegt.
Aus dem Regelteil hierher verschoben (Absatz „Wer urteilt“, letzter Satz, alter Wortlaut): Die Direktive *„hör auf, dich und deine Arbeit immer als besser zu bewerten"* gilt weiter: „unseres ist besser" ist kein Nachweis — nur belegte Gründe zählen.
Alter Wortlaut (bis 2026-12-02, Zeile 41): „* **Ausnahme — der Lauf geht nicht** (Download, Konto, kein Zugang): Dann stehen in der Zeile ein **benannter Messweg** (wie der Lauf später möglich wäre) **und Hans' Wort**, dass er auf den Lauf verzichtet. Download und Konto gibt es nur auf Hans' Ja; das Set legt sie nicht still als erledigt vor.“. Anlass: Hans' Wort 2026-12-02 (#3453); Verzichtsweg eingeführt mit Commit `f191347034` (#2579).
Alter Wortlaut (bis 2026-12-04, drei Ausschlusswege): Zeile 41, letzter Teil: „Ausschluss oder Verzicht gibt es nur auf einem der **drei Ausschlusswege**: (1) Vergleichslauf mit Zahlen nebeneinander und Fundort der Rohausgabe; (2) Hans' eigener ausdrücklicher Verzicht, von ihm aus gesagt, sein Wort mit Fundort (die Zeile vermerkt dann einen fehlenden Schadensbeleg); (3) eine **Empfehlung** zu verzichten, durch Set oder Prüfer, mit **belegtem Schaden** (Ausgaben mit Wert und Quelle, oder ein benanntes Risiko mit Quelle), **benanntem Messweg** und **Hans' Wort mit Fundort**. „Zu aufwendig“ ist nie ein Schaden, und ein bloßes „ja“ auf eine solche Empfehlung heilt sie nicht.“; Angabe 4 (Zeile 33): „Ein Doku-Zitat oder eine fehlende Funktion allein trägt **keinen Ausschluss**; sie dürfen den Lauf erklären, nicht ersetzen.“; Zeile 42: „Kein gültiger Ausschluss:** „nur nach Doku“, „nach Beschreibung“, „nicht gemessen“, „nicht getestet“, auch mit benanntem Messweg, solange keiner der drei Ausschlusswege im Absatz „Ausnahme — der Lauf geht (noch) nicht“ greift. Eine solche Zeile ist **offen**, nicht ausgeschlossen: Das Werkzeug bleibt Kandidat, bis es gelaufen ist oder einer der drei Ausschlusswege greift.“; Zeile 52: „„Laut Doku kann es das nicht"* oder *„nicht gemessen"* — solange keiner der drei Ausschlusswege im Absatz „Ausnahme — der Lauf geht (noch) nicht“ greift.“. Anlass: Hans-Entscheid 2026-12-03 (#3453, Kommentar 7393830415).

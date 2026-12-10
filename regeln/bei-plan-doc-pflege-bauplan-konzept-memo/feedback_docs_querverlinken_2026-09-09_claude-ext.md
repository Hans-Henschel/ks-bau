---
name: feedback_docs_querverlinken
description: Plan-Docs einer Initiative immer gegenseitig verlinken (Bauplan/Konzept/Memo)
lagen:
  - Bei Plan-Doc-Pflege (Bauplan, Konzept, Memo)
bindung: P2
maschinell geprüft: ""
---

Jede Initiative-Doc-Gruppe (Bauplan · Konzept/Landkarte · Memo) bekommt gegenseitige Navigations-Links, damit Hans schnell zwischen ihnen hin- und herspringen kann. Konvention: eine `🧭`-Navigationszeile direkt unter dem Rück-Link `> ⬆ **Übersicht:**` jedes Docs, die auf die je anderen vorhandenen Docs derselben Initiative zeigt (`**Konzept:** keines` ist zulässig) — die eine Definition der 🧭-Zeile steht in `regeln/bei-plan-doc-pflege-bauplan-konzept-memo/regel_plan_doc_ablage_namen_schichten_2026-11-15_ticket-1978.md` (§Navigationszeile).

**How to apply:** Beim Anlegen/Bearbeiten eines Initiative-Docs die Navigations-Zeile setzen/aktualisieren. Doc-Links sind Laien-Ebene-safe — sie lösen DocGuard-W1 nicht aus (kein `datei:zeile`-Tech-Marker). Relative Pfade nutzen (die Plan-Papiere einer Initiative liegen im selben Ordner `docs/vorhaben/<bereich>/<nr>-<name>/`, Ablage-Regel `regel_plan_doc_ablage_namen_schichten`). Gilt für alle Sets.


Wird ein Plan-Doc neu angelegt (Konzept · Bauplan · Memo) oder entsteht eine Beziehung
zwischen Initiativen (Schwester, Vorbedingung, Nachfolger, Schließungs-Karte), werden die
Querverweise sofort an einen Hintergrund-Helfer gegeben — nie zwei Helfer an derselben Datei —
und **in beide Richtungen** nachgezogen, nicht nur vom Neuen aufs Alte; beide Richtungen sind vor
Fertigmeldung synchron.
Dazu gehört die Kopfzeile des Plans, die die Verweise auf Memo und bei Bestand Konzept trägt (`regel_plan_doc_ablage_namen_schichten` §Bauplan-Doc: drei Schichten, Schicht 1); eine Ticketzeile mit `Detail`-Zelle kennt die Plan-Form nicht.

**Why:** Der Doc-Check (`papier_check` Check A) meldet bei Links nur **tote**,
**nicht** fehlende Seitwärts-Verweise zwischen Geschwister-Docs; einzig die 🧭-Zeile eines Wellen-Bauplans zum Hauptplan liest der Plan-Wächter (`scripts/docwacht_bauplan_waechter.py:226`). Die übrige Lücke ist also
maschinell unsichtbar und reine Disziplin.

**How to apply:** Beim Anlegen eines Docs die 🧭-Zeile mit allen Nachbarn füllen **und** in
jedem genannten Nachbarn den Gegenverweis setzen. Bei Initiative-Beziehungen eine eigene
🔗-Zeile mit einem Satz, *warum* die andere Seite relevant ist — ein nackter Link sagt nicht,
wozu man ihn klickt. Kopfzeile des Plans: trägt die Verweise auf alle tragenden Docs (Memo, bei Bestand Konzept), nicht nur auf das
zuerst angelegte. Verwandt: [[feedback_jeder_offene_punkt_in_uebersicht_2026-09-09_claude-ext]] · [[feedback_menschen_lesbarkeit_erste_prio_2026-09-09_claude-ext]].

**Herkunft (Entscheidung mit Begründung, 2026-07-29):**
**Warum:** Hans-Direktive 2026-07-29 „bitte immer in den Docs verlinken zwischen Bauplan, Konzept, fahrplan, dass ich schnell hin und herkann". Vorher waren Memo und Konzept oft isoliert (nur einseitig vom Bauplan verlinkt oder gar nicht).

Why-Zeile, Beginn: Hans-Anweisung 2026-08-16, wörtlich: *„bitte auch immer an die Verlinkungen denken und
diese auch nachziehen, damit ich zwischen den docs schneller hin und her kann."* Anlass: Ein
frisch angelegter Bauplan hing ohne Rückweg da — weder das Konzept noch die Ticketzeile
kannten ihn.
*(Paar-Eintrag: feedback_verlinkung_immer_nachziehen - gemeinsam uebernommen, W-NEUTRAL-M1BC-1)*
Alter Wortlaut der How-to-apply-Zeile (W6-E3b 2026-11-30; die Ordner je Papier-Typ sind abgelöst durch einen Ordner je Vorhaben, `regel_plan_doc_ablage_namen_schichten` Zeile 18): „Relative Pfade nutzen (`../konzepte/…`). Gilt für alle Sets, nicht nur Set-F.“
Aus dem Regelteil hierher verschoben (W7-E2 2026-12-01, Ausnahme (c), Selbstverweis ohne Wirkung): „Verwandt: [[feedback_docs_querverlinken_2026-09-09_claude-ext]]“ (die Datei verwies auf sich selbst).
Abgelöst am 2026-12-02 (W8), Grund: Die Überschrift „🧭-Navigationszeile“ gibt es in der Plan-Regel nicht, der Abschnitt heißt „Navigationszeile“ (`grep -n "^## " regel_plan_doc_ablage…`: :100); „Konzept: keines“ ist nach `regel_plan_doc_ablage…:108` zulässig, „die je anderen Docs“ meint die vorhandenen; alter Wortlaut: „Konvention: eine `🧭`-Navigationszeile direkt unter dem Rück-Link `> ⬆ **Übersicht:**` jedes Docs, die auf die je anderen Docs derselben Initiative zeigt — die eine Definition der 🧭-Zeile steht in `regeln/bei-plan-doc-pflege-bauplan-konzept-memo/regel_plan_doc_ablage_namen_schichten_2026-11-15_ticket-1978.md` (§🧭-Navigationszeile).“
Abgelöst am 2026-12-02 (W8), Grund: Die Plan-Form kennt keine Ticketzeile mit `Detail`-Zelle (`grep -rn "Ticketzeile\|Detail.-Zelle" regeln` ohne Archiv: nur diese Datei; kanonische Tabelle `| Welle | Was sie tut (in einfach) | notwendigkeit | Status |`, `regel_plan_doc_ablage…:79`); die Verweise auf Memo und Konzept trägt die Kopfzeile (`:72`); alter Wortlaut: „Dazu gehört die `Detail`-Zelle der Ticketzeile im Plan.“
Abgelöst am 2026-12-02 (W8), Grund: derselbe Grund wie oben (keine `Detail`-Zelle der Ticketzeile in der Plan-Form, Kopfzeile trägt die Verweise, `regel_plan_doc_ablage…:72`); alter Wortlaut: „Ticketzeile: `Detail`-Zelle trägt alle tragenden Docs, nicht nur das zuerst angelegte.“
Abgelöst am 2026-12-02 (W8), Grund: `papier_check.py` prüft als Link-Check nur tote Links (Check A, Kopf der Datei: „A  tote Links“; Checks D, H, F6 betreffen Plan-Aufbau, Namen, geschlossene Tickets); einen Check auf fehlende Rück-Links zur Übersicht gibt es dort nicht (`grep -n -i "rücklink\|rueck-link\|⬆" scripts/papier_check.py`: nur Zeile 730, ein Filter), den Rück-Link des Wellen-Plans zum Hauptplan prüft die Docwacht (R6); alter Wortlaut: „Der Doc-Check meldet nur **tote** Links und fehlende **Rück**-Links zur Übersicht, **nicht** fehlende Seitwärts-Verweise zwischen Geschwister-Docs; einzig die 🧭-Zeile eines Wellen-Bauplans zum Hauptplan liest der Plan-Wächter (`scripts/docwacht_bauplan_waechter.py:226`).“

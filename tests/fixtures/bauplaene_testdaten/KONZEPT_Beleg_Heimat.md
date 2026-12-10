# KONZEPT — I-Beleg-Heimat (Check 17 befolgbar machen)

**Stand:** 2026-07-12 (Initiative 3/3 abgeschlossen) · **Bauplan:** [BAUPLAN_Beleg_Heimat.md](../../../_archive/plan/bauplaene/BAUPLAN_Beleg_Heimat.md)

> ⚠ **Test-Anker, nicht verschieben ohne Nachzug.** Dieses Konzept ist tech-frei und liegt als Testdatei hier; der Dogfood-Selbsttest des Hygiene-Wächters lädt genau diese Datei direkt (streng, ohne Papier-Auflösung), um zu beweisen, dass der strenge Pfad an einem echten Fall 0 Treffer liefert. Fehlt die Datei, meldet der Selbsttest rot.

---

## Vision-Anker

**Vision in Schritten:**
1. **Problem:** Ein Wächter („Check 17") meldet dauerhaft ~85 Stellen, an denen technische Verweise in der Laien-Ebene von Konzepten stehen. Weil niemand gezwungen ist, sie aufzuräumen, wird die Meldung **dauerhaft weggeklickt** — und entwertet damit jede gelbe Warnung.
2. **Messung, nicht Vermutung:** 3 von 9 Konzepten sind komplett sauber; zwei technische Konzepte tragen zusammen den Löwenanteil — und **beide haben bereits einen Bauplan**, in dessen Technik-Ebene die Belege längst hingehören. Sie sind nur nie dorthin gewandert.
3. **Kern-Einsicht:** Konzepten wird **keine** neue Technik-Ebene aufgedrängt. Die Beleg-Heimat existiert schon — die Technik-Ebene B des Bauplans. Die Lücke ist **Zeitpunkt + Umzug**: Das Konzept entsteht zuerst (Belege landen darin), der Bauplan kommt später, der Umzug passiert nie.
4. **Lösung (zwei Griffe):** (a) **Umzugs-Disziplin** — sobald ein Konzept einen Bauplan hat, wandern seine Belege in dessen Ebene B, das Konzept behält einen groben Laien-Verweis. (b) **Vor-Bauplan-Duldung** — solange ein Konzept **keinen** Bauplan hat, schweigt der Wächter (Belege haben dort kurzzeitig keine andere Heimat).
5. **Ergebnis:** Aus ~85 ewig-ignorierten Treffern wird eine **kleine, schließbare, echte** Liste. Der Wächter wird wieder zu einem Signal, dem man folgen kann.

**Visuelle Karte (Beleg-Lebensweg):**
```
   IDEATION                         BAU-REIFE
   ─────────                        ─────────
   Konzept entsteht                 Bauplan existiert
   (Recon, Belege                   ┌───────────────┐
    fallen an)                      │  Konzept       │  grober Laien-Verweis
        │                           │  (Vision, tech-│  "Details: Bauplan Ebene B"
        ▼                           │   frei)        │
   ┌───────────┐   Bauplan          └───────┬───────┘
   │ Konzept    │   geboren                 │  UMZUG (Weg 1)
   │ trägt      │ ───────────────►          ▼
   │ Belege     │                   ┌───────────────┐
   │ (geduldet, │                   │  Bauplan       │  datei:zeile, Klasse,
   │  Weg 2)    │                   │  Ebene B (Tech)│  Reissleinen — hier legal
   └───────────┘                   └───────────────┘
   Check 17: STILL                  Check 17: fällig (flag bis Umzug erfolgt)
   5h-Tor: STILL                    5h-Tor: hart (Konzept muss sauber sein)
```

---

## 1. Der Schmerz (Laien-Ebene)

Der Wächter zeigt eine Aufräum-Schuld, zu deren Tilgung ihn kein Tor zwingt: Die betroffenen Konzepte werden gerade nicht bearbeitet, also bleibt die Schuld liegen und die Meldung feuert ins Leere. Wer eine gelbe Warnung dauernd ignoriert, lernt, **alle** gelben Warnungen zu ignorieren — das ist der eigentliche Schaden.

Zugleich ist der Wächter **nicht** einfach „zu streng": Er setzt eine bewusst gewählte Regel um (Konzepte bleiben für Hans lesbar, Technik gehört in den Bauplan). Das Problem ist nicht die Regel, sondern dass **der Umzug der Belege fehlt** und dass **von-Natur-aus technische Konzepte in der frühen Phase keine Beleg-Heimat haben**.

## 2. Mentales Modell

- **Konzept** = Hans-Vision. Was, warum, wie hängt es zusammen. Bleibt lesbar, selten gepflegt.
- **Bauplan Ebene B** = der Arbeitsort der Sets. Hier wohnen Datei-Pfade, Zeilen, Bau-Klassen und Notbremse-Vermerke — **ausnahmslos**. Diese Heimat existiert bereits.
- **Beleg-Lebensweg:** Belege entstehen in der Ideenphase (im Konzept), ihr Zuhause ist aber der Bauplan. Der Übergang ist heute unbewacht → Belege bleiben im Konzept kleben.

## 3. Die zwei Griffe (konzeptionell)

- **Weg 1 — Umzugs-Disziplin:** Existiert zu einem Konzept ein Bauplan, gehören dessen Belege in die Bauplan-Ebene-B. Das Konzept behält einen groben Laien-Verweis („Fundstellen im Bauplan Ebene B"). Kein Informationsverlust — die Belege ziehen um, sie verschwinden nicht.
- **Weg 2 — Vor-Bauplan-Duldung:** Solange ein Konzept keinen Bauplan hat, dulden Wächter **und** das harte Claim-Tor technische Belege im Konzept. Sobald ein Bauplan existiert, wird der Umzug fällig — und beide Tore werden wieder streng.

**Warum das genau die Sorgen auflöst:**
- *„Aufdrängen"* — nein: Saubere Konzepte (ein Drittel) brauchen keine Technik und bekommen keine. Die Duldung ist ein Ventil, keine Pflicht-Sektion.
- *„Re-Vermüllung durch Lockern"* — nein: Sobald der Bauplan da ist, bleibt die Konzept-Ebene durch das harte Tor auf Null-Toleranz. Gelockert wird nur die *frühe* Phase, in der es ohnehin keine Alternative gibt.

## 4. Reichweite / Nicht-Scope

- **In Scope:** Regel-Formulierung (Dokument-Architektur), Wächter- + Claim-Tor-Verhalten (bauplan-abhängig scharf schalten), Verteilung der Alt-Beleg-Migration an die Owner.
- **Nicht in Scope (Owner-Sache, nicht Set-D-Bau):** Der tatsächliche Umzug der Alt-Belege in den zwei technischen Konzepten — das ist Arbeit an fremden Konzepten + deren Bauplänen und geht als Handoff an die jeweiligen Owner.
- **Nicht in Scope:** Eine eigene Technik-Ebene *innerhalb* von Konzepten (der frühere Vorschlag — verworfen, weil redundant zur Bauplan-Ebene-B und Aufdräng-Risiko).

## 5. Offene Frage (Rest-Risiko)

Ein Konzept könnte theoretisch **dauerhaft** ohne Bauplan bleiben und so als Technik-Deponie missbraucht werden (Weg-2-Duldung greift unbegrenzt). Bewertung: gering — praktisch bekommt jede Bau-reife Initiative einen Bauplan (Pflicht vor Bau), und der Fahrplan macht bauplan-lose Konzepte sichtbar. Mögliche spätere Härtung (eigenes Go): Alters-Nudge für Konzepte, die lange technisch **und** bauplan-los bleiben. Vorerst bewusst nicht gebaut.

> **Technische Belege zu diesem Konzept** (betroffene Prüf-/Tor-Stellen, Marker-Zählungen, Migrations-Fundstellen): **[BAUPLAN_Beleg_Heimat.md](../../../_archive/plan/bauplaene/BAUPLAN_Beleg_Heimat.md), Ebene B.** — dieses Konzept bleibt bewusst tech-frei (dogfood der eigenen Regel).

---
name: Audit-Pflicht nicht umgehen + Post-Bau-Selbst-Evaluation
description: "Audit bei Kern-Auslöser, auch nach Cross-Check; Stand-Nachzug aus feststehenden Ergebnissen frei, unklarer neuer Inhalt nie; je Bau-Schritt 3-Zeilen-Eval."
type: feedback
originSessionId: 0032c231-e8fe-423e-b96a-b24ec860b13a
lagen:
  - Bei Auditor-Lauf-Prüfung
bindung: P1
maschinell geprüft: ""
---

Nach Subagent-Bauten mit Kern-Audit-Auslöser läuft das Audit-Tor (Pflicht-Weg `WFB-AUDIT-02`, `python scripts/gegencheck.py --pruef-art audit`; Audit-Tor-Regel Phase AUDIT-TOR); reiner Stand-Nachzug aus feststehenden Ergebnissen ist ausgenommen, unklaren neuen Inhalt nicht als Stand-Nachzug freistellen. Das ist nicht optional. Router-eigener Cross-Check (Pyflakes, Import-Smoke, validate_code_write, Struktur-Diff) ist hilfreich, aber **nicht Audit-Tor-Äquivalent** — er läuft parallel, nicht alternativ.

**How to apply:**
- Nach jedem Subagent-Bau mit Kern-Audit-Auslöser: Audit-Tor-Lauf über `WFB-AUDIT-02`, auch wenn Router-Cross-Check bereits grün gemeldet hat.
- Router-Cross-Check ist Vorab-Signal; bindend ist allein das GO von `WFB-AUDIT-02` (`regeln/bei-auditor-lauf-pruefung/regel_audit_tor_landung_abschluss_2026-11-15_ticket-1978.md`, Phase AUDIT-TOR). Ein Befund-Text ohne GO öffnet das Tor nicht.
- Kein „wir wissen wie es geht, sparen uns die Runde" — das Signal wann das System kaputt ist, geht sonst verloren.
- Ausnahme: explizit als Mini-Edit deklarierter Fix der Auditor-Scope-Kriterien eindeutig nicht trifft (z.B. Typo-Korrektur in Persona-Metadaten). Reiner Stand-Nachzug aus feststehenden Ergebnissen ist ausgenommen; unklaren neuen Inhalt nicht als Stand-Nachzug freistellen. Im Zweifel Audit laufen lassen.

**Ausnahme Testläufe:** Testläufe (Volltest, `pytest`) als Skript-Lauf darf der Router selbst anstoßen; Werkzeuge bedienen ist Anstoßen, kein Erzeugen (`AGENTS.md` §„Der Router erzeugt nichts“). Auswertung und Bau-Korrektur gehen an Helfer.

**Audit-Recheck:** Auch der Recheck nach einem Folge-Edit läuft über `WFB-AUDIT-02`; Router-Eyeballing ersetzt ihn nicht, denn bei ausgelöstem Audit öffnet allein das GO von `WFB-AUDIT-02` das Tor und das Prüfen geht an Helfer (Kern: „Der Router erzeugt nichts“). **Audit-Pflicht für Erstbau bleibt ungebrochen.**

---

## Sektion B — Post-Bau Selbst-Evaluation (Regelfall)

Damit Fehl-Einstufungen der Bau-Klasse auffallen, steht bei einem Bau-Schritt im Regelfall ein 3-Zeilen-Eval als Selbst-Check am Ende des Status:

```
## Bau-Eval
- Klasse: X (passend / hätte Y sein müssen)
- Zeit: ~N Min
- Verhältnis: ✓ / ⚠ / ✗ — Begründung in 1 Zeile
```

**How to apply:**

Damit der Eval nicht in nur eine Richtung kippt, wird im Regelfall symmetrisch geprüft — beide Richtungen:

- **Zu viel Mechanik:** Klasse 0/1 mit >3 Min, voller Subagent-Brief, Auditor-Lauf → nächster Fall niedriger einstufen
- **Zu wenig Vorsicht:** Klasse 3/4 ohne Auditor, ohne Brainstorming, mit Reparatur-Folgen → nächster Fall volle Mechanik
- **Reparatur ≥2 Iterationen** an gleicher Stelle: ⚠ Anzeichen, dass der Recherche-/Pflaster-Check fehlte (Heuristik, keine belegte Ursache; Schwellen ⚠ BAUCH, `regeln/bevor-ein-subagent-gebrieft-wird/BAUKLASSEN.md:20`)
- **Reparatur ≥3 Iterationen:** ✗ Anzeichen, dass die Klasse falsch eingestuft und die Wurzel nicht erkannt war (Heuristik, keine belegte Ursache; ⚠ BAUCH)

Master-Dokument: `regeln/bevor-ein-subagent-gebrieft-wird/BAUKLASSEN.md`. Klassen-Tabelle dort, Eval-Format dort, Eskalations-Regeln dort.

Abweichung vom Regelfall der Sektion B mit Grund offen ausweisen (`regel_hinweis_statt_grenze`); Sektion A (Audit-Tor, Audit-Recheck, Ausnahme Testläufe) bleibt wörtlich.

**Herkunft (ungeprüfte Praxis, 2026-05-22):**
Konsolidiert 2026-05-22 (W-Disz-4a) — Teil-Merge.
Alter Wortlaut der Zeile „Router-Cross-Check ist Vorab-Signal“: „Router-Cross-Check ist Vorab-Signal, Auditor ist die bindende Abnahme.“
Abgelöst am 2026-11-30 (Commit `2077e7e423`), Grund: widerspricht dem Audit-Tor (`WFB-AUDIT-02`) und dem Kern „Der Router erzeugt nichts“ (`AGENTS.md:80 @ 66ca9039b8`); ersetzt durch den Absatz „Audit-Recheck“. Alter Wortlaut der Recheck-Skip-Klausel:
**Recheck-Skip-Klausel (neu 2026-05-07):** Audit-Recheck nach 1-Zeilen-Edit der **wörtlich Auditor-Vorschlag** war (= bereits-auditierte Empfehlung in vorherigem Audit-Bericht) kann durch Router-Eyeballing ersetzt werden, wenn ALLE drei erfüllt:
1. Edit ist 1:1 wie Auditor in vorherigem Bericht empfohlen
2. AST-Parse clean (Sub-Bericht)
3. Variable-Scope-Check durch Router-Bash (wenn Edit Variable einführt)

**Audit-Pflicht für Erstbau bleibt ungebrochen** — diese Klausel betrifft nur den Recheck nach erstem Audit der den exakten Folge-Edit empfohlen hat.

**Mess-Stab:** Wenn Router-Eyeballing Recheck ersetzt, im Hauptchat 1-Zeile dokumentieren („Audit-Recheck-Skip per Klausel: Edit 1:1 wie W-A.1-Audit empfohlen + AST clean + Scope verifiziert"). Bei Zweifel Audit-Sub laufen lassen.
Abgelöst am 2026-12-01 (Audit R2), Grund: die zwei Regeln, auf die der Satz zeigt, gelten nicht mehr als Regeln: `feedback_sandbox_volltest_vor_hans` liegt im Archiv (`regeln/_archive/feedback_sandbox_volltest_vor_hans.md`, archiviert 2026-11-15, `cafad58912`), `feedback_boot_tests_selbst` ist gelöscht (`5713be807c`, 2026-11-02; `git ls-files | grep -i boot_tests` leer), und `scripts/regeln_lookup.json` (`LOOKUP_TABELLE`, `scripts/regeln_index.py:76`) führt keinen Sandbox-Eintrag (`git grep -n -i sandbox -- scripts/regeln_lookup.json` leer). Der Satz war eine Konsolidierungs-Notiz (W-Disz-4a: die zwei Regeln bleiben eigene Dateien), keine Handlungsanweisung; alter Wortlaut: „Sandbox-Volltest + Boot-Tests bleiben solo, weil die Regel-Lookup-Tabelle sie einzeln nennt.“ (`tests/fixtures/regeln_lookup_ableitung.json:76-78` nennt die archivierte Datei nur als Beispiel-Situation.)
Abgelöst am 2026-12-01 (W7-E3b), Grund: die Audit-Tor-Regel (`regeln/bei-auditor-lauf-pruefung/regel_audit_tor_landung_abschluss_2026-11-15_ticket-1978.md:17,19`) macht `WFB-AUDIT-02` (`scripts/gegencheck.py`) zum Pflicht-Weg und `WFB-AUDIT-01` (`ks-code-auditor`) zum optionalen werkzeugeigenen Zusatz; „der Auditor“ ließ offen, welcher Prüfweg Pflicht ist; alter Wortlaut (Beschreibung): „Auch wenn Router Cross-Check selbst macht — Auditor-Runde läuft zusätzlich, nicht alternativ. Router-Cross-Check ersetzt den Auditor nicht.“
Abgelöst am 2026-12-01 (W7-E3b), Grund: die Audit-Tor-Regel (`regeln/bei-auditor-lauf-pruefung/regel_audit_tor_landung_abschluss_2026-11-15_ticket-1978.md:17,19`) macht `WFB-AUDIT-02` (`scripts/gegencheck.py`) zum Pflicht-Weg und `WFB-AUDIT-01` (`ks-code-auditor`) zum optionalen werkzeugeigenen Zusatz; „der Auditor“ ließ offen, welcher Prüfweg Pflicht ist; alter Wortlaut (erster Absatz): „Nach Subagent-Bauten mit Kern-Audit-Auslöser wird der Auditor aufgerufen; reiner Stand-Nachzug aus feststehenden Ergebnissen ist ausgenommen, unklaren neuen Inhalt nicht als Stand-Nachzug freistellen. Das ist nicht optional. Router-eigener Cross-Check (Pyflakes, Import-Smoke, validate_code_write, Struktur-Diff) ist hilfreich, aber **nicht Auditor-Äquivalent** — er läuft parallel, nicht alternativ.“
Abgelöst am 2026-12-01 (W7-E3b), Grund: die Audit-Tor-Regel (`regeln/bei-auditor-lauf-pruefung/regel_audit_tor_landung_abschluss_2026-11-15_ticket-1978.md:17,19`) macht `WFB-AUDIT-02` (`scripts/gegencheck.py`) zum Pflicht-Weg und `WFB-AUDIT-01` (`ks-code-auditor`) zum optionalen werkzeugeigenen Zusatz; „der Auditor“ ließ offen, welcher Prüfweg Pflicht ist; alter Wortlaut (How to apply, erste Zeile): „- Nach jedem Subagent-Bau mit Kern-Audit-Auslöser: Auditor-Runde, auch wenn Router-Cross-Check bereits grün gemeldet hat.“
Abgelöst am 2026-12-01 (W7-E3b), Grund: die Audit-Tor-Regel (`regeln/bei-auditor-lauf-pruefung/regel_audit_tor_landung_abschluss_2026-11-15_ticket-1978.md:17,19`) macht `WFB-AUDIT-02` (`scripts/gegencheck.py`) zum Pflicht-Weg und `WFB-AUDIT-01` (`ks-code-auditor`) zum optionalen werkzeugeigenen Zusatz; „der Auditor“ ließ offen, welcher Prüfweg Pflicht ist; alter Wortlaut (How to apply, zweite Zeile): „- Router-Cross-Check ist Vorab-Signal; bindend ist allein das GO von `WFB-AUDIT-02` (`regeln/bei-auditor-lauf-pruefung/regel_audit_tor_landung_abschluss_2026-11-15_ticket-1978.md`, Phase AUDIT-TOR). Der Befund-Text des Auditors (`WFB-AUDIT-01`) öffnet das Tor nicht.“
Abgelöst am 2026-12-02 (W8), Grund: F2: im Repo findet sich keine Boot-Test-Datei, kein Boot-Test-Pytest-Marker (`pytest.ini:18-21`: nur `nur_lokal`, `schwer`, `echt_gitleaks`) und kein Skript, das „Boot-Test“ enthält (`git grep -n -i "boot.test\|boot_test\|boottest" -- scripts tests .github docs/tech pytest.ini` = 0 Treffer, ebenso `boot-test`); `feedback_boot_tests_selbst` ist gelöscht (`5713be807c`, 2026-11-02, Herkunft) (Beschreibung); alter Wortlaut: „Testläufe (Volltest, Boot-Tests, `pytest`) darf der Router als Skript-Lauf selbst anstoßen.“
Abgelöst am 2026-12-02 (W8), Grund: F2: im Repo findet sich keine Boot-Test-Datei, kein Boot-Test-Pytest-Marker (`pytest.ini:18-21`: nur `nur_lokal`, `schwer`, `echt_gitleaks`) und kein Skript, das „Boot-Test“ enthält (`git grep -n -i "boot.test\|boot_test\|boottest" -- scripts tests .github docs/tech pytest.ini` = 0 Treffer, ebenso `boot-test`); `feedback_boot_tests_selbst` ist gelöscht (`5713be807c`, 2026-11-02, Herkunft) (Regelteil); alter Wortlaut: „Testläufe (Volltest, Boot-Tests, `pytest`) als Skript-Lauf darf der Router selbst anstoßen; Werkzeuge bedienen ist Anstoßen, kein Erzeugen (`AGENTS.md:80 @ 66ca9039b8`).“
Abgelöst am 2026-12-02 (W8), Grund: F7: „hat gefehlt“ und „Klasse falsch eingestuft, Wurzel nicht erkannt“ setzten eine Ursache als gegeben; belegt ist nur die Zahl der Iterationen, die Deutung ist eine Heuristik ohne Messweg (`regeln/bevor-ein-subagent-gebrieft-wird/BAUKLASSEN.md:20,112`) (≥2); alter Wortlaut: „- **Reparatur ≥2 Iterationen** an gleicher Stelle: ⚠ Recherche-/Pflaster-Check hat gefehlt“
Abgelöst am 2026-12-02 (W8), Grund: F7: „hat gefehlt“ und „Klasse falsch eingestuft, Wurzel nicht erkannt“ setzten eine Ursache als gegeben; belegt ist nur die Zahl der Iterationen, die Deutung ist eine Heuristik ohne Messweg (`regeln/bevor-ein-subagent-gebrieft-wird/BAUKLASSEN.md:20,112`) (≥3); alter Wortlaut: „- **Reparatur ≥3 Iterationen:** ✗ Klasse falsch eingestuft, Wurzel nicht erkannt“
Abgelöst am 2026-12-30 (#3639 W-AR-7), Grund: die Auditor-Rolle liegt im Archiv des Papier-Repos, Prüfweg nach dem Bau ist das Audit-Tor `WFB-AUDIT-02`; alter Wortlaut: „`ks-code-auditor` (`WFB-AUDIT-01`) ist nur ein optionaler werkzeugeigener Zusatz, Audit-Tor-Regel Phase AUDIT-TOR“ · „Der Befund-Text des optionalen Zusatz-Auditors `ks-code-auditor` (`WFB-AUDIT-01`) öffnet das Tor nicht.“

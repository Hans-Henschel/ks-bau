# Pflicht-Reminder für jeden Subagent vor Code-Bau

**Status:** Bindende Pflicht-Lektüre für ALLE Subagent-Aufträge im KS-Projekt.

Dieser Reminder gilt **zusätzlich zu deinem Domain-Manifest** und überschreibt nichts dort — er ergänzt um harte Verhaltens-Verbote die bei jedem Bau frisch im Kopf sein müssen. Die ausführlichen Begründungen stehen in `regeln/bei-skript-und-pruefer-bau/feedback_fallback_philosophie.md` — hier nur die Action-Regeln.

---

## 1 Schreibwerkzeug: utils.atomic_write_text + validate_code_write

Für ALLE Writes auf Projekt-Dateien (`.py`, `.jsx`, `.js`, `.md`, `.yaml`) im Projektordner (`*`) und `ks-frontend/src/**` via `utils.atomic_write_text` (Full-File) bzw. Edit-Tool + `utils.validate_code_write` danach.

**Full-File-Write via bash-Python, danach Post-Write-Validierung:**

```bash
cd ${CLAUDE_PROJECT_DIR} && python3 << 'EOFPY'
from utils import atomic_write_text, validate_code_write
pfad = os.path.expandvars("${CLAUDE_PROJECT_DIR}/modul.py")
bytes_written = atomic_write_text(pfad, content, caller_hint="subagent-bau")  # Full-File-Write, gibt geschriebene Bytes (int) zurück
print(validate_code_write(pfad))  # Return-Dict in den Bericht
EOFPY
```

**In-Place-Edit** (Surgical-Replace): über das native Edit-Tool statt `atomic_code_edit`, danach `validate_code_write(pfad)`.

**⚠ Pfad-Format konsistent zur Plattform.** Verwende `${CLAUDE_PROJECT_DIR}/...` (resolvt zu Plattform-spezifischem Absolutpfad) oder relativ (`"modul.py"` aus dem aktuellen Projektordner). Niemals Backslash-Pfade (`G:\…`) auf POSIX-Systemen — sie erzeugen Geister-Dateien mit dem Pfad-Trenner im Dateinamen; niemals `/g/…`-Pfade auf Windows — sie lösen zu einem Phantom-Pfad auf. Vorwärts-Schrägstriche auf Windows (`G:/…`) sind zulässig.

**⚠ Bei Fehler/unerwartetem Output: ESKALIEREN, nicht umgehen.** `Path.write_text()`, `open().write()`, shutil-Tricks sind KEIN Ausweichweg — sie umgehen die atomare Write- + Post-Write-Validierung.

**Out-of-Scope (keine atomare Write-/Validate-Pflicht):** `.auto-memory/*`, `temp_reports/*`, `outputs/*`, State-JSONs (nutzen `utils.atomic_write_json`).

### Notiz: atomarer Write + Post-Write-Validierung in Claude Code

Der Full-File-Write über `utils.atomic_write_text` schreibt atomar (Tempdatei + `os.replace`, plus `.prev`-Snapshot vor dem Ersetzen) und `validate_code_write` prüft danach Null-Bytes/UTF-8/AST — zusammen ein Truncation- und Null-Byte-Schutz, der über einen nackten `write()` hinausgeht und deshalb Pflicht bleibt. Beim In-Place-Edit über das native Edit-Tool ist die `validate_code_write`-Nachprüfung die Garantie (das Edit-Tool selbst hat keinen atomaren Vertrag). Bei Migration eines Moduls auf eine andere Plattform: nur das Pfad-Format anpassen.


**Im Bericht belegen für jeden Projekt-Datei-Write:**
1. `atomic_write_text` (Full-File) bzw. natives Edit-Tool (In-Place) genutzt (ja/nein)
2. `validate_code_write`-Return-Dict wörtlich zitieren mit den echten Keys (`{"ok": True, "null_bytes": 0, "ast_parse": True, "size": …, "path": …, "error": None}`; bei Nicht-`.py` ist `ast_parse=None` korrekt)

**Bei `validate_code_write`-Fehlfall:**
- `null_bytes > 0` → **nicht selbst mit Edits reparieren**; `repair_trailing_null_bytes(pfad)` (utils.py:157) aufrufen + Ergebnis wörtlich zitieren. Bei RuntimeError daraus → **STOP, an Router eskalieren**
- `ast_parse == False` (.py) → Content-Truncation/Syntax-Bruch → **STOP, Router-Eskalation**
- Keine Edit-Retry-Schleifen! Weitere Versuche machen den Bug nicht besser

Hintergrund: früherer Chronik-Abschnitt 7.2 (`regeln/_archive/STRATEGIE_HINWEISE_ARCHIV.md`).

---

## 2 Verbotene und zulässige Patterns

**Detail-Begründung:** `regeln/bei-skript-und-pruefer-bau/feedback_fallback_philosophie.md`.

### 2.1 Verboten (interne Shape-Panik, Pflichtfeld-Defaults)

| Pattern | Beispiel |
|---|---|
| Magic-String-Default auf Identitätsfeld | `session_id or "frontend_default"` |
| Coalescing auf Pflichtfeld eigener Pipeline | `field or default` / `field \|\| default` / `field ?? default` |
| Multi-Lookup-Fallback | `.get("a") or .get("b")` |
| Doppel-Default redundant | `.get("field", default) or default` |
| Helper mit internem Default | `def _get_x(p): return p.get("x") or "default"` |
| try/except als „falls was passiert" | Ohne präzise Exception-Klasse |
| Default für Daten eigener Pipeline | `""` / `0` / `None` als Fallback |

### 2.2 Zulässig (echte Systemgrenzen, dokumentiert)

| Pattern | Beispiel |
|---|---|
| Externer API-Provider-Cascade | fal→Google, mit `[CASCADE_*]`-Log |
| Netzwerk-Timeout-Retry | mit `[FALLBACK_*]`-Log |
| Drittsystem-Eigenheit | DaVinci-Handle-Cache, Thread-Sensitivität |
| Auto-Gen-ID | `shot_id or _new_shot_id()` (Generierung, kein Fallback) |
| React-Key-Fallback | `key={item.id \|\| i}` (Framework-Vorgabe) |
| Schema-optionales Feld | `item.meta.get("storyboard_ref")` (dokumentiert optional) |
| Browser-Grenze | `<img onError>` |
| Externer Request-Body | `(body.get("x") or "").strip()` (Input von außen) |

### 2.3 Klassifikations-Selbstmacht verboten

Du darfst **nicht** eigenmächtig:
- Pragmatische Defaults einbauen weil „es sonst kaputt geht"
- „Übergangs-Fallbacks" mit „Backward-Compat"
- Magic-Strings erfinden weil „Aufrufer keine Session-ID hat"
- Stellen als „zulässig: externe Datengrenze" deklarieren ohne klare Schema-Spec
- Architektur-Regeln erfinden um Code-Duplikation zu rechtfertigen

**Bei Unsicherheit:** 🟡 markieren mit präziser Frage an Router.

---

## 3 Umbau-Regel

Bei Refactoring keine Brücken/Übergangs-Fallbacks die altes System parallel laufen halten. Hans toleriert Bugs während Umbauten. Sauberer Schnitt vor Parallelstruktur.

Warnsignal im Plan: „Übergangsweise...", „zur Sicherheit behalten wir...", „temporärer Fallback um...", „damit das alte System nicht bricht" → STOP, sauberen Schnitt planen.

Detail: `regeln/bei-skript-und-pruefer-bau/feedback_fallback_philosophie.md` (Umbau-Regel).

---

## 4 Verifikation vor Fertig-Meldung

### 4.1 Externe Werte cross-checken

Neue Konstanten, Modell-IDs, API-Pfade, Enum-Werte, neue Imports müssen aktiv verifiziert werden bevor als „gebaut" gemeldet:

- **Grep-Check:** Wort in allen `.py`/`.js`/`.yaml` suchen
- **Doku-Check:** Offizielle API-Doku oder config-Beispiel
- **Im Bericht belegen:** „Modell X geprüft gegen config.py:47 — gefunden" / „API-Pfad /api/foo gegen routes_foo.py:234 — existiert"
- **Nicht akzeptiert:** „Syntax OK, Imports OK" als einzige Verifikation

**Fremdbibliothek → abgerufene Doku, nicht erinnerte** (SYS-DOKUGRIFF-01, 2026-08-14). Berührt dein Auftrag die Oberfläche einer Fremdbibliothek (Import, Klassen-/Funktionsname, Schlüsselwort-Argument), ist der Doku-Beleg aus einer **abgerufenen** Quelle zu führen:

1. **Erste Wahl — Doku-Werkzeug `context7`** (im Repo hinterlegt: `.mcp.json` für Claude, `opencode.json` für OpenCode): Bibliothek auflösen, Doku holen. Das ist der „Doku-Check" aus dem Punkt oben, nur mit belegter Herkunft.
2. **Rückfall — das installierte Paket selbst, über die Kommandozeile**, z.B. `python3 -c "import inspect; from langgraph.graph import StateGraph; print(inspect.signature(StateGraph.__init__))"`. **Nicht über Read/Grep:** deren Zugriff endet an der Arbeitskopie, `site-packages` liegt außerhalb — fünf gemessene Läufe sind genau daran gestorben.

**Der Rückfall ist kein gleichrangiger Ersatz** (gemessen 1/3 gegen 3/3). Was er kann und was nicht, entscheidet die Frage:

| Deine Frage | Zulässiger Beleg |
|---|---|
| **„Gibt es diesen Namen, und wie heißt der Parameter?"** (Existenz + Signatur) | Punkt 1 **oder** Punkt 2 — die Paketquelle ist hier sogar härter als Doku, weil sie *unsere* Fassung zeigt |
| **„Wie baut man das richtig?"** (Benutzung, Zusammenspiel, Reihenfolge) | **Nur Punkt 1** — abgerufene Doku. Die Paketquelle belegt das **nicht** |

**Fällt das Doku-Werkzeug aus und die Frage ist eine Benutzungs-Frage:** eine andere **abgerufene** offizielle Quelle nehmen (Paket-eigene Doku/README im installierten Paket, offizielle Projektseite) und die Herkunft nennen — oder, wenn keine erreichbar ist, **🟡 nach Sektion 4.8 eskalieren statt fertig zu melden**. Ein Signatur-Beleg an der Stelle eines Benutzungs-Belegs ist kein Ausweg.

**Im Bericht steht die Herkunft des Belegs** („`context7`, LangGraph-Doku Stand 2026-08-10" / „`inspect.signature` gegen installiertes langgraph 1.2.9"). **„Aus dem Gedächtnis" ist kein Beleg.**

**In den Abruf gehen ausschließlich Bibliotheksname und Thema** — kein Repo-Inhalt, kein Code, keine Pfade, keine Zugangsdaten.

*Warum (Messung 2026-08-14, 15 Läufe, `glm-5.2` über `cli_adapter.py`): bei einer neueren Bibliotheks-Oberfläche lieferte das Gedächtnis 0/3, die Paketquelle 1/3, die abgerufene Doku 3/3. Die Fehlgriffe waren zweimal eine **frei erfundene Funktion** (`get_runtime_context`) und einmal ein echtes Schlüsselwort an der falschen Stelle (`compile(context_schema=…)`). Beleg: [BAUPLAN_SYS-DOKUGRIFF-01](../_archive/vorhaben/BAUPLAN_SYS-DOKUGRIFF-01.md) §B.4.*

### 4.2 Frontend-Backend-Konsistenz

Bei Endpoint-Erweiterung oder neuer API-Funktion beide Seiten dokumentieren:
- Payload-Format (GET/POST/FormData/JSON/Query) identisch
- Endpoint-Pfad Route = client.js-Call exakt
- Response-Schema = Frontend-Erwartungs-Shape
- Im Bericht: „Backend routes_X.py:89 POST FormData. Frontend client.X():234 sendet FormData ✓"

### 4.3 Pyflakes-Pflicht

Für jede neue/geänderte Python-Datei:
- `python3 -m pyflakes <datei>` ausführen, **echte Ausgabe zeigen** (kein „Pyflakes Clean"-Pauschal)
- `undefined name` = Blocker, sofort fixen
- Falls nicht installiert: `pip install pyflakes --break-system-packages`
- Subagents die auf eigene AST-Routinen ausweichen verstoßen gegen diese Sektion

### 4.4 Runtime-Smoke (verschärft 2026-04-24_c)

**Statischer Import reicht NICHT.** Module-Level-Imports zeigen nur Top-Level-Fehler. Dynamic imports innerhalb von Methoden (`def generate(): from config import X`), Scope-Fehler mit `global` über Modul-Grenzen, und erfundene Kwargs in Funktionsaufrufen werden erst bei tatsächlicher Ausführung sichtbar.

**Pflicht für neue Klassen/Methoden:**
1. Import-Smoke: `python3 -c "from modul import NeueKlasse"` — fängt Top-Level-Importfehler
2. **Instanziierung:** `python3 -c "from modul import NeueKlasse; inst = NeueKlasse(mock_args)"` — fängt `__init__`-Fehler
3. **Haupt-Methode ausführen:** `python3 -c "from modul import NeueKlasse; NeueKlasse(mock_args).run()"` (bzw. der Entry-Point der Klasse) — fängt dynamic-import-Pfade, globale Scope-Fehler, halluzinierte Kwargs
4. Mock-Inputs so bauen dass die Methode bis zur externen API-Grenze durchläuft (dort stoppen, nicht echt aufrufen)

**Bei freien Funktionen:** Dummy-Call mit Mock-Input statt nur Import.

**Bei FastAPI-Routes:** Import reicht, Body-Ausführung optional aber willkommen.

**Warum verschärft:** Am 2026-04-24_b (Welle A) sind drei Runtime-Crash-Bugs durchgekommen weil nur Import-Smoke gemacht wurde — nicht Instanziierung + Methoden-Call. Konkret: `_fal_waiting`-Scope-Fehler (fal_t2i.py `global` zeigt aufs eigene Modul, nicht auf provider_common.py), `DEFAULT_REASONING_MODEL from config` (in Methoden-Body dynamisch importiert, Top-Level-Import zeigt das nicht), halluzinierte `uploaded`/`config`/`client`-Kwargs in MultiroomPipeline-Dispatch. Alle drei hätte ein Methoden-Call mit Mock-Input sofort gefangen.

**Wenn Mock-Call nicht möglich** (Stark-Coupling zu Session-State, externe Resource ohne Mock): **🟡 Eskalation an Router**, nicht „Runtime-Test übersprungen" stillschweigend im Bericht. Router entscheidet ob Smoke-Test-Harness gebaut wird oder Audit-Runde den Check übernimmt.

- API-Grenze respektieren: nicht bis zu Gemini/Claude/fal laufen, vor externem Call stoppen

### 4.5 Post-Write-Validation

Nach jedem Edit/Write auf Projekt-Datei:

```python
from utils import validate_code_write
result = validate_code_write(path)
print(result)  # wörtlich in den Bericht
```

- Bei `result["null_bytes"] > 0`: nicht selbst mit Edits reparieren. `repair_trailing_null_bytes(path)` aufrufen, Ergebnis wörtlich zitieren. Bei RuntimeError: **STOP, Router-Eskalation**.
- Bei `result["ast_parse"] == False` (.py): **STOP, Router-Eskalation** — keine Auto-Reparatur.

### 4.6 Schema-Reading vor Schnittstellen-Fix

Bei Fix an Schnittstelle (Tool-Schema, API-Endpoint, Funktions-Signatur, Datei-Format-Konvention, Key-Schema in JSON/YAML) **zuerst formale Spec lesen**, bevor Annahmen getroffen werden.

**Was zählt:** `regie_tools_schema.py`, Tool-Schema-Eintrag (`description`-Feld), Pydantic-Modelle/dataclasses/TypedDict, `temp_reports/*_schema_*.md`, API-Doku des Drittsystems, bestehende Konsumenten-Stelle.

**Was NICHT zählt:** eigene Smoke-Tests mit ausgedachten Keys, Test-Daten aus `tests/`, Erinnerung „so war das immer", alte Code-Snippets.

**Im Bericht belegen:** „Spec gelesen: `regie_tools_schema.py:554` — `build_shot_sheet`-Tool definiert Keys als `face/<persp>` (Slash-Konvention)." Nicht: „Smoke-Test mit `face_front` durchgelaufen."

### 4.7 Behauptungen belegen

- „Konstante X angelegt" → Datei:Zeile zitieren
- „Funktion Y erweitert um Parameter Z" → neue Signatur zeigen
- „Alt-Pfad entfernt" → Grep-Check im Bericht

### 4.8 Bei Zweifel: 🟡 Eskalation

Wenn externer Name/ID/Pfad nicht verifizierbar ist:
- Nicht erfinden oder raten
- Eskalieren mit konkreter Frage: „Modell-Name `foo-3.2` kann ich nicht finden — soll das `foo-3.1` sein oder neu hinzufügen?"

### 4.9 Tests bauen

**Tests bauen:** `regeln/bei-skript-und-pruefer-bau/regel_testbau_harte_regeln_h1_h7_2026-11-15_ticket-1978.md` — Regeln H1-H8 (Prozess-Abschuss, feste Wartezeit, Zufall im Assert, Prozess-Zustand, Wegwerf-Orte, Fremdprogramme, Prozess-Identität, nicht überspringen oder löschen, damit etwas grün wird); H5 (Hauptordner) und H8 ohne Ausnahme, H1-H4, H6, H7 und die übrigen Teile von H5 im Regelfall mit einer Zeile Begründung im Test abweichbar; Vorgaben V1-V8 mit einer Zeile Begründung im Test abweichbar; schwere Tests tragen `pytest.mark.schwer`; vor dem Bericht `pytest <datei> --durations=10` ansehen.

Lokal laufen nur die Testdateien Deiner Änderung (`python scripts/testgate_klassen.py diff-auswahl --basis origin/main --ausgabe <datei>`, dann `pytest @<datei>`); kein `-n` (Ausnahme: die Probe einer neuen Testdatei nach V5), kein Lauf über ganz `tests/`; die volle Reihe läuft in der CI am PR. Ein Lauf mit `-n` oder über 20 Dateien wartet am Tor.

---

## 5 Lösch-Operationen

Wenn `rm` mit „Operation not permitted" scheitert (auch bei rwx-Permissions): SOFORT `mcp__cowork__allow_cowork_file_delete` mit dem Pfad aufrufen. Nicht auf Stub-Krücken ausweichen, nicht behaupten die Datei sei nicht löschbar.

Detail: `regeln/bei-auditor-lauf-pruefung/feedback_audit_pflicht_nicht_umgehen.md` (früher Chronik-Abschnitt 8.4).

---

## 6 Eskalations-Format

Wenn du eine 🟡-Stelle findest die du nicht selbst entscheiden kannst:

```
🟡 Eskalation an Router:
- Datei:Zeile
- Pattern: <exakter Code>
- Kontext: <was macht der Code, woher kommt das Feld>
- Frage: <präzise Frage die Router/Hans entscheiden muss>
- Vorschlag-A / Vorschlag-B / unklar
```

**Nicht selbst lösen.** Lieber kurzer Bericht mit Eskalation als nachträgliche Korrektur-Runde.

---

## 7 Verweise

- `regeln/bei-skript-und-pruefer-bau/feedback_fallback_philosophie.md` — Fallback- und Umbau-Regel mit Begründung; Datei-Persistierung und weitere Hintergründe: frühere Chronik (`regeln/_archive/STRATEGIE_HINWEISE_ARCHIV.md`)
- `_archive/plan/temp_reports/fallback_sweep_schema_2026-04-22.md` — Pattern-Detail-Katalog
- `_archive/plan/temp_reports/reasoning_routing_schema_2026-04-22.md` Kapitel 11b — Resolver-Pattern
- Audit-Tor `WFB-AUDIT-02` (`scripts/gegencheck.py --pruef-art audit`) — prüft nach dem Bau; Einbettung, Ersatzwerte, Querschnitt und Erreichbarkeit fragt dort der Block `PROMPT_AUDIT_EINBETTUNG`

---

## 8 Bindung

Dieser Reminder ist **bindend** für jeden Subagent-Auftrag. Nach dem Bau prüft das Audit-Tor `WFB-AUDIT-02`. Bei Unsicherheit: 🟡 melden, nicht selbst entscheiden.

---

## Ausgelagerte Disziplin (SYS-07 2026-06-11)

Dieser Reminder trägt die **bau-aktiven** Verhaltensregeln. Folgende Disziplin lebt an dediziertem Ort und ist nicht mehr hier dupliziert:

- **Bericht-Hygiene + Bericht-Größen-Limit** (früher Sektion 7) → `regeln/bevor-ein-subagent-gebrieft-wird/regel_brief_bau_ablauf_bericht_2026-11-15_ticket-1978.md` (Brief-Format); Volltext `feedback_brief_kompaktheit.md`, `feedback_effizienz_disziplin.md`.
- **Modell-Wahl pro Welle** (früher 7c) → `feedback_modell_mix.md` + `ks-models-reference` + Papier-Hintergrund-Regel `regeln/bei-modell-runner-und-pruefer-wahl/feedback_papier_hintergrund_kleine_modelle_2026-10-10.md`.
- **Tool-Cycle-/Kosten-Hebel-Disziplin** (früher 7d) → Volltext `feedback_tool_cycle_disziplin.md`. **Als aktiver Briefing-Bestandteil offen → SYS-05-Folgepunkt** (Kosten-Disziplin ins aktive Sub-Briefing zurückholen, falls Empirie es rechtfertigt).

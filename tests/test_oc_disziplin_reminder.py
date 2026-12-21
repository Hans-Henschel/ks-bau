# -*- coding: utf-8 -*-
"""Tests für W-NEU-OC-REMINDER — OpenCode Pro-Turn-Disziplin-Reminder.

Deckt die vier härtesten Auflagen ab:
  1. Plugin ist INERT — keine import/require/fs/child_process/Netz/Shell-Aufrufe.
  2. Titel-Gleichheit — titel.txt == Backup == Plugin-Inline (dieselbe portable
     Extraktion wie der Drift-Test in papier_check).
  3. Set-Erkennung — Nachbildung des Pfad-Praedikats; die Vorgaenger-Zeile selbst ist seit
     W-ABBAU-4B (#1003) entfallen, kein Ordner bekommt sie mehr.
  4. Sentinel-Idempotenz — ein system[]-Array mit vorhandenem Sentinel bekommt keinen
     zweiten Reminder.

Pfad-Prädikat + Idempotenz werden in Python nachgebildet (die JS-Logik ist bewusst
trivial: Komponenten-Grenze + casefold + Sentinel-Substring), damit der Test ohne
Node-Runtime läuft. Zusätzlich verifiziert ein Node-Smoke (falls node vorhanden), dass
die Factory tatsächlich lädt.
"""

import os
import re
from pathlib import Path
import shutil
import subprocess
import sys

import pytest
from _ort_hilfe import wurzeln as _ort_wurzeln

HERE = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.normpath(os.path.join(HERE, ".."))
SCRIPTS = os.path.join(REPO_ROOT, "scripts")

TITEL_QUELLE = os.path.join(REPO_ROOT, "regeln", "disziplin_kern_titel.txt")
HOOK_BACKUP = os.path.join(os.path.normpath(_ort_wurzeln.papier_basis()), _ort_wurzeln.REL_VORHABEN,
                           "_hook_backup", "disziplin_hook_ks.sh")
OC_PLUGIN = os.path.join(REPO_ROOT, ".opencode", "plugins", "ks_disziplin_reminder", "index.js")
OC_PIN = os.path.join(REPO_ROOT, ".opencode", "plugins", "PIN")

# Portable Titel-Extraktion aus papier_check wiederverwenden (Ein-Werkzeug-Prinzip).
sys.path.insert(0, SCRIPTS)
from papier_check import extract_disziplin_titel, pruefe_titel_struktur  # noqa: E402
from papier_check import DISZIPLIN_TITEL_ERWARTET as ERW  # noqa: E402
from _ort_hilfe import PROBE_DACH, PROBE_HAUPT  # noqa: E402
from start_hilfe import verborgen_kwargs  # noqa: E402

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="startet echte Kindprozesse (git bzw. Python-CLI gegen Fixture-Repos); die Datei wurde in W-ABBAU-4B nur wegen geloeschter Alt-Module angefasst, ein Umbau auf In-Prozess-Laeufe gehoert nicht zu dieser Welle",
    zustaendig="SYS-SCHLANK-01",
)
# ERW = die eine Quelle der Titel-Anzahl (papier_check). Die Tests haengen an
# der Konstante statt an einer festen 8 — sonst kostet jeder neue Disziplin-Titel
# eine Test-Reparatur an sieben Stellen (W-PANEL-AUSGLIEDERUNG-1: 8 -> 9).

PAPIER_DOC_CHECK = os.path.join(SCRIPTS, "papier_check.py")


def _read(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


# ---------------------------------------------------------------------------
# 1. INERT
# ---------------------------------------------------------------------------
# Verbotene CODE-Konstrukte. Geprüft wird der Code OHNE Strings/Template-Literale/
# Kommentare — die 8 Titel enthalten „codex exec" als DATEN, der Kopf-Kommentar nennt
# „import/require/fs" als Prosa; beides ist kein Code und darf nicht fehlschlagen.
INERT_VERBOTEN = [
    r"\bimport\b",
    r"\brequire\b",
    r"\bfrom\b",             # ES-Modul-Import
    r"\bfs\b",
    r"child_process",
    r"\bexec\b",
    r"\bspawn\b",
    r"\bprocess\b",
    r"\bfetch\b",
    r"XMLHttpRequest",
    r"WebSocket",
    r"\beval\b",
    r"console\.",
    r"__dirname",
    r"__filename",
]


def _strip_js_noncode(src):
    """Entfernt Block-/Zeilen-Kommentare, Template-Literale und Quote-Strings, sodass nur
    ausführbarer Code übrig bleibt. Reihenfolge: Kommentare zuerst (enthalten Prosa mit
    'import'/'fs'), dann Strings/Templates (enthalten Titel-Text mit 'codex exec')."""
    src = re.sub(r"/\*.*?\*/", " ", src, flags=re.DOTALL)   # Block-Kommentare
    src = re.sub(r"//[^\n]*", " ", src)                      # Zeilen-Kommentare
    src = re.sub(r"`(?:\\.|[^`\\])*`", " ", src, flags=re.DOTALL)  # Template-Literale
    src = re.sub(r'"(?:\\.|[^"\\])*"', " ", src)             # doppelte Quotes
    src = re.sub(r"'(?:\\.|[^'\\])*'", " ", src)             # einfache Quotes
    return src


def test_plugin_ist_inert():
    code = _strip_js_noncode(_read(OC_PLUGIN))
    treffer = []
    for pat in INERT_VERBOTEN:
        for m in re.finditer(pat, code):
            treffer.append((pat, m.group(0)))
    assert not treffer, f"Plugin nicht inert — verbotene Code-Konstrukte: {treffer}"


def test_spec_verbotene_tokens_nicht_als_code():
    # Die vom Spec ausdrücklich genannten vier Tokens dürfen nicht als Code vorkommen.
    code = _strip_js_noncode(_read(OC_PLUGIN))
    for tok in ("import", "require", "fs", "child_process"):
        assert not re.search(r"\b" + re.escape(tok) + r"\b", code), \
            f"Spec-verbotenes Token als Code gefunden: {tok}"


def test_plugin_hat_erwartete_form():
    src = _read(OC_PLUGIN)
    assert 'export default { id: "ks-disziplin-reminder"' in src
    assert 'ctx.session.hook("context"' in src
    assert "try" in src and "catch" in src, "Handler muss try/catch (fail-open) haben"


# ---------------------------------------------------------------------------
# 2. TITEL-GLEICHHEIT
# ---------------------------------------------------------------------------


# Pointer-Grenze: kein Reaktivierungs-Titel darf laenger sein als 400 Zeichen — der
# Reminder ist ein POINTER, kein Regelwerk.
#
# Quelle der Zahl: gemessen 2026-08-04 (W-REMINDER-POINTER-1). Vor dem Kuerzen war
# Titel 8 = 1309 Zeichen und Titel 11 = 542 bei 3374 Gesamt — zwei von elf Punkten
# trugen 55 % des ganzen Reminders. Und genau der laengste Titel war der EINZIGE, der
# je gedriftet ist (Punkt 8: Fassung im Live-Hook != Fassung in der Titel-Quelle):
# je mehr Substanz doppelt gepflegt werden muss, desto wahrscheinlicher laeuft sie
# auseinander. Die 400 sind kein Naturgesetz, sondern ein Deckel mit Luft — die
# laengsten Titel lagen damals bei 273 (Punkt 9) und 236 (Punkt 2); seit W-SELBSTLAUF-1
# (2026-10-08) traegt Punkt 2 394 Zeichen — knapp unter dem Deckel.
#
# Wer diesen Test rot sieht, hat einen Titel zum Regelwerk wachsen lassen. Richtige
# Reaktion: die Substanz in AGENTS.md schreiben und hier nur den Zeiger
# stehen lassen — NICHT die Grenze hochsetzen.
DISZIPLIN_TITEL_MAX_ZEICHEN = 400


# ---------------------------------------------------------------------------
# 2b. DER HOOK, DER TATSAECHLICH LAEUFT (W-HOOK-LIVE-WACHE-1, 2026-08-04)
# ---------------------------------------------------------------------------
# Befund, der diesen Test ausgeloest hat: die drei oben bewachten Traeger sind ALLE
# Kopien. Der Hook, den Claude Code bei jedem Prompt wirklich ausfuehrt (er LAEUFT bei
# jeder Nutzer-Eingabe und bei jedem Ereignis; den Regel-Block spielt er seit
# W-LADELAST-6 E1 nur noch nach Nutzer-Eingabe ein, nach Fertig-Meldung und
# Helfer-Ruecklauf nicht mehr — tests/test_disziplin_hook_bedingung.py), steht in
# ~/.claude/settings.json unter UserPromptSubmit und liegt AUSSERHALB des Repos — die
# Repo-Datei heisst im Namen schon "_hook_backup". Gemessen 2026-08-04: Live-Titel 8
# hatte 1001 Zeichen gegen 391 im Repo und trug weder die Kuerzung (W-REMINDER-POINTER-1)
# noch die Streichung des Such-Verbots (W-PRUEFER-SUCHE-1) — er sagte weiterhin
# woertlich "kein Repo-Crawl". Der Drift-Test meldete derweil gruen, fuer drei Kopien,
# von denen keine laeuft.
#
# NICHT-MESSBAR IST NIE GRUEN: Findet sich eine settings.json mit einem
# disziplin-Hook, MUSS die Datei existieren und wortgleich sein — sonst rot. Nur wenn
# gar keine settings.json / gar kein solcher Hook konfiguriert ist (fremde Maschine,
# CI), wird uebersprungen, und zwar mit sichtbarem Grund.


def _live_hook_pfade():
    """Aus den settings.json die tatsaechlich konfigurierten Disziplin-Hook-Pfade lesen.

    Liest AUSSCHLIESSLICH die Hook-Kommandozeilen — nie Umgebungs-/Schluesselwerte,
    und gibt nie Dateiinhalt aus (P0 Geheimnis-Schutz).
    """
    import json

    kandidaten = [os.path.join(os.path.expanduser("~"), ".claude", "settings.json"),  # benutzerpfad-ok: lazy Helfer nur fuer nur_lokal-Test
                  os.path.join(REPO_ROOT, ".claude", "settings.json")]
    pfade = []
    for cfg in kandidaten:
        if not os.path.isfile(cfg):
            continue
        try:
            with open(cfg, encoding="utf-8-sig") as f:
                daten = json.load(f)
        except Exception:
            continue
        for gruppe in (daten.get("hooks") or {}).get("UserPromptSubmit") or []:
            for haken in (gruppe or {}).get("hooks") or []:
                cmd = str((haken or {}).get("command") or "")
                if "disziplin_hook_ks" not in cmd:
                    continue
                # Pfad aus der Kommandozeile schneiden: letztes Token, das auf .sh endet.
                for tok in cmd.replace('"', " ").replace("'", " ").split():
                    if tok.endswith(".sh") and "disziplin_hook_ks" in tok:
                        pfade.append((cfg, os.path.normpath(os.path.expanduser(tok))))  # benutzerpfad-ok: lazy Helfer nur fuer nur_lokal-Test
    return pfade


@pytest.mark.nur_lokal("Live-Hook-Konfiguration des Benutzerkontos")
def test_live_hook_ist_wortgleich_zur_titel_quelle():
    pfade = _live_hook_pfade()
    if not pfade:
        pytest.skip("bewusst: kein Disziplin-Hook in einer settings.json konfiguriert "
                    "(fremde Maschine/CI) — hier gibt es nichts zu bewachen")
    soll = extract_disziplin_titel(_read(TITEL_QUELLE))
    for cfg, pfad in pfade:
        assert os.path.isfile(pfad), (
            f"{cfg} konfiguriert den Hook {pfad}, die Datei existiert aber nicht — "
            f"ein Hook, der ins Leere zeigt, ist kein gruener Zustand")
        ist = extract_disziplin_titel(_read(pfad), is_shell=True)  # wie papier_check.py:2939
        assert ist == soll, (
            f"LIVE-DRIFT: {pfad} (laeuft bei jedem Prompt; Regel-Block seit "
            f"W-LADELAST-6 E1 nur nach Nutzer-Eingabe) weicht von der "
            f"Titel-Quelle regeln/disziplin_kern_titel.txt ab. Die Repo-Kopien koennen "
            f"dabei untereinander gruen sein — sie laufen nur nicht. Fix: die "
            f"Repo-Fassung ueber die Live-Datei kopieren, nicht umgekehrt.")


# ---------------------------------------------------------------------------
# 4. SENTINEL-IDEMPOTENZ — Konzept nachgebildet (JS-Logik: Substring-Suche im Array)
# ---------------------------------------------------------------------------
SENTINEL = "KS-DISZIPLIN-REMINDER v1"


def _append_reminder(system, block):
    """Nachbildung des Handler-Kerns (Fix 4): nur anhängen, wenn ein Element MIT dem
    Sentinel BEGINNT (startswith), nicht bei bloßer Teilstring-Erwähnung."""
    if not isinstance(system, list):
        return system
    for el in system:
        if isinstance(el, str) and el.startswith(SENTINEL):
            return system  # idempotent — kein Doppel
    system.append(block)
    return system


def test_sentinel_idempotenz():
    block = SENTINEL + "\n1. ALPHA — x."
    system = ["du bist ein assistent"]
    _append_reminder(system, block)
    assert sum(1 for s in system if s.startswith(SENTINEL)) == 1
    # zweiter Zug / mehrfaches Feuern → weiterhin genau EIN Sentinel-Element
    _append_reminder(system, block)
    _append_reminder(system, block)
    assert sum(1 for s in system if s.startswith(SENTINEL)) == 1, "Sentinel doppelt angehängt"


def test_sentinel_fremd_erwaehnung_haengt_trotzdem_an():
    """Fix 4: ein FREMDES system[]-Element, das den Sentinel nur ERWÄHNT (nicht damit
    beginnt), darf den Reminder NICHT unterdrücken."""
    block = SENTINEL + "\n1. ALPHA — x."
    # Fremd-Element erwähnt den Sentinel mitten im Text (z.B. Doku/Prosa).
    system = ["Hinweis: der Block " + SENTINEL + " wird spaeter angehaengt."]
    _append_reminder(system, block)
    assert sum(1 for s in system if s.startswith(SENTINEL)) == 1, \
        "Reminder wurde durch bloße Fremd-Erwähnung des Sentinels unterdrückt (Fix 4)"
    assert len(system) == 2, "Fremd-Element + Reminder erwartet"


def test_plugin_nutzt_sentinel_und_idempotenz():
    src = _read(OC_PLUGIN)
    assert SENTINEL in src, "Sentinel-String fehlt im Plugin"
    # Fix 4: Der Idempotenz-Guard prüft den Sentinel als PRÄFIX (startsWith), nicht als
    # beliebigen Teilstring — eine bloße Fremd-Erwähnung darf den Reminder nicht killen.
    assert "startsWith(KS_SENTINEL)" in src, \
        "Idempotenz-Guard muss startsWith(KS_SENTINEL) nutzen (Fix 4)"
    assert "indexOf(KS_SENTINEL)" not in src, \
        "Substring-Guard (indexOf) ist die Fremd-Erwähnungs-Falle — muss weg (Fix 4)"
    assert "output.system.push" in src, "Plugin hängt Reminder nicht an output.system an"


# ---------------------------------------------------------------------------
# PIN — gepinnte Version vorhanden + plausibel
# ---------------------------------------------------------------------------
def test_pin_datei():
    lines = [ln.strip() for ln in _read(OC_PIN).splitlines()
             if ln.strip() and not ln.strip().startswith("#")]
    assert lines, "PIN enthält keine Versionszeile"
    assert re.match(r"^\d+\.\d+\.\d+$", lines[0]), f"PIN-Version unplausibel: {lines[0]!r}"


# ---------------------------------------------------------------------------
# Node-Smoke (optional): Factory lädt und liefert den Hook-Key.
# ---------------------------------------------------------------------------
@pytest.mark.skipif(shutil.which("node") is None, reason="node nicht im PATH")
def test_node_factory_laedt_und_liefert_hook(tmp_path):
    driver = tmp_path / "driver.mjs"
    plugin_url = os.path.join(HERE, 'oc_disziplin_fixture.mjs').replace('\\', '/')
    driver.write_text(
        "import { KsDisziplinReminder } from 'file:///" + plugin_url + "';\n"
        "const hooks = await KsDisziplinReminder({ directory: '" + PROBE_DACH + "/1009', "
        "worktree: '" + PROBE_DACH + "/1009' });\n"
        "const fn = hooks['experimental.chat.system.transform'];\n"
        "if (typeof fn !== 'function') { console.log('NO_HOOK'); process.exit(1); }\n"
        "const out = { system: ['base'] };\n"
        "await fn({}, out);\n"
        "await fn({}, out);\n"  # zweiter Aufruf → Idempotenz
        "const n = out.system.filter(s => s.includes('KS-DISZIPLIN-REMINDER v1')).length;\n"
        "console.log(JSON.stringify({ n, len: out.system.length }));\n",
        encoding="utf-8")
    r = subprocess.run(["node", str(driver)], capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, f"node-Smoke fehlgeschlagen: {r.stderr}"
    import json
    data = json.loads(r.stdout.strip().splitlines()[-1])
    assert data["n"] == 1, f"Sentinel nicht idempotent: {data}"


@pytest.mark.skipif(shutil.which("node") is None, reason="node nicht im PATH")
def test_node_factory_hauptordner_traegt_reminder(tmp_path):
    driver = tmp_path / "driver_main.mjs"
    plugin_url = os.path.join(HERE, 'oc_disziplin_fixture.mjs').replace('\\', '/')
    driver.write_text(
        "import { KsDisziplinReminder } from 'file:///" + plugin_url + "';\n"
        "const hooks = await KsDisziplinReminder({ directory: '" + PROBE_HAUPT + "', "
        "worktree: '" + PROBE_HAUPT + "' });\n"
        "const fn = hooks['experimental.chat.system.transform'];\n"
        "const out = { system: ['base'] };\n"
        "await fn({}, out);\n"
        "const sentinel = out.system.some(s => s.includes('KS-DISZIPLIN-REMINDER v1'));\n"
        "console.log(JSON.stringify({ sentinel }));\n",
        encoding="utf-8")
    r = subprocess.run(["node", str(driver)], capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, f"node-Smoke fehlgeschlagen: {r.stderr}"
    import json
    data = json.loads(r.stdout.strip().splitlines()[-1])
    assert data["sentinel"] is True, "Reminder fehlt im Hauptordner"


# ---------------------------------------------------------------------------
# FIX 1 — Factory fail-open: destrukturiert defensiv, wirft nie
# ---------------------------------------------------------------------------
def test_plugin_factory_destrukturiert_defensiv():
    """Statisch: die Factory nimmt EIN Argument und destrukturiert es nicht im
    Parameter-Kopf (der würde bei undefined/null werfen)."""
    src = _read(OC_PLUGIN)
    assert "async setup(ctx)" in src, \
        "Factory muss ein einzelnes ctx-Argument nehmen (Param-Destructuring wirft, Fix 1)"
    # Kein Parameter-Destructuring mehr im Factory-Kopf.
    assert "KsDisziplinReminder = async ({" not in src, \
        "Param-Destructuring im Factory-Kopf wirft bei undefined/null (Fix 1)"


@pytest.mark.skipif(shutil.which("node") is None, reason="node nicht im PATH")
def test_node_factory_wirft_nicht_bei_undefined_null(tmp_path):
    """Production setup fails open without a host; valid V2 ctx registers a working hook.

    No V1 fixture: it normalized invalid ctx before production could see it.
    """
    driver = tmp_path / "driver_nullctx.mjs"
    plugin_url = Path(OC_PLUGIN).resolve().as_uri()
    driver.write_text(
        "import plugin from " + repr(plugin_url) + ";\n"
        "for (const ctx of [undefined, null]) await plugin.setup(ctx);\n"
        "let hook;\n"
        "await plugin.setup({session:{hook(name, fn){\n"
        "  if(name !== 'context') throw Error('wrong hook'); hook=fn;\n"
        "}}});\n"
        "if(typeof hook !== 'function') throw Error('no production hook');\n"
        "const event={system:[]}; await hook(event);\n"
        "console.log(JSON.stringify(event));\n",
        encoding="utf-8")
    r = subprocess.run(["node", str(driver)], capture_output=True, text=True, timeout=60,
                       stdin=subprocess.DEVNULL, **verborgen_kwargs())
    assert r.returncode == 0, f"Production setup failed: {r.stderr}"
    import json
    data = json.loads(r.stdout.strip().splitlines()[-1])
    assert len(data["system"]) == 1
    assert data["system"][0]["text"].startswith("KS-DISZIPLIN-REMINDER v1")


@pytest.mark.skipif(shutil.which("node") is None, reason="node nicht im PATH")
def test_node_factory_wirft_nicht_bei_werfendem_ctx_getter(tmp_path):
    """Drive actual V2 ctx.session and event.system getters, not a fixture's ctx.

    V2 never reads directory/worktree here; throwing only those would be vacuous.
    """
    driver = tmp_path / "driver_throwctx.mjs"
    plugin_url = Path(OC_PLUGIN).resolve().as_uri()
    driver.write_text(
        "import plugin from " + repr(plugin_url) + ";\n"
        "let ctxReads=0, eventReads=0, hook;\n"
        "const ctx={get session(){ctxReads++; throw Error('boom-session');}};\n"
        "await plugin.setup(ctx);\n"
        "await plugin.setup({session:{hook(name, fn){\n"
        "  if(name !== 'context') throw Error('wrong hook'); hook=fn;\n"
        "}}});\n"
        "if(typeof hook !== 'function') throw Error('no production hook');\n"
        "await hook({get system(){eventReads++; throw Error('boom-system');}});\n"
        "const event={system:[]}; await hook(event);\n"
        "console.log(JSON.stringify({ctxReads,eventReads,event}));\n",
        encoding="utf-8")
    r = subprocess.run(["node", str(driver)], capture_output=True, text=True, timeout=60,
                       stdin=subprocess.DEVNULL, **verborgen_kwargs())
    assert r.returncode == 0, f"Production setup/handler failed: {r.stderr}"
    import json
    data = json.loads(r.stdout.strip().splitlines()[-1])
    assert data["ctxReads"] == 1
    assert data["eventReads"] == 1
    assert len(data["event"]["system"]) == 1
    assert data["event"]["system"][0]["text"].startswith("KS-DISZIPLIN-REMINDER v1")


@pytest.mark.skipif(shutil.which("node") is None, reason="node nicht im PATH")
def test_node_fremd_erwaehnung_haengt_reminder_an(tmp_path):
    """Fix 4 (Laufzeit): ein Fremd-Element, das den Sentinel nur erwähnt, unterdrückt den
    Reminder NICHT — er wird zusätzlich angehängt."""
    driver = tmp_path / "driver_fremd.mjs"
    plugin_url = os.path.join(HERE, 'oc_disziplin_fixture.mjs').replace('\\', '/')
    driver.write_text(
        "import { KsDisziplinReminder } from 'file:///" + plugin_url + "';\n"
        "const hooks = await KsDisziplinReminder({ directory: '" + PROBE_HAUPT + "', "
        "worktree: '" + PROBE_HAUPT + "' });\n"
        "const fn = hooks['experimental.chat.system.transform'];\n"
        "const out = { system: ['siehe Block KS-DISZIPLIN-REMINDER v1 weiter unten'] };\n"
        "await fn({}, out);\n"
        "const startsWith = out.system.filter(s => "
        "s.startsWith('KS-DISZIPLIN-REMINDER v1')).length;\n"
        "console.log(JSON.stringify({ startsWith, len: out.system.length }));\n",
        encoding="utf-8")
    r = subprocess.run(["node", str(driver)], capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, f"node-Smoke fehlgeschlagen: {r.stderr}"
    import json
    data = json.loads(r.stdout.strip().splitlines()[-1])
    assert data["startsWith"] == 1, f"Reminder durch Fremd-Erwähnung unterdrückt: {data}"
    assert data["len"] == 2, f"Fremd-Element + Reminder erwartet: {data}"


# ---------------------------------------------------------------------------
# FIX 3 — Check-E-Struktur: genau 8 Titel, lückenlos 1..8
# ---------------------------------------------------------------------------
def test_fix3_struktur_acht_titel_ok():
    voll = [f"{i}. T{i} — x." for i in range(1, ERW + 1)]
    assert pruefe_titel_struktur("x", voll) == []


def test_fix3_struktur_sieben_titel_rot():
    """Ein Träger mit 7 Titeln muss ein Befund erzeugen (Check E rot → exit 2)."""
    zu_wenig = [f"{i}. T{i} — x." for i in range(1, ERW)]
    befunde = pruefe_titel_struktur("plugin.js", zu_wenig)
    assert befunde, f"{ERW - 1} Titel müssen Check E rot machen (Fix 3)"
    assert any(str(ERW) in f["detail"] for f in befunde)


def test_fix3_struktur_luecke_rot():
    mit_luecke = ([f"{i}. T{i} — x." for i in range(1, ERW)]
                  + [f"{ERW + 1}. T{ERW + 1} — x."])
    assert pruefe_titel_struktur("x", mit_luecke), \
        "8 Titel mit Nummern-Lücke (1..7,9) müssen Check E rot machen (Fix 3)"


# ---------------------------------------------------------------------------
# FIX 5 — nummerierte Kommentar-/Doku-Zeile zählt nicht als Extra-Titel
# ---------------------------------------------------------------------------
def test_fix5_nummerierte_kommentarzeile_kein_extra_titel():
    # `#`- und `//`-Kommentarzeilen mit Nummer dürfen die Titel-Zählung nicht aufblähen.
    text = ("# 9. NUR EIN KOMMENTAR — ignorieren.\n"
            "//  7. AUCH KOMMENTAR — ignorieren.\n"
            "1. A — echt.\n"
            "2. B — echt.")
    assert extract_disziplin_titel(text) == ["1. A — echt.", "2. B — echt."]


def test_fix5_kommentarzeile_blaeht_traeger_nicht_auf():
    """Regression: eine nummerierte Kommentarzeile vor dem echten Block hält die Zählung
    bei genau ERW (Zusammenspiel Fix 3 + Fix 5)."""
    voll_block = "\n".join(f"{i}. T{i} — x." for i in range(1, ERW + 1))
    mit_kommentar = "//  3. FALSCHER TITEL IM KOMMENTAR.\n" + voll_block
    titel = extract_disziplin_titel(mit_kommentar)
    assert pruefe_titel_struktur("x", titel) == [], \
        "Kommentarzeile hat die 8-Titel-Struktur verfälscht (Fix 5)"


def test_fix5_mehrzeiliger_blockkommentar_vor_titeln():
    """Fix 5 (Erweiterung): ein mehrzeiliger `/* 1. x \\n 2. y */`-Block VOR den echten 8
    Titeln → Extraktion liefert genau die 8, nicht 10. Die Innen-Zeile `2. y */` ohne
    `*`-Präfix darf NICHT als Extra-Titel zählen."""
    block = ("/* 1. FALSCH IM BLOCK — ignorieren.\n"
             "2. AUCH FALSCH — noch im Block. */\n"
             + "\n".join(f"{i}. T{i} — echt." for i in range(1, ERW + 1)))
    titel = extract_disziplin_titel(block)
    assert len(titel) == ERW, f"erwartet genau {ERW} echte Titel, bekam {len(titel)}: {titel}"
    assert pruefe_titel_struktur("x", titel) == [], \
        "mehrzeiliger Blockkommentar hat die 8-Titel-Struktur verfälscht (Fix 5)"


def test_fix5_single_line_blockkommentar_bleibt_kommentar():
    """Gegenprobe: ein single-line `/* … */` bleibt eine übersprungene Kommentarzeile —
    es setzt KEINEN Block-Zustand, der die folgenden echten Titel schlucken würde."""
    text = "/* 3. NUR EIN KOMMENTAR — ignorieren. */\n1. A — echt.\n2. B — echt."
    assert extract_disziplin_titel(text) == ["1. A — echt.", "2. B — echt."]


# ---------------------------------------------------------------------------
# FIX 2 — --disziplin-drift darf --gate/--gate-main nicht still übergehen
# ---------------------------------------------------------------------------
def _run_papier_check(*flags):
    # utf-8/replace: die Drift-Ausgabe trägt Emoji/Umlaute; Windows-Default (cp1252)
    # würde beim Dekodieren des Subprozess-Stdouts scheitern.
    return subprocess.run([sys.executable, PAPIER_DOC_CHECK, *flags],
                          capture_output=True, text=True, timeout=120,
                          encoding="utf-8", errors="replace")


def test_fix2_gate_plus_drift_nicht_still_uebersprungen():
    """--gate + --disziplin-drift kombiniert → NICHT still das Doc-Tor überspringen.
    Erwartung: nonzero Exit + klare Fehlermeldung (Flags nicht kombinierbar)."""
    r = _run_papier_check("--gate", "--disziplin-drift", "--no-opencode")
    assert r.returncode != 0, "kombinierte Flags dürfen nicht still (exit 0) durchlaufen"
    assert "kombinierbar" in (r.stderr + r.stdout).lower(), \
        f"keine klare Unvereinbarkeits-Meldung: {r.stderr!r} / {r.stdout!r}"


def test_fix2_gate_main_plus_drift_nicht_still_uebersprungen():
    r = _run_papier_check("--gate-main", "--disziplin-drift", "--no-opencode")
    assert r.returncode != 0, "kombinierte Flags (gate-main) dürfen nicht still durchlaufen"
    assert "kombinierbar" in (r.stderr + r.stdout).lower()


def test_fix2_drift_allein_laeuft(tmp_path):
    """Gegenprobe: --disziplin-drift allein (ohne Gate) läuft weiterhin normal."""
    r = _run_papier_check("--disziplin-drift", "--no-opencode")
    # exit 0 (grün) oder 2 (echte Drift) sind beide gültig — NICHT der Usage-Fehler.
    assert r.returncode in (0, 2), f"Drift-Solo unerwartet: rc={r.returncode} {r.stderr!r}"
    assert "kombinierbar" not in (r.stderr + r.stdout).lower()


if __name__ == "__main__":
    sys.exit(pytest.main([__file__, "-v"]))

# W-ABBAU-11 (#1009): Tests dieser Datei abgemeldet, Grund in der Commit-Zeile `Test-entfernt:`.

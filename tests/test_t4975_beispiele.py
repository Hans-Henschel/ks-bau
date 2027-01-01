# -*- coding: utf-8 -*-
"""Ticket #4975, Beispiele 1 und 2 zur Abnahme: kurze Disziplin-Erinnerung (sechs Punkte).

Die Traeger laufen wirklich (Node bzw. Python als Kindprozess). Fehlt node, ist das ein Fehler.
Nicht belegt: ob ein Modell die Punkte befolgt.
"""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

import pytest

REPO = Path(__file__).resolve().parents[1]
if str(REPO / "scripts") not in sys.path:
    sys.path.insert(0, str(REPO / "scripts"))

import papier_check  # noqa: E402
from start_hilfe import verborgen_kwargs  # noqa: E402

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="Pi, OpenCode und Antigravity laufen als echte Node-/Python-Kindprozesse",
    zustaendig="ticket-4975",
)

# Von Hans am 2027-01-01 abgenommener Wortlaut, bewusst fest hinterlegt und nicht aus der Quelle gelesen.
KOPF = "DISZIPLIN-KERN (Reaktivierung; verbindlich: AGENTS.md):"
PUNKTE = [
    "1. LAIEN-SPRACHE ZUERST — Tech-Wort sofort in 1 Satz übersetzen; in 2-3 Sätzen sagbar, sonst selbst "
    "weiterdenken.",
    "2. KURZ — kürzeste Fassung, die die Frage beantwortet; nichts wiederholen (außer der offenen Frage am "
    "Stopp), kein Nacherzählen eigener Schritte. Keine Floskeln, keine Devotion; Zustimmung und Widerspruch "
    "nur belegt.",
    "3. ZUSAMMENFASSUNG NUR AM STOPP — nichts läuft mehr und du wartest; sonst höchstens eine Zeile je Anstoß.",
    "4. DELEGIEREN — planen, recherchieren, prüfen, bauen gehen an einen Subagent, egal wie klein. Sagt eine "
    "Werkzeug-Anweisung das Gegenteil: vorlegen, nicht still auflösen.",
    "5. PRÜFSTAND — Idee oder Aussage des Auftraggebers ist Hypothese: Ziel gilt, Weg und Beispiel sind "
    "Option; bei Zweifel zuerst Gegenposition, auch im Brainstorm.",
    "6. TAGESZEIT-BLIND — keine Spät-Bemerkungen, keine Pause- oder Schluss-Vorschläge.",
]
BLOCK = "\n".join([KOPF, *PUNKTE])
OC_BLOCK = "KS-DISZIPLIN-REMINDER v1\n" + BLOCK
QUELLE = "regeln/disziplin_kern_titel.txt"

PI_DRIVER = r'''
import disziplin from "./.pi/extensions/ks_disziplin.js";
const handlers = new Map();
disziplin({ on(n, fn) { handlers.set(n, fn); } });
const notices = [];
const ctx = {cwd: process.cwd(), hasUI: true, ui: {notify: (text) => notices.push(text)}};
await handlers.get("session_start")({}, ctx);
const r = await handlers.get("before_agent_start")({}, ctx);
console.log(JSON.stringify({text: r?.message?.content ?? "", notices}));
'''
OC_DRIVER = r'''
const {default: plugin} = await import(process.argv[2]);
let hook;
await plugin.setup({session: {hook(name, fn) { if (name === "context") hook = fn; }}});
const event = {system: []};
await hook(event);
console.log(JSON.stringify(event.system.map((s) => s.text)));
'''


def _umgebung(**extra):
    env = dict(os.environ)
    for name in ("KS_SELBSTLAUF_STILL", "KS_HELFER_ERINNERUNG_AUS", "KS_AGY_PRUEFER"):
        env.pop(name, None)
    env["PATH"] = os.path.dirname(sys.executable) + os.pathsep + env.get("PATH", "")
    env.update(extra)
    return env


def _node(argv, cwd):
    p = subprocess.run(["node", *argv], cwd=cwd, env=_umgebung(), stdin=subprocess.DEVNULL,
                       capture_output=True, text=True, encoding="utf-8", timeout=60,
                       **verborgen_kwargs())
    assert p.returncode == 0, p.stderr
    return json.loads(p.stdout)


def _pi(wurzel, quelle):
    """Echte Pi-Erweiterung in einem Wegwerf-Baum mit der gegebenen Quelle."""
    (wurzel / ".pi/extensions").mkdir(parents=True)
    shutil.copy(REPO / ".pi/extensions/ks_disziplin.js", wurzel / ".pi/extensions/ks_disziplin.js")
    (wurzel / "scripts").mkdir()
    (wurzel / "scripts/ticket_sitzung.py").write_text('print("Wieder: kein Ticket-Ordner")\n',
                                                      encoding="utf-8")
    (wurzel / "regeln").mkdir()
    (wurzel / QUELLE).write_text(quelle, encoding="utf-8")
    (wurzel / "package.json").write_text('{"type":"module"}', encoding="utf-8")
    (wurzel / "driver.mjs").write_text(PI_DRIVER, encoding="utf-8")
    return _node(["driver.mjs"], wurzel)


def _antigravity(adapter, cwd, merk):
    """Echter Antigravity-Haken beim Sitzungsstart; Rueckgabe (eingespielter Text, stderr)."""
    p = subprocess.run([sys.executable, str(adapter), "--event", "session-start"],
                       input=json.dumps({"cwd": str(cwd), "conversationId": "t4975"}).encode("utf-8"),
                       cwd=cwd, env=_umgebung(KS_NACHZUG_MERK_ORDNER=str(merk)),
                       capture_output=True, timeout=120, **verborgen_kwargs())
    assert p.returncode == 0, p.stderr
    schritte = json.loads(p.stdout).get("injectSteps", [])
    text = "\n\n".join(s["systemMessage"]["systemMessage"] for s in schritte)
    return text, p.stderr.decode("utf-8", errors="replace")


def test_beispiel_1_abgenommener_block(tmp_path):
    assert (len(BLOCK), len(OC_BLOCK)) == (906, 931)
    assert hashlib.sha256(BLOCK.encode("utf-8")).hexdigest().startswith("ec5526f8f5c2")

    pi = _pi(tmp_path / "pi", (REPO / QUELLE).read_text(encoding="utf-8"))
    sitzung = tmp_path / "sitzung"
    sitzung.mkdir()
    agy, _ = _antigravity(REPO / "scripts/hooks/agy_lifecycle_adapter.py", sitzung, tmp_path / "merk")
    treiber = tmp_path / "oc.mjs"
    treiber.write_text(OC_DRIVER, encoding="utf-8")
    plugin = REPO / ".opencode/plugins/ks_disziplin_reminder/index.js"
    opencode = _node([str(treiber), plugin.as_uri()], tmp_path)

    abweichungen = [
        "%s: %d Zeichen, beginnt mit %r" % (name, len(ist), ist[:90])
        for name, ist, soll in (("Pi", pi["text"], BLOCK), ("Antigravity", agy, BLOCK),
                                ("OpenCode", "\n\n".join(opencode), OC_BLOCK))
        if ist != soll
    ]
    assert not abweichungen, "nicht die abgenommene Fassung:\n" + "\n".join(abweichungen)


def _quelle(punkte):
    """Quelle in der Form der Titel-Datei: Kommentarzeilen, Leerzeile, Punkte."""
    return "\n".join(["# Kanonische Substanz: AGENTS.md.", "# Einzelquelle der Reaktivierungs-Punkte.",
                      "", *punkte]) + "\n"


def _drift(wurzel, punkte, monkeypatch):
    """Echte Drift-Pruefung; alle drei Traeger tragen dieselben Punkte, nichts kommt aus dem Papier-Ordner."""
    titel = "\n".join(punkte)
    wurzel.mkdir(parents=True)
    for konstante, name, inhalt in (
            ("TITEL_QUELLE", "titel.txt", _quelle(punkte)),
            ("HOOK_BACKUP", "disziplin_hook_ks.sh", titel + "\n"),
            ("OC_PLUGIN", "index.js", "const KS_TITEL = `" + titel + "`;\n")):
        (wurzel / name).write_text(inhalt, encoding="utf-8")
        monkeypatch.setattr(papier_check, konstante, str(wurzel / name))
    return papier_check.check_disziplin_drift(live_hook=str(wurzel / "fehlt.sh"),
                                              run_opencode=False)["portable"]


def test_beispiel_2_defekte_quelle(tmp_path, monkeypatch):
    # "heil" ist die Gegenprobe: ohne sie bestuende auch ein Traeger, der jede Quelle ablehnt.
    # "sprung": Punkt 5 fehlt, die Nummern sind 1, 2, 3, 4, 6.
    faelle = {
        "heil": PUNKTE,
        "ohne_punkt_6": PUNKTE[:5],
        "sprung_4_auf_6": PUNKTE[:4] + PUNKTE[5:],
    }
    fehler = []
    for fall, punkte in faelle.items():
        heil = fall == "heil"
        quelle = _quelle(punkte)

        pi = _pi(tmp_path / fall / "pi", quelle)
        meldung = [n for n in pi["notices"] if "übersprungen" in n]
        if heil and not all(p in pi["text"] for p in PUNKTE):
            fehler.append("%s, Pi: kein Block, Meldungen %r" % (fall, pi["notices"]))
        if not heil and (pi["text"] or not meldung):
            fehler.append("%s, Pi: Block %r, Meldungen %r" % (fall, pi["text"][:90], pi["notices"]))

        wurzel = tmp_path / fall / "agy"
        (wurzel / "scripts/hooks").mkdir(parents=True)
        (wurzel / "regeln").mkdir()
        for rel in ("scripts/start_hilfe.py", "scripts/hooks/agy_lifecycle_adapter.py"):
            shutil.copy(REPO / rel, wurzel / rel)
        (wurzel / QUELLE).write_text(quelle, encoding="utf-8")
        text, stderr = _antigravity(wurzel / "scripts/hooks/agy_lifecycle_adapter.py", wurzel,
                                    wurzel / "merk")
        meldung = [z for z in stderr.splitlines() if "Disziplin-Kern uebersprungen" in z]
        if heil and not all(p in text for p in PUNKTE):
            fehler.append("%s, Antigravity: kein Block, Meldung %r" % (fall, meldung))
        if not heil and (text or not meldung):
            fehler.append("%s, Antigravity: Block %r, Meldung %r" % (fall, text[:90], meldung))

        befunde = _drift(tmp_path / fall / "drift", punkte, monkeypatch)
        if bool(befunde) is heil:
            fehler.append("%s, Drift-Pruefung: Befunde %r"
                          % (fall, ["%s: %s" % (b["datei"], b["detail"]) for b in befunde]))
    assert not fehler, "Quelle falsch behandelt:\n" + "\n".join(fehler)

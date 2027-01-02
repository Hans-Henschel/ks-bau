"""E7.12b (#2982): OpenCode-Zug-Ende in echtem Node mit Client-Attrappe.

Die Faelle laufen gegen Kern-Attrappen in tmp; `test_gueltiges_fertig_*` und
`test_echter_kern_*` fahren die echten Python-Kerne. Gesendet wird nie echt: `orca`
und `gh` sind ueber `KS_ORCA_BIN`/`KS_GH_BIN` durch Aufzeichner ersetzt.
"""
import json
import os
from pathlib import Path
import shutil
import site
import subprocess
import sys

import pytest

if str(Path(__file__).resolve().parents[1] / "scripts") not in sys.path:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from start_hilfe import verborgen_kwargs
from tests.test_melde_weg_2_4403 import orca_db


pytestmark = [
    pytest.mark.skipif(shutil.which("node") is None, reason="node fehlt"),
    pytest.mark.schwer(
        warum_nicht_leichter="Das Plugin laeuft nur in node und startet echte Python-Kindprozesse mit stdin-Vertrag",
        zustaendig="ticket-2982",
    ),
]
REPO = Path(__file__).resolve().parents[1]
PLUGIN = Path(".opencode/plugins/ks_bericht/index.js")

STUB = r'''
import json, pathlib, sys, time
root = pathlib.Path(__file__).resolve().parents[DEPTH]
cfg = json.loads((root / "config.json").read_text(encoding="utf-8"))
name = NAME
data = json.loads(sys.stdin.buffer.read().decode("utf-8"))
with (root / "calls.jsonl").open("a", encoding="utf-8") as f:
    f.write(json.dumps({"name": name, "args": sys.argv[1:], "data": data}) + "\n")
mode = cfg.get(name, "pass")
if mode == "stderr": print("sichtbarer Sendefehler", file=sys.stderr)
if mode == "fail": sys.exit(7)
# Das echte Zeitlimit des Plugins ist das Gepruefte; der Schlaf liegt nur darueber.
if mode == "timeout": time.sleep(30)
if mode == "invalid": print("kein JSON")
if mode == "ohnegrund": print(json.dumps({"decision": "block"}))
# "immer" blockt auch bei gesetztem Merker: prueft den Schleifenschutz des Plugins selbst.
if mode == "immer" or (mode == "block" and not data["stop_hook_active"]):
    print(json.dumps({"decision": "block", "reason": name + " korrigieren: Marke zuerst"}))
'''

DRIVER = r'''
import fs from "node:fs";
const cfg = JSON.parse(fs.readFileSync("config.json", "utf8"));
const { default: plugin } = await import(cfg.plugin);
const prompts = [], logs = [], toasts = [], abfragen = [];
let nachrichten = [], idleHook;
const fehler = (name) => { if (cfg.sdkFehler === name) throw Error(name + ' kaputt'); };
const session = {
  hook(name, fn) { if (name !== 'experimental.idle') throw Error('wrong hook'); idleHook=fn; },
  async get(o) { abfragen.push(['get',o]); fehler('get');
    return {id:o.sessionID,...(cfg.parentID ? {parentID:cfg.parentID} : {})}; },
  async context(o) { abfragen.push(['context',o]); fehler('context');
    // Convert pre-migration behavioral fixtures to the measured V2 wire form.
    return nachrichten.map(m=>({type:m.info.role,content:m.parts,
      ...(Object.hasOwn(m.info, 'agent') ? {agent:m.info.agent} : {}),
      ...(m.info.error ? {error:{type:m.info.error.name}} : {})})); },
  async synthetic(o) {prompts.push(o); fehler('synthetic');},
};
await plugin.setup({session,location:{directory:cfg.directory}});
if (!idleHook) throw Error('idle hook not registered');
const idle = () => idleHook({sessionID:'ses_test',background:[]});
const schritte = [];
for (const zug of cfg.zuege) {
  nachrichten = zug.nachrichten;
  const vorher = prompts.length;
  if (zug.doppelt) await Promise.all([idle(), idle()]);
  else await idle();
  schritte.push(prompts.length - vorher);
}
console.log(JSON.stringify({ prompts, logs, toasts, abfragen, schritte }));
'''


def zug(text="ohne Marke", **extra):
    return {"nachrichten": [
        {"info": {"role": "user"}, "parts": [{"type": "text", "text": "nicht senden"}]},
        {"info": {"role": "assistant", **extra}, "parts": [
            {"type": "reasoning", "text": "nicht senden"},
            {"type": "text", "text": text},
            {"type": "tool", "tool": "bash"},
        ]},
    ]}


def zeilen(pfad):
    if not pfad.exists():
        return []
    return [json.loads(z) for z in pfad.read_text(encoding="utf-8").splitlines()]


def node_lauf(root, zuege, plugin, directory, env_extra=None, **config):
    (root / "config.json").write_text(json.dumps(
        {"zuege": zuege, "plugin": plugin.as_uri(), "directory": str(directory), **config}), encoding="utf-8")
    (root / "driver.mjs").write_text(DRIVER, encoding="utf-8")
    env = dict(os.environ)
    env.pop("KS_SELBSTLAUF_STILL", None)
    env.pop("KS_OC_SITZUNG_ART", None)
    env.pop("KS_AGY_PRUEFER", None)
    env.pop("ORCA_AGENT_SESSION_ID", None)
    env["PYTHONUSERBASE"] = site.getuserbase()           # Benutzer-Pakete (psutil) haengen sonst an APPDATA
    env["APPDATA"] = str(root / "appdata")               # nie die echte Orca-Datenbank
    env["PATH"] = os.path.dirname(sys.executable) + os.pathsep + env.get("PATH", "")
    env.update(env_extra or {})
    p = subprocess.run(["node", "driver.mjs"], cwd=root, env=env, capture_output=True, text=True,
                       encoding="utf-8", timeout=90, stdin=subprocess.DEVNULL, **verborgen_kwargs())
    assert p.returncode == 0, p.stderr
    out = json.loads(p.stdout)
    out["stderr"] = p.stderr
    out["calls"] = zeilen(root / "calls.jsonl")
    return out


@pytest.fixture
def run(tmp_path):
    ziel = tmp_path / PLUGIN
    ziel.parent.mkdir(parents=True)
    shutil.copy(REPO / PLUGIN, ziel)
    (tmp_path / "package.json").write_text('{"type":"module"}', encoding="utf-8")
    (tmp_path / "scripts/hooks").mkdir(parents=True)
    for rel, name, depth in (("scripts/nachzug.py", "bericht", 1),
                             ("scripts/hooks/selbstanklage_waechter.py", "selbstanklage", 2)):
        (tmp_path / rel).write_text(
            STUB.replace("DEPTH", str(depth)).replace("NAME", repr(name)), encoding="utf-8")

    def execute(zuege, env_extra=None, **config):
        return node_lauf(tmp_path, zuege, ziel, tmp_path, env_extra, **config)

    execute.root = tmp_path
    return execute


def namen(out):
    return [c["name"] for c in out["calls"]]


def sichtbar(out, teil):
    """V2 server has no app.log/Toast: stderr is the explicit replacement."""
    assert teil in out["stderr"]
    assert out['logs'] == out['toasts'] == []


def test_selbstanklage_block_ohne_bericht_ein_prompt(run):
    out = run([zug()], selbstanklage="block", bericht="block")
    assert namen(out) == ["selbstanklage"]
    assert out["prompts"] == [{
        "sessionID": "ses_test", "text": "selbstanklage korrigieren: Marke zuerst",
    }]


def test_stdin_vertrag_und_reihenfolge(run):
    text = "FERTIG: Umlaute äöü — „Zitat“"
    out = run([zug(text)])
    assert namen(out) == ["selbstanklage", "bericht"]
    assert [c["args"] for c in out["calls"]] == [[], ["--bericht"]]
    for call in out["calls"]:
        assert call["data"] == {"cwd": str(run.root), "session_id": "ses_test",
                                "last_assistant_message": text, "stop_hook_active": False}
    assert out["prompts"] == []


def test_t5175_1_rolle_an_beide_waechter(run):
    out = run([zug(agent="ks-pruefer")])
    assert namen(out) == ["selbstanklage", "bericht"]
    assert [c["data"]["agent_name"] for c in out["calls"]] == ["ks-pruefer", "ks-pruefer"]


@pytest.mark.parametrize("rolle", [None, "", 42, ["ks-pruefer"], {"name": "ks-pruefer"}])
def test_t5175_2_fehlende_rolle_laut_und_bericht_laeuft(run, rolle):
    out = run([zug(**({} if rolle is None else {"agent": rolle}))])
    sichtbar(out, "Sitzungs-Rolle fehlt an der Antwort")
    assert namen(out) == ["selbstanklage", "bericht"]
    assert all("agent_name" not in c["data"] for c in out["calls"])


def test_markenblock_zweiter_durchlauf_ohne_schleife_dann_neue_kette(run):
    out = run([zug(), zug(), zug()], bericht="block")
    assert out["schritte"] == [1, 0, 1]
    assert "Marke zuerst" in out["prompts"][0]["text"]
    bericht = [c for c in out["calls"] if c["name"] == "bericht"]
    assert [c["data"]["stop_hook_active"] for c in bericht] == [False, True, False]


def test_getrennte_merker_jeder_blockt_einmal_je_kette(run):
    out = run([zug(), zug(), zug()], selbstanklage="immer", bericht="immer")
    assert out["schritte"] == [1, 1, 0]
    assert namen(out) == ["selbstanklage", "selbstanklage", "bericht", "selbstanklage", "bericht"]
    assert [c["data"]["stop_hook_active"] for c in out["calls"]] == [False, True, False, True, True]


def test_gleichzeitige_zug_enden_laufen_nacheinander(run):
    out = run([{**zug(), "doppelt": True}], bericht="immer")
    assert out["schritte"] == [1]
    bericht = [c for c in out["calls"] if c["name"] == "bericht"]
    assert [c["data"]["stop_hook_active"] for c in bericht] == [False, True]


@pytest.mark.parametrize("art", ["parentID", "marke"])
def test_unter_sitzung_tut_nichts(run, art):
    if art == "parentID":
        out = run([zug()], parentID="ses_eltern", selbstanklage="block")
    else:
        out = run([zug()], env_extra={"KS_OC_SITZUNG_ART": "sub"}, selbstanklage="block")
    # #5594 L1a: die Marke allein steigt nicht mehr aus; nur der Bericht-Kern bekommt sie als Feld und entscheidet.
    assert namen(out) == ([] if art == "parentID" else ["bericht"])
    assert [c["data"]["oc_sitzung_art"] for c in out["calls"]] == ([] if art == "parentID" else ["sub"])
    assert out["prompts"] == out["logs"] == out["toasts"] == []
    assert [name for name, _ in out["abfragen"]] == (["get"] if art == "parentID" else ["get", "context"])


# V3-Abweichung: "timeout" wartet die echten 10 s, weil der Produktiv-Wert selbst geprueft wird.
@pytest.mark.parametrize("mode, teil", [
    ("fail", "ausgefallen"), ("timeout", "Zeitlimit 10000 ms"),
    ("invalid", "ungueltige Hook-Ausgabe"), ("ohnegrund", "Block ohne reason"),
])
def test_kern_ausfall_sichtbar_ohne_block(run, mode, teil):
    out = run([zug()], bericht=mode)
    assert out["prompts"] == []
    sichtbar(out, teil)


def test_ausfall_selbstanklage_laesst_bericht_laufen(run):
    out = run([zug()], selbstanklage="fail")
    assert namen(out) == ["selbstanklage", "bericht"]
    sichtbar(out, "selbstanklage_waechter.py ausgefallen")


def test_fehlendes_skript_sichtbar(run):
    (run.root / "scripts/nachzug.py").unlink()
    out = run([zug()])
    assert out["prompts"] == []
    sichtbar(out, "scripts/nachzug.py ausgefallen")


def test_stderr_des_kerns_sichtbar(run):
    sichtbar(run([zug()], bericht="stderr"), "sichtbarer Sendefehler")


def test_stderr_bleibt_wenn_app_log_wirft(run):
    out = run([zug()], bericht="fail", logWirft=True)
    assert "scripts/nachzug.py ausgefallen" in out["stderr"]
    # V2 never touches the absent app.log API; the diagnostic survives on stderr.
    assert out['logs'] == out['toasts'] == []


@pytest.mark.parametrize("nachrichten", [
    [],
    zug("")["nachrichten"],
    # Der alte Bericht vor einer unbeantworteten Eingabe darf nicht erneut gesendet werden.
    zug("FERTIG: alt")["nachrichten"] + [{"info": {"role": "user"}, "parts": [{"type": "text", "text": "neu"}]}],
])
def test_kein_assistent_text_nichts_gesendet_hinweis(run, nachrichten):
    out = run([{"nachrichten": nachrichten}])
    assert out["calls"] == []
    assert out["prompts"] == []
    sichtbar(out, "Kein Assistant-Text")


def test_abgebrochener_zug_nichts_gesendet_und_neue_kette(run):
    abbruch = zug("FERTIG: halb", error={"name": "MessageAbortedError", "data": {"message": "x"}})
    out = run([zug(), abbruch, zug()], bericht="block")
    assert out["schritte"] == [1, 0, 1]
    assert [c["data"]["stop_hook_active"] for c in out["calls"] if c["name"] == "bericht"] == [False, False]
    sichtbar(out, "MessageAbortedError")


# OpenCode 2 (#575): Fall [messages] ersetzt durch [get]/[context]; das V2-Bericht-Plugin liest ueber session.context statt messages (E2).
@pytest.mark.parametrize("name", ["get", "context"])
def test_sdk_lesefehler_sichtbar_keine_kerne(run, name):
    out = run([zug()], sdkFehler=name)
    assert out["calls"] == []
    assert out["prompts"] == []
    sichtbar(out, name + " kaputt")


def test_prompt_fehler_sichtbar_und_kette_beendet(run):
    out = run([zug(), zug()], bericht="block", sdkFehler="synthetic")
    sichtbar(out, "synthetic kaputt")
    assert [c["data"]["stop_hook_active"] for c in out["calls"] if c["name"] == "bericht"] == [False, False]


FERTIG = "FERTIG: ticket-2982\nErgebnis: gebaut\nBefunde: keine\nBelege: https://github.com/Hans-Henschel/kalter-stern/pull/1"
# Seit dd54edd92d geht an den Mini die Kurzfassung (Ergebnis, Belege, Befunde), nicht die Langfassung.
FERTIG_KURZ = ("Ergebnis: gebaut\nBelege: https://github.com/Hans-Henschel/kalter-stern/pull/1\n"
               "Befunde: keine")
AUFZEICHNER = f"import sys\nsys.path.insert(0, {str(Path(__file__).resolve().parent)!r})\n" + r'''
import json, pathlib
from _spur_datei import zeile_anhaengen
if sys.argv[1] == "gh":
    if sys.argv[2:4] == ["repo", "view"]:
        print(json.dumps({"nameWithOwner": "test/repo"}))
        sys.exit(0)
    if sys.argv[2:4] == ["issue", "view"] and sys.argv[-1] == "number,title,body,comments,labels,state":
        print(json.dumps({"number": int(sys.argv[4]), "title": "", "body": "", "comments": [], "labels": [], "state": "OPEN"}))
        sys.exit(0)
    # V-1: fehlende oertliche Planer-Zeile am Issue nachlesen, kein Schreibaufruf.
    if sys.argv[2:4] == ["issue", "view"] and sys.argv[-1] == "body":
        print(json.dumps({"body": ""}))
        sys.exit(0)
    if sys.argv[2] == "api" and sys.argv[3].endswith("/parent"):
        print(json.dumps({"message": "No parent issue found", "status": "404"}))
        sys.exit(1)
# AB-1: Kommentar kommt ueber die Standard-Eingabe; die Spur haelt ihn wie bisher hinter `--body`.
spur = sys.argv[2:]
if spur[-2:] == ["--body-file", "-"]:
    spur[-2:] = ["--body", sys.stdin.buffer.read().decode("utf-8")]
zeile_anhaengen(pathlib.Path(__file__).parent / (sys.argv[1] + ".jsonl"), json.dumps(spur))
'''


def _leerer_ks_bau(ablage):
    """Wegwerf-Klon mit leerer origin/main-Historie fuer die Abnahme-Abfrage."""
    klon = ablage / "ks-bau" / "_haupt"
    klon.mkdir(parents=True)
    ident = ("-c", "user.name=t", "-c", "user.email=t@example.invalid", "-c", "commit.gpgsign=false")
    for args in (("init", "-q"), (*ident, "commit", "-q", "--allow-empty", "-m", "Anfang"),
                 ("update-ref", "refs/remotes/origin/main", "HEAD")):
        subprocess.run(["git", *args], cwd=klon, check=True, capture_output=True, timeout=30,
                       stdin=subprocess.DEVNULL, **verborgen_kwargs())
    return ablage


@pytest.fixture
def echt(tmp_path):
    """Echtes Plugin und echte Kerne aus dem Repo, Ticket-Ordner und Sendewege in tmp."""
    ordner = tmp_path / "2982"
    ordner.mkdir()
    (ordner / "Auftrag.md").write_text(
        "# Auftrag zu Ticket #2982: Test\n\nStarter: orca_session_id:mini-test\n\n"
        "## Rolle\nTicket-Sitzung: Test\n", encoding="utf-8")
    (tmp_path / "aufzeichner.py").write_text(AUFZEICHNER, encoding="utf-8")
    env = {
        name: json.dumps([sys.executable, str(tmp_path / "aufzeichner.py"), ziel])
        for name, ziel in (("KS_ORCA_BIN", "orca"), ("KS_GH_BIN", "gh"))
    }
    env["KS_NACHZUG_MERK_ORDNER"] = str(tmp_path / "merk")
    env["KS_SELBSTANKLAGE_LOG"] = str(tmp_path / "selbstanklage.log")
    env["KS_FREMD_ABLAGE"] = str(_leerer_ks_bau(tmp_path / "ablage"))     # W17-1: keine sichtbare Landung

    def execute(zuege, **zusatz):
        out = node_lauf(tmp_path, zuege, REPO / PLUGIN, ordner, {**env, **zusatz})
        out["sends"] = zeilen(tmp_path / "orca.jsonl")
        # #5107 E1: bei zugestelltem FERTIG schreibt nachzug den Auto-Stand ans eigene Ticket; sonst kein gh-Schreiben.
        out["gh"] = zeilen(tmp_path / "gh.jsonl")
        for a in out["gh"]:
            assert a[:3] == ["issue", "comment", "2982"]
            kopf, quelle = a[a.index("--body") + 1].split("\n")[:2]
            assert kopf.startswith("## Stand ") and kopf.endswith("(ticket-2982) — fertig gemeldet")
            assert quelle == "Quelle: FERTIG-Meldung (nachzug)"
        return out

    return execute


def test_gueltiges_fertig_echter_kern_genau_eine_sendung(echt):
    # Zweimal dasselbe Zug-Ende: der echte Kern sendet denselben Bericht nur einmal.
    out = echt([zug(FERTIG), zug(FERTIG)])
    assert out["prompts"] == [], out["stderr"]
    assert out["sends"] == [[
        "orchestration", "send", "--to", "orca_session_id:mini-test",
        "--subject", out["sends"][0][5], "--body", FERTIG_KURZ,
    ]]
    assert out["sends"][0][5].startswith("FERTIG ticket-2982")
    assert "ausgefallen" not in out["stderr"]
    assert len(out["gh"]) == 1                      # genau ein Auto-Stand, nicht doppelt (E1)


def test_echter_kern_marken_block_dann_korrektur_eine_sendung(echt):
    out = echt([zug("ohne Marke"), zug(FERTIG)])
    assert out["schritte"] == [1, 0], out["stderr"]
    assert "nur die Marke fehlt" in out["prompts"][0]["text"]          # #5594 L3
    assert len(out["sends"]) == 1
    assert len(out["gh"]) == 1                      # genau ein Auto-Stand (E1)


def test_t5175_6_pruefer_plugin_und_echter_kern_schweigen(echt):
    # V1: Node/Python-Prozessgrenze ist hier das Ziel (Transport bis zum echten Kern).
    out = echt([zug("ohne Marke", agent="ks-pruefer"), zug(FERTIG, agent="ks-pruefer")])
    assert out["prompts"] == [], out["stderr"]
    assert out["sends"] == out["gh"] == []
    assert out["stderr"].count("Maschinen-Rolle ks-pruefer: keine Meldung") == 2


def test_echter_kern_selbstanklage_sendet_erst_nach_korrektur(echt):
    out = echt([zug(FERTIG + "\nDas war mein Fehler."), zug(FERTIG)])
    # W13-B2 H17: Hinweis auf stderr statt Neufassung; Versand schon im ersten Zug.
    assert out["schritte"] == [0, 0], out["stderr"]
    assert out["prompts"] == []
    assert "Selbstanklage erkannt" in out["stderr"]
    assert len(out["sends"]) == 1
    # #6418 AB-1: geaenderter FERTIG-Text = geaenderte Bilanz, sie wird neu abgelegt (Plan: es gilt der juengste Stand).
    assert len(out["gh"]) == 2
    assert "mein Fehler" in out["gh"][0][-1] and "mein Fehler" not in out["gh"][1][-1]
    assert out["sends"][0][-1] == FERTIG_KURZ


@pytest.mark.parametrize("gespraech, sendungen", [("ses_test", 1), ("ses_anderes", 0)],
                         ids=["orca_bekannt", "unbekannt"])
def test_sub_marke_geht_als_feld_an_den_kern(echt, tmp_path, gespraech, sendungen):
    # #5594 L1a Testliste 4 | "durch den echten Anschluss". Faengt: der Anschluss steigt bei der geerbten
    # Dienst-Marke selbst aus, ein echter Chat erreicht den Orca-Abgleich nie.
    orca_db(tmp_path / "appdata", chats=[("chat-1", gespraech, "opencode")])
    out = echt([zug(FERTIG)], KS_OC_SITZUNG_ART="sub")
    assert out["prompts"] == [], out["stderr"]
    assert len(out["sends"]) == sendungen, out["stderr"]
    assert ("Marke KS_OC_SITZUNG_ART" in out["stderr"]) == (sendungen == 0)

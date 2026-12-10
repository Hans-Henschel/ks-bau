"""SYS-SESSIONSICHT-01 W3 — Tests der gemeinsamen Label-Engine (`session_label`).

Muster wie die übrigen Skript-Tests: `sys.path`-Einhängung von `scripts/`,
direkter Import `import session_label`, Funktions-Ebene.

Abdeckung (Bauplan-Testplan T1–T8):
  T1 DST Sommer · T2 DST Winter · T3 cwd→Set · T4 Fallback ohne Initiative ·
  T5 Budget-Kürzung · T6 fail-soft · T7 bridge-session-Skip · T8 cwd nicht auf
  Zeile 0.

Lauf: ``python -m pytest tests/test_session_label.py -q``
"""
import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
_SCRIPTS = os.path.join(os.path.dirname(_HERE), "scripts")
if _SCRIPTS not in sys.path:
    sys.path.insert(0, _SCRIPTS)

import session_label as sl  # noqa: E402


# --- T1: DST Sommer ---------------------------------------------------------

def test_t1_dst_sommer():
    # 2026-08-28T20:46:46Z (UTC) → Europe/Berlin +2h = 22:46.
    lbl = sl.compose_label(r"X:\01_Agent", "2026-08-28T20:46:46Z")
    assert lbl == "main | 2026-08-28 22:46"


# --- T2: DST Winter ---------------------------------------------------------

def test_t2_dst_winter():
    # 2026-01-15T20:46:00Z (UTC) → Europe/Berlin +1h = 21:46.
    lbl = sl.compose_label(r"X:\01_Agent", "2026-01-15T20:46:00Z")
    assert lbl == "main | 2026-01-15 21:46"


# --- T3: cwd → Set-Mapping --------------------------------------------------

def test_t3_cwd_to_set():
    assert sl.set_from_cwd(r"X:\01_Agent") == "main"
    assert sl.set_from_cwd(r"X:\01_Agent") == "main"
    assert sl.set_from_cwd(r"X:\01_Agent") == "main"
    # Robust gegen Forward-Slashes und tiefere Pfade.
    assert sl.set_from_cwd("X:/01_Agent") == "main"
    assert sl.set_from_cwd(r"X:\01_Agent\subdir") == "main"
    # Unbekanntes cwd → "??".
    assert sl.set_from_cwd(r"C:\Users\user") == "??"  # benutzerpfad-ok: reine Zeichenketten-Zuordnung
    assert sl.set_from_cwd(None) == "??"


# --- T4: Fallback ohne Initiative -------------------------------------------

def test_t4_fallback_ohne_initiative():
    lbl = sl.compose_label(r"X:\01_Agent", "2026-08-28T20:46:46Z", initiative=None)
    assert lbl == "main | 2026-08-28 22:46"
    assert lbl.count("|") == 1  # kein drittes Feld


# --- T5: Budget-Kürzung (nur die Initiative) --------------------------------

def test_t5_budget_kuerzung():
    base = "main | 2026-08-28 22:46"
    long_init = "SYS-SESSIONSICHT-EXTRA-LANG-INITIATIVE-01"
    lbl = sl.compose_label(r"X:\01_Agent", "2026-08-28T20:46:46Z", long_init)
    # Set + Datum unangetastet.
    assert lbl.startswith(base + " | ")
    # SYS- ist gefallen (nur die Initiative gekürzt).
    assert "SYS-" not in lbl
    # Hartes Budget eingehalten.
    assert len(lbl) <= sl.HARD_BUDGET
    # Getrunkt → Ellipse.
    assert lbl.endswith("…")


def test_t5b_budget_nur_sys_drop_reicht():
    # Fall, in dem allein das Fallenlassen von SYS- unter HARD bringt (kein …).
    base = "main | 2026-08-28 22:46"
    lbl = sl.compose_label(r"X:\01_Agent", "2026-08-28T20:46:46Z", "SYS-FOO-HANDOFF-01")
    assert lbl.startswith(base + " | ")
    assert "SYS-" not in lbl
    assert lbl == base + " | FOO-HANDOFF-01"
    assert len(lbl) <= sl.HARD_BUDGET


def test_t5c_kurze_initiative_unveraendert():
    # Passt ins weiche Budget → Initiative bleibt vollständig, inkl. SYS-.
    lbl = sl.compose_label(r"X:\01_Agent", "2026-08-28T20:46:46Z", "SYS-X-01")
    assert lbl == "main | 2026-08-28 22:46 | SYS-X-01"


# --- T6: fail-soft ----------------------------------------------------------

def test_t6_failsoft_unparsbare_zeit():
    # Unparsbarer Timestamp → keine Exception, Zeit-Feld entfällt anmutig.
    lbl = sl.compose_label(r"X:\01_Agent", "kaputt-kein-iso")
    assert lbl == "main"


def test_t6b_failsoft_alles_fehlt():
    # cwd=None, ts=None → best effort ohne Absturz.
    lbl = sl.compose_label(None, None)
    assert lbl == "??"


def test_t6c_failsoft_kaputte_jsonl_zeile(tmp_path):
    # Kaputte erste JSON-Zeile wird übersprungen, gute Zeile liefert Label.
    p = tmp_path / "abc.jsonl"
    p.write_text(
        "{ das ist kein json\n"
        '{"type":"user","cwd":"X:\\\\01_Agent","timestamp":"2026-01-15T20:46:00Z"}\n',
        encoding="utf-8",
    )
    lbl = sl.label_from_jsonl(str(p))
    assert lbl == "main | 2026-01-15 21:46"


# --- T7: bridge-session-Skip ------------------------------------------------

def test_t7_bridge_session_skip(tmp_path):
    stub = (
        '{"type":"bridge-session","sessionId":"0677b53f-bfe6-49bb-9a68-0e933068588b",'
        '"bridgeSessionId":"cse_015xGP9XqZkX4yuYJ7WGgBEr","lastSequenceNum":0}\n'
    )
    p = tmp_path / "0677b53f.jsonl"
    p.write_text(stub, encoding="utf-8")
    lbl = sl.label_from_jsonl(str(p))
    # Skip-Sentinel, KEIN mtime-Label.
    assert lbl == sl.BRIDGE_SKIP_SENTINEL
    assert sl.MTIME_FLAG not in lbl


# --- T8: cwd nicht auf Zeile 0 (H2) -----------------------------------------

def test_t8_cwd_nicht_auf_zeile_0(tmp_path):
    # Zeile 0 = Queue-Op mit timestamp aber ohne cwd; cwd erst auf Zeile 2.
    lines = [
        '{"type":"queue-operation","timestamp":"2026-08-28T20:46:46Z","op":"add"}',
        '{"type":"summary","summary":"irgendein text"}',
        '{"type":"user","cwd":"X:\\\\01_Agent","timestamp":"2026-08-28T20:50:00Z"}',
    ]
    p = tmp_path / "sess.jsonl"
    p.write_text("\n".join(lines) + "\n", encoding="utf-8")
    meta = sl.extract_meta(str(p))
    # cwd von Zeile 2, ERSTER timestamp von Zeile 0 (getrennt gefunden).
    assert meta["cwd"] == r"X:\01_Agent"
    assert meta["timestamp"] == "2026-08-28T20:46:46Z"
    assert meta["is_bridge"] is False
    assert meta["mtime_used"] is False
    lbl = sl.label_from_jsonl(str(p))
    # Erster timestamp (20:46 UTC → 22:46 Berlin).
    assert lbl == "main | 2026-08-28 22:46"


# --- W-SICHT-BRIDGE-1: Bridge-Präambel korrekt gelesen ----------------------

def test_bridge_praeambel_wird_gelesen(tmp_path):
    # Sessions aus /compact oder resume: Zeile0 bridge-session, Zeile1
    # queue-operation, DANN die echte Datenzeile mit cwd/timestamp/entrypoint.
    # Der alte Früh-Abbruch verwarf solche Sitzungen fälschlich als Stub.
    lines = [
        '{"type":"bridge-session","sessionId":"22223a87","lastSequenceNum":0}',
        '{"type":"queue-operation","operation":"enqueue","timestamp":"2026-08-28T20:46:48.518Z"}',
        '{"type":"user","cwd":"X:\\\\01_Agent",'
        '"timestamp":"2026-08-28T20:46:49Z","entrypoint":"claude-desktop"}',
    ]
    p = tmp_path / "22223a87.jsonl"
    p.write_text("\n".join(lines) + "\n", encoding="utf-8")
    meta = sl.extract_meta(str(p))
    # KEIN Bridge-Stub — echte Metadaten von der Datenzeile.
    assert meta["is_bridge"] is False
    assert meta["cwd"] == r"X:\01_Agent"
    # Erster timestamp stammt von der queue-operation-Zeile (getrennt gefunden).
    assert meta["timestamp"] == "2026-08-28T20:46:48.518Z"
    assert meta["entrypoint"] == "claude-desktop"
    assert meta["mtime_used"] is False
    # Label mit Zeit (Sommer: 20:46 UTC → 22:46 Berlin), NICHT der Skip-Sentinel.
    lbl = sl.label_from_jsonl(str(p))
    assert lbl == "main | 2026-08-28 22:46"
    assert lbl != sl.BRIDGE_SKIP_SENTINEL


def test_bridge_praeambel_ohne_queue_op(tmp_path):
    # Minimalfall: bridge-session direkt gefolgt von der cwd-Datenzeile (ohne
    # queue-operation dazwischen) wird ebenfalls korrekt gelesen.
    lines = [
        '{"type":"bridge-session","sessionId":"abc","lastSequenceNum":0}',
        '{"type":"user","cwd":"X:\\\\01_Agent",'
        '"timestamp":"2026-01-15T20:46:00Z","entrypoint":"claude-desktop"}',
    ]
    p = tmp_path / "abc.jsonl"
    p.write_text("\n".join(lines) + "\n", encoding="utf-8")
    meta = sl.extract_meta(str(p))
    assert meta["is_bridge"] is False
    assert meta["cwd"] == r"X:\01_Agent"
    assert sl.label_from_jsonl(str(p)) == "main | 2026-01-15 21:46"


def test_echter_leer_stub_bleibt_bridge(tmp_path):
    # Regression: bridge-session-Marker OHNE jede cwd-Zeile bleibt ein Stub —
    # is_bridge True, Skip-Sentinel, KEIN mtime-Label.
    lines = [
        '{"type":"bridge-session","sessionId":"0677b53f","lastSequenceNum":0}',
        '{"type":"queue-operation","operation":"enqueue","timestamp":"2026-08-28T20:46:48Z"}',
    ]
    p = tmp_path / "0677b53f.jsonl"
    p.write_text("\n".join(lines) + "\n", encoding="utf-8")
    meta = sl.extract_meta(str(p))
    assert meta["is_bridge"] is True
    assert meta["cwd"] is None
    assert meta["mtime_used"] is False
    lbl = sl.label_from_jsonl(str(p))
    assert lbl == sl.BRIDGE_SKIP_SENTINEL
    assert sl.MTIME_FLAG not in lbl


def test_normale_session_erste_zeile_cwd_unveraendert(tmp_path):
    # Regression: normale Session (erste Zeile trägt schon cwd, keine
    # bridge-session) bleibt unverändert.
    p = tmp_path / "normal.jsonl"
    p.write_text(
        '{"type":"user","cwd":"X:\\\\01_Agent",'
        '"timestamp":"2026-08-28T20:46:46Z","entrypoint":"claude-desktop"}\n',
        encoding="utf-8",
    )
    meta = sl.extract_meta(str(p))
    assert meta["is_bridge"] is False
    assert meta["cwd"] == r"X:\01_Agent"
    assert meta["timestamp"] == "2026-08-28T20:46:46Z"
    assert sl.label_from_jsonl(str(p)) == "main | 2026-08-28 22:46"


# --- Zusatz: extract_meta mtime-Flag (letzter Ausweg) -----------------------

def test_extra_mtime_fallback_geflaggt(tmp_path):
    # Datei ohne timestamp, aber mit cwd → mtime-Fallback, geflaggt.
    p = tmp_path / "notime.jsonl"
    p.write_text('{"type":"user","cwd":"X:\\\\01_Agent"}\n', encoding="utf-8")
    meta = sl.extract_meta(str(p))
    assert meta["mtime_used"] is True
    assert meta["timestamp"] is not None
    lbl = sl.label_from_jsonl(str(p))
    assert lbl.startswith("main | ")
    assert lbl.endswith(sl.MTIME_FLAG)


# --- W-SICHT-RECENCY-1: mtime IMMER im Return-Dict (Recency-Signal) ---------

def test_recency_mtime_im_erfolgsfall(tmp_path):
    # Normale Session (cwd + echter timestamp): `mtime` ist TROTZDEM gesetzt
    # (Roh-Signal „zuletzt benutzt" für die Sortierung), `mtime_used` bleibt
    # False (die ANZEIGE-Zeit stammt aus dem echten timestamp, nicht der mtime).
    p = tmp_path / "ok.jsonl"
    p.write_text(
        '{"type":"user","cwd":"X:\\\\01_Agent",'
        '"timestamp":"2026-01-15T20:46:00Z","entrypoint":"claude-desktop"}\n',
        encoding="utf-8",
    )
    meta = sl.extract_meta(str(p))
    assert meta["mtime"] is not None
    assert meta["mtime"] == os.path.getmtime(str(p))
    assert meta["mtime_used"] is False
    assert meta["timestamp"] == "2026-01-15T20:46:00Z"


def test_recency_mtime_im_praeambel_fall(tmp_path):
    # Bridge-Präambel + echte Datenzeile (der /compact-Fall): `mtime` ist ebenso
    # gesetzt — genau die lange weitergeführte Session, die dank mtime oben steht.
    lines = [
        '{"type":"bridge-session","sessionId":"22223a87","lastSequenceNum":0}',
        '{"type":"queue-operation","operation":"enqueue","timestamp":"2026-08-28T20:46:48.518Z"}',
        '{"type":"user","cwd":"X:\\\\01_Agent",'
        '"timestamp":"2026-08-28T20:46:49Z","entrypoint":"claude-desktop"}',
    ]
    p = tmp_path / "22223a87.jsonl"
    p.write_text("\n".join(lines) + "\n", encoding="utf-8")
    meta = sl.extract_meta(str(p))
    assert meta["is_bridge"] is False
    assert meta["mtime"] is not None
    assert meta["mtime"] == os.path.getmtime(str(p))


# --- W-SICHT-FILTER-1: entrypoint auf der cwd-Zeile erfassen ----------------

def test_entrypoint_claude_desktop(tmp_path):
    # entrypoint co-lokalisiert mit cwd → Wert landet im Return-Dict.
    p = tmp_path / "real.jsonl"
    p.write_text(
        '{"type":"user","cwd":"X:\\\\01_Agent",'
        '"timestamp":"2026-01-15T20:46:00Z","entrypoint":"claude-desktop"}\n',
        encoding="utf-8",
    )
    meta = sl.extract_meta(str(p))
    assert meta["entrypoint"] == "claude-desktop"
    assert meta["cwd"] == r"X:\01_Agent"


def test_entrypoint_sub_lauf(tmp_path):
    # sdk-cli/cli = Sub-/Werkzeug-Lauf, wird als Wert durchgereicht.
    p = tmp_path / "sub.jsonl"
    p.write_text(
        '{"type":"user","cwd":"X:\\\\01_Agent",'
        '"timestamp":"2026-01-15T20:46:00Z","entrypoint":"sdk-cli"}\n',
        encoding="utf-8",
    )
    meta = sl.extract_meta(str(p))
    assert meta["entrypoint"] == "sdk-cli"


def test_entrypoint_fehlt_ist_leer(tmp_path):
    # Feld fehlt → "" (deterministisch), keine Exception, kein None-Rauschen.
    p = tmp_path / "noep.jsonl"
    p.write_text(
        '{"type":"user","cwd":"X:\\\\01_Agent",'
        '"timestamp":"2026-01-15T20:46:00Z"}\n',
        encoding="utf-8",
    )
    meta = sl.extract_meta(str(p))
    assert meta["entrypoint"] == ""


# --- T9: harter Deckel — kein Voll-Parse (FIX 4) ----------------------------

def test_t9_scan_deckel_kein_vollparse(tmp_path):
    # Grosse Datei OHNE cwd/timestamp in den ersten 400 Zeilen: cwd steht erst
    # ganz am Ende (Zeile ~1000). extract_meta darf die Datei NICHT ganz lesen —
    # es bricht spätestens nach MAX_SCAN_LINES/MAX_SCAN_BYTES ab.
    noise = "\n".join(
        '{"type":"noise","n":%d}' % i for i in range(1000)
    )
    tail = '{"type":"user","cwd":"X:\\\\01_Agent","timestamp":"2026-01-15T20:46:00Z"}'
    p = tmp_path / "gross.jsonl"
    p.write_text(noise + "\n" + tail + "\n", encoding="utf-8")

    total_lines = 1001
    assert total_lines > sl.MAX_SCAN_LINES  # Vorbedingung: Datei ist länger als der Deckel

    meta = sl.extract_meta(str(p))
    # Gelesenes ist beschränkt (ein Zeilen-Überhang durch die Iteration ist ok).
    assert meta["scanned_lines"] <= sl.MAX_SCAN_LINES
    assert meta["scanned_bytes"] <= sl.MAX_SCAN_BYTES
    # cwd/timestamp stehen HINTER dem Deckel → nicht gefunden, mtime-Fallback.
    assert meta["cwd"] is None
    assert meta["mtime_used"] is True
    assert meta["is_bridge"] is False
    # Label trägt trotzdem etwas Sinnvolles: fehlendes cwd → "??", mtime-geflaggt.
    lbl = sl.label_from_jsonl(str(p))
    assert lbl.startswith("??")
    assert lbl.endswith(sl.MTIME_FLAG)


def test_t9b_byte_deckel_stoppt_einzelne_riesenzeile(tmp_path):
    # EINE einzige mehrere-MB-Zeile OHNE Zeilenumbruch (FIX 2). Der Byte-Deckel
    # muss WÄHREND des Lesens greifen — die ~4-MB-Zeile darf NIE ganz gelesen
    # werden. Genau der Fall, den das alte `for raw in fh:` verschluckt hätte.
    giant = '{"type":"noise","blob":"' + "x" * 4_000_000 + '"}'  # ~4 MB, kein \n
    p = tmp_path / "riesenzeile.jsonl"
    # Kein abschließendes \n → die ganze Datei ist eine einzige Zeile.
    p.write_bytes(giant.encode("utf-8"))

    total_bytes = p.stat().st_size
    assert total_bytes > sl.MAX_SCAN_BYTES + sl.SCAN_CHUNK_BYTES  # Vorbedingung

    meta = sl.extract_meta(str(p))
    # Höchstens Deckel + ein Block gelesen — nie die ganze 4-MB-Zeile.
    assert meta["scanned_bytes"] <= sl.MAX_SCAN_BYTES + sl.SCAN_CHUNK_BYTES
    # Die Zeile wurde nie komplettiert → nichts Verwertbares, mtime-Fallback.
    assert meta["cwd"] is None
    assert meta["is_bridge"] is False
    assert meta["mtime_used"] is True


# --- W-TITEL-RESOLVE: CLI-Einstieg (dünner Aufruf für den globalen Hook) -----

def test_cli_jsonl_set_zeit(tmp_path, capsys, monkeypatch):
    # --jsonl liefert cwd+timestamp → Grundformat `Set | Zeit`, Exit 0.
    monkeypatch.delenv("CLAUDE_CODE_SESSION_ID", raising=False)
    p = tmp_path / "sess.jsonl"
    p.write_text(
        '{"type":"user","cwd":"X:\\\\01_Agent",'
        '"timestamp":"2026-01-15T20:46:00Z"}\n',
        encoding="utf-8")
    rc = sl.main(["--jsonl", str(p)])
    out = capsys.readouterr().out.strip()
    assert rc == 0
    assert out == "main | 2026-01-15 21:46"


def test_cli_initiative_angehaengt(tmp_path, capsys, monkeypatch):
    monkeypatch.delenv("CLAUDE_CODE_SESSION_ID", raising=False)
    p = tmp_path / "sess.jsonl"
    p.write_text(
        '{"type":"user","cwd":"X:\\\\01_Agent",'
        '"timestamp":"2026-01-15T20:46:00Z"}\n',
        encoding="utf-8")
    rc = sl.main(["--jsonl", str(p), "--initiative", "SYS-RESO-01"])
    out = capsys.readouterr().out.strip()
    assert rc == 0
    assert out.startswith("main | 2026-01-15 21:46 | ")
    assert "RESO-01" in out


def test_cli_failsoft_ohne_env(tmp_path, capsys, monkeypatch):
    # Kein env-sid, keine JSONL → Set-Grundform (aus --cwd) ohne Zeit-Feld,
    # Exit 0 (der aufrufende Hook bleibt fail-soft).
    monkeypatch.delenv("CLAUDE_CODE_SESSION_ID", raising=False)
    rc = sl.main(["--cwd", "X:/01_Agent"])
    out = capsys.readouterr().out.strip()
    assert rc == 0
    assert out == "main"


import json as _json_t  # noqa: E402


# --- SYS-TITEL-AUTO-01 (W-HOOK-VOLL): __-Ende-Ableitung (zustandslos) --------

def _jsonl_marker(tmp_path, prompts, cwd=None, ts=None):
    """Baut eine Session-JSONL aus einer Prompt-Folge (jede Zeile ein user-Prompt
    mit message.content). Optional trägt die ERSTE Zeile cwd+timestamp."""
    lines = []
    for i, pr in enumerate(prompts):
        obj = {"type": "user", "message": {"role": "user", "content": pr}}
        if i == 0 and cwd:
            obj["cwd"] = cwd
        if i == 0 and ts:
            obj["timestamp"] = ts
        lines.append(_json_t.dumps(obj))
    p = tmp_path / "sess.jsonl"
    p.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return p


def test_letzter_sitzungs_marker_juengster(tmp_path):
    p = _jsonl_marker(tmp_path, ["orient", "bau X", "exit"])
    assert sl.letzter_sitzungs_marker(str(p)) == "exit"
    p2 = _jsonl_marker(tmp_path, ["exit", "orient", "weiter"])
    assert sl.letzter_sitzungs_marker(str(p2)) == "orient"
    p3 = _jsonl_marker(tmp_path, ["foo", "bar"])
    assert sl.letzter_sitzungs_marker(str(p3)) is None
    assert sl.letzter_sitzungs_marker(None) is None


def test_soll_inaktiv_praefix_prompt_gewinnt(tmp_path):
    # prompt="exit" trotz JSONL endend auf orient → __.
    p = _jsonl_marker(tmp_path, ["orient"])
    assert sl._soll_inaktiv_praefix("exit", str(p)) is True
    # prompt="orient" trotz JSONL endend auf exit → kein __.
    p2 = _jsonl_marker(tmp_path, ["exit"])
    assert sl._soll_inaktiv_praefix("orient", str(p2)) is False


def test_soll_inaktiv_praefix_historie_rueckfall(tmp_path):
    # prompt neutral, JSONL-Folge endet auf exit → __.
    p = _jsonl_marker(tmp_path, ["orient", "irgendwas", "exit"])
    assert sl._soll_inaktiv_praefix("foo", str(p)) is True
    # KERN DES FIX: exit gefolgt von neutraler Nachricht + neutraler Prompt → __
    # bleibt (jüngster MARKER ist weiter exit).
    p2 = _jsonl_marker(tmp_path, ["orient", "exit", "noch was"])
    assert sl._soll_inaktiv_praefix("foo", str(p2)) is True
    # letzter Marker orient → kein __.
    p3 = _jsonl_marker(tmp_path, ["exit", "orient"])
    assert sl._soll_inaktiv_praefix("foo", str(p3)) is False
    # keine Marker-Zeile + neutraler Prompt → kein __.
    p4 = _jsonl_marker(tmp_path, ["foo", "bar"])
    assert sl._soll_inaktiv_praefix("foo", str(p4)) is False


def test_compute_live_label_prompt_exit_praefix(tmp_path, monkeypatch):
    # End-to-end über compute_live_label: prompt="exit" → Label mit __-Präfix.
    monkeypatch.delenv("CLAUDE_CODE_SESSION_ID", raising=False)
    p = _jsonl_marker(tmp_path, ["orient"], cwd="X:/01_Agent",
                      ts="2026-01-15T20:46:00Z")
    lbl = sl.compute_live_label(jsonl=str(p), prompt="exit")
    assert lbl.startswith("__main | 2026-01-15 21:46")


def test_compute_live_label_ohne_prompt_kein_praefix(tmp_path, monkeypatch):
    # Regression: heutige Aufrufer OHNE prompt → nie __ (auch wenn JSONL exit).
    monkeypatch.delenv("CLAUDE_CODE_SESSION_ID", raising=False)
    p = _jsonl_marker(tmp_path, ["orient", "exit"], cwd="X:/01_Agent",
                      ts="2026-01-15T20:46:00Z")
    lbl = sl.compute_live_label(jsonl=str(p))
    assert not lbl.startswith("__")


# --- W-OC-ALLTAG-1: dünne Exposition --set-cwd (1:1 set_from_cwd) -----------

def test_cli_set_cwd_liefert_exakte_set_from_cwd_werte(capsys):
    # Der dünne Weg druckt GENAU den Rückgabewert von set_from_cwd — eine
    # Zeile, kein Label, keine Zeit, keine Initiative. W-ABBAU-11: nur der
    # Hauptordner heisst `main`; jeder andere Ordner (auch ein Ticket-Ordner) ist `??`.
    assert sl.main(["--set-cwd", "X:/01_Agent"]) == 0
    assert capsys.readouterr().out == "main\n"

    assert sl.main(["--set-cwd", "X:/Bau_System.worktrees/1009"]) == 0
    assert capsys.readouterr().out == "??\n"


def test_cli_set_cwd_unterordner_backslash_slash(capsys):
    # Robust gegen beide Slash-Stile und tiefere Pfade — exakt wie set_from_cwd.
    assert sl.main(["--set-cwd", r"X:\01_Agent\subdir"]) == 0
    assert capsys.readouterr().out == "main\n"

    assert sl.main(["--set-cwd", "X:/Bau_System/tools/sub/deep"]) == 0
    assert capsys.readouterr().out == "main\n"


def test_cli_set_cwd_unbekannt_leer(capsys):
    # Unbekanntes cwd → "??" (der echte Funktionswert, kein Sonderfall) —
    # auch für leere Eingabe; KEINE eigene Fehlerpolitik im dünnen Weg.
    assert sl.main(["--set-cwd", r"C:\Users\user"]) == 0  # benutzerpfad-ok: reine Zeichenketten-Zuordnung
    assert capsys.readouterr().out == "??\n"

    assert sl.main(["--set-cwd", ""]) == 0
    assert capsys.readouterr().out == "??\n"


def test_cli_set_cwd_kein_label_und_exit0(capsys):
    # Negative Kontrolle: KEIN vollständiges Live-Label (kein "|", keine Zeit),
    # Exit immer 0 — der Wert wird nur transportiert.
    assert sl.main(["--set-cwd", "X:/01_Agent"]) == 0
    out = capsys.readouterr().out
    assert out == "main\n"
    assert "|" not in out


# --- W-OC-TITEL-VOLLFORM-1: CLI-Flag --zeit-override -------------------------

def test_cli_zeit_override_landet_im_label(tmp_path, capsys, monkeypatch):
    # (a) --cwd + gültige ISO-UTC-Zeit → Label MIT Zeit-Feld in der Form
    #     `YYYY-MM-DD HH:MM` (UTC → Europe/Berlin; 20:39 UTC Sommerzeit +2 =
    #     22:39). Derselbe Zeitpunkt wie die Welle-Rauchprobe (Bauplan §9).
    monkeypatch.delenv("CLAUDE_CODE_SESSION_ID", raising=False)
    rc = sl.main(["--cwd", "X:/01_Agent",
                  "--zeit-override", "2026-09-16T20:39:00Z"])
    out = capsys.readouterr().out.strip()
    assert rc == 0
    assert out == "main | 2026-09-16 22:39"


def test_cli_ohne_zeit_override_ohne_zeit_feld(tmp_path, capsys, monkeypatch):
    # (b) Regression: ohne Flag → heutiges Verhalten, Label OHNE Zeit-Feld
    #     (keine Claude-JSONL da, kein sid → reine Set-Form).
    monkeypatch.delenv("CLAUDE_CODE_SESSION_ID", raising=False)
    rc = sl.main(["--cwd", "X:/01_Agent"])
    out = capsys.readouterr().out.strip()
    assert rc == 0
    assert out == "main"


def test_cli_zeit_override_unparsbar_failsoft(tmp_path, capsys, monkeypatch):
    # Bauplan-Randfall: unparsbare Zeit → fail-soft wie heute, Zeit-Feld
    # entfällt anmutig (KEINE neue Validierungslogik — _berlin_time → None).
    monkeypatch.delenv("CLAUDE_CODE_SESSION_ID", raising=False)
    rc = sl.main(["--cwd", "X:/01_Agent",
                  "--zeit-override", "kaputt-kein-iso"])
    out = capsys.readouterr().out.strip()
    assert rc == 0
    assert out == "main"

# W-ABBAU-11 (#1009): Tests dieser Datei abgemeldet, Grund in der Commit-Zeile `Test-entfernt:`.


def test_set_from_cwd_verschachtelter_ticket_ordner_ist_nicht_main():
    """#3202: Orca nestWorkspaces `<X>.worktrees/<Repo>/<nr>`: das Repo-Segment ist kein main."""
    assert sl.set_from_cwd(r"C:\ks\Bau_System.worktrees\Bau_System\3589") == "??"
    assert sl.set_from_cwd(r"C:\ks\Bau_System") == "main"

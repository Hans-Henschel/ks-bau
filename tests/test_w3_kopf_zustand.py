"""W3: echter Git-Verlauf, Kopf-Leser und Landen-Bausteine; Netz bleibt Attrappe."""
import json
import subprocess
import types
from pathlib import Path

import docwacht_bauplan_waechter as dw
import gate_vorflug as gv
import herzschlag
import hygiene_checks as hc
import papier_check as pc
import plan_fingerprint
import pytest
import schliessen_gegenprobe as sg
import test_schlank_w3_landen as _landen
import ticket_sitzung as ts
from start_hilfe import verborgen_kwargs
from test_schlank_w3_landen import ticket, tool
from _ort_hilfe import wurzeln as _ort_wurzeln  # noqa: E402
VORHABEN = _ort_wurzeln.REL_VORHABEN
ARCHIV = _ort_wurzeln.ARCHIV_ORDNER

welt = _landen.welt

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="Echte Git-Historie und Landen-Commit im Wegwerf-Repo prüfen Zählung und Ersatz-Bytes.",
    zustaendig="ticket-3190",
)


def git(root, *args):
    # 30 s: großzügiger Test-Deckel für lokale Git-Kinder (H6), Hänger wird rot.
    return subprocess.run(["git", *args], cwd=root, check=True, capture_output=True,
                          text=True, encoding="utf-8", stdin=subprocess.DEVNULL,
                          timeout=30, **verborgen_kwargs()).stdout.strip()


@pytest.fixture
def repo(tmp_path):
    git(tmp_path, "init", "-b", "main")
    # Identität je Commit-Aufruf, keine Benutzer-/Repo-Konfiguration ändern.
    return tmp_path


def commit(root, nachricht):
    git(root, "add", ".")
    git(root, "-c", "user.name=W3-Test", "-c", "user.email=w3@example.invalid",
        "commit", "-m", nachricht)
    return git(root, "rev-parse", "HEAD")


def papier(status="📋", code=None, ticket=3190, extra=""):
    herkunft = f" · **Code-Stand:** `{code}`" if code else ""
    return (f"> ⬆ **Übersicht:** [Ticket](https://example.invalid/{ticket})\n\n"
            f"# BAUPLAN — Test\n\n**Stand:** 2020-01-01{herkunft} · **Bearbeiter:** Test "
            f"· **Ticket:** #{ticket}{extra}\n\n## Hans-Übersicht\n\n"
            "| Welle | Was sie tut (in einfach) | notwendigkeit | Status |\n"
            "|---|---|---|---|\n"
            + "".join(f"| E{i} | Ein Satz | muss | {s} |\n" for i, s in enumerate(status.split(",")))
            + "\n## EBENE B\n\nscripts/a.py tests/neu.py docs/fehlt.md\n")


@pytest.mark.parametrize("typ", ["hauptplan", "wellenbauplan"])
def test_e1_kopf_gemeinsame_leser(repo, typ):
    (repo / "a").write_text("basis", encoding="utf-8")
    sha = commit(repo, "Basis")
    ziel = repo / "BAUPLAN_Neu.md"
    kw = {"hauptplan": str(repo / "BAUPLAN_Haupt.md"), "kernziele": "Z1"} if typ == "wellenbauplan" else {}
    if typ == "wellenbauplan":
        from test_docwacht_bauplan_waechter import haupt_text
        (repo / "BAUPLAN_Haupt.md").write_text(haupt_text(), encoding="utf-8")
    rc, meldung = gv.write_skelett(typ, str(ziel), str(repo), ticket=3190, **kw)
    assert rc == 0, meldung
    text = ziel.read_text(encoding="utf-8")
    assert f"**Code-Stand:** `{sha[:9]}`" in text
    assert "**Geltung/Zustand:** siehe [Ticket #3190]" in text
    assert gv.ticket_nummern(text) == [3190]
    assert gv.planform_tor_defekte(text, str(ziel)) == ([], None)
    assert not [b for b in dw._check_k(text, str(ziel)) if "Kopfzeile" in b["detail"]]
    if typ == "wellenbauplan":
        assert gv.wellen_hauptplan(text, str(ziel)) is not None


@pytest.mark.parametrize("pfad,veraltet", [(f"{VORHABEN}/test/3190-test/BAUPLAN_X.md", False),
                                        (f"{VORHABEN}/test/3190-test/MEMO_X.md", True), (None, True)])
@pytest.mark.parametrize("geltung", ["", " · **Geltung/Zustand:** siehe Ticket"])
def test_e1_altes_datum_nur_fuer_nichtplaene(pfad, veraltet, geltung):
    text = "**Stand:** 2020-01-01" + geltung + "\n\n"
    assert any(t == "Stand-veraltet" for t, _ in hc.check_stand_1line(text, pfad=pfad)) == veraltet


def test_e1_sauber_altplan_und_memo(tmp_path):
    for name, block in [("BAUPLAN_X.md", False), ("MEMO_X.md", True)]:
        path = tmp_path / f"{VORHABEN}/test/3190-test" / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("**Stand:** 2020-01-01\n\n", encoding="utf-8")
        befunde = gv.check_sauber(str(path), str(tmp_path))
        assert any(b["check"] == "sauber:stand" and b["severity"] == "block" for b in befunde) == block


def test_e1_git_fehlt_laut(tmp_path, monkeypatch):
    def fehlt(*a, **kw):
        raise FileNotFoundError("git fehlt")
    monkeypatch.setattr(gv.subprocess, "run", fehlt)
    path = tmp_path / "BAUPLAN_Neu.md"
    rc, meldung = gv.write_skelett("hauptplan", str(path), str(tmp_path), ticket=3190)
    assert rc == 0
    assert "Code-Stand nicht ermittelbar" in meldung
    assert "`<Code-Stand>`" in path.read_text(encoding="utf-8")


@pytest.mark.parametrize("status,erwartet", [("✅", "gebaut"), ("✅,📋", "offen"),
                                           ("⏸", "offen"), ("✅,⭕", None), ("", "offen")])
def test_e2_zustand_automatisch(status, erwartet, monkeypatch, capsys, tmp_path):
    text = papier(status)
    (tmp_path / "BAUPLAN_X.md").write_text(text, encoding="utf-8")
    stand = {"fremd": False, "papiere": {}, "plaene": {"BAUPLAN_X.md": {
        "text": text, "offen": pc.offene_etappen(text), "zeichen": pc.etappen_zeichen(text)}},
        "zustand_optionen": {}}
    monkeypatch.setattr(ts, "_wieder_ticket_lesen", lambda *a: ({"comments": []}, None))
    zeilen = ts._zustand_landen(tmp_path, "3190", stand)
    assert zeilen == ([] if erwartet is None else [f"Zustand: BAUPLAN_X.md · {erwartet}"])
    if erwartet is None:
        assert "nicht automatisch gesetzt" in capsys.readouterr().out


def test_e2_leser_nie_stand_notiz():
    kommentare = [{"body": "LANDE-TELEMETRIE\nZustand: BAUPLAN_X.md · offen"},
                  {"body": "LANDE-TELEMETRIE\nZustand: BAUPLAN_X.md · gebaut"},
                  {"body": "## Stand\nZustand: BAUPLAN_X.md · offen"},
                  {"body": "Zustand: BAUPLAN_Alt.md · ersetzt durch https://example.invalid/neu"}]
    assert ts._zustand_lesen(kommentare) == {
        "BAUPLAN_X.md": "gebaut", "BAUPLAN_Alt.md": "ersetzt durch https://example.invalid/neu"}


def test_e2_nie_zurueck_explizit_je_plan(monkeypatch):
    text = papier()
    plan = {"text": text, "offen": pc.offene_etappen(text), "zeichen": pc.etappen_zeichen(text)}
    stand = {"fremd": False, "papiere": {}, "plaene": {"BAUPLAN_X.md": plan, "BAUPLAN_Y.md": plan},
             "zustand_optionen": {}}
    monkeypatch.setattr(ts, "_wieder_ticket_lesen", lambda *a: ({"comments": [
        {"body": "LANDE-TELEMETRIE\nZustand: BAUPLAN_X.md · gebaut\nZustand: BAUPLAN_Y.md · gebaut"}]}, None))
    assert ts._zustand_landen(Path.cwd(), "3190", stand) == []
    stand["zustand_optionen"] = ts._zustand_optionen(["BAUPLAN_X.md=offen"], stand["plaene"])
    assert ts._zustand_landen(Path.cwd(), "3190", stand) == ["Zustand: BAUPLAN_X.md · offen"]
    for wert in ["offen", "BAUPLAN_Fremd.md=gebaut", "BAUPLAN_X.md=ersetzt"]:
        with pytest.raises(ValueError):
            ts._zustand_optionen([wert], stand["plaene"])


def test_e2_fremd_und_netzfehler(monkeypatch, capsys):
    monkeypatch.setattr(ts, "_wieder_ticket_lesen", lambda *a: (None, "Netz kaputt"))
    assert ts._zustand_landen(Path.cwd(), "3190", {"fremd": True}) == []
    assert ts._zustand_landen(Path.cwd(), "3190", {"fremd": False, "plaene": {"BAUPLAN_X.md": {}}}) == []
    assert "Netz kaputt" in capsys.readouterr().out


@pytest.fixture
def verlauf(repo):
    (repo / "scripts").mkdir()
    (repo / "scripts/a.py").write_text("a=0\n", encoding="utf-8")
    code = commit(repo, "Basis")
    git(repo, "update-ref", "refs/remotes/origin/main", code)
    return repo, code


def test_e3_git_zaehlt_neu_eigene_fremde_und_zweig(verlauf):
    root, code = verlauf
    dateien = ["scripts/a.py", "tests/neu.py", "docs/fehlt.md"]
    assert ts._commits_seit_stand(root, code, dateien, [3190]) == (0, 0, 0, 1, 2)
    (root / "tests").mkdir()
    (root / "tests/neu.py").write_text("b=0\n", encoding="utf-8")
    commit(root, "Ticket #3190: eigene neue Datei")
    (root / "scripts/a.py").write_text("a=1\n", encoding="utf-8")
    fremd = commit(root, "Ohne Ticketnummer")
    git(root, "update-ref", "refs/remotes/origin/main", fremd)
    (root / "scripts/a.py").write_text("a=2\n", encoding="utf-8")
    commit(root, "Ticket #31900: nur Zweig")
    assert ts._commits_seit_stand(root, code, dateien, [3190]) == (1, 1, 1, 2, 1)


def test_e3_code_auf_zweig_vorher_nicht_zaehlen(verlauf):
    root, _ = verlauf
    (root / "scripts/a.py").write_text("a=1\n", encoding="utf-8")
    code = commit(root, "Zweig vor Plan")
    assert ts._commits_seit_stand(root, code, ["scripts/a.py"], [3190])[:3] == (0, 0, 0)
    (root / "scripts/a.py").write_text("a=2\n", encoding="utf-8")
    commit(root, "Zweig nach Plan")
    assert ts._commits_seit_stand(root, code, ["scripts/a.py"], [3190])[:3] == (0, 0, 1)


def test_e3_unaufloesbar_origin_fehlt_budget(verlauf):
    root, code = verlauf
    with pytest.raises(ValueError, match="nicht auflösbar"):
        ts._commits_seit_stand(root, "deadbeef", ["scripts/a.py"], [3190])
    with pytest.raises(TimeoutError):
        ts._commits_seit_stand(root, code, ["scripts/a.py"], [3190], deadline=0)
    git(root, "update-ref", "-d", "refs/remotes/origin/main")
    with pytest.raises(ValueError):
        ts._commits_seit_stand(root, code, [], [3190])


def test_e3_planpfade_mit_umlauten_werden_nicht_git_quotiert(verlauf):
    root, code = verlauf
    rel = f"{VORHABEN}/prüfung/3190-test/BAUPLAN_Änderung.md"
    path = root / rel
    path.parent.mkdir(parents=True)
    text = papier(code=code)
    path.write_text(text, encoding="utf-8")
    commit(root, "Ticket #3190: Plan mit Umlautpfad")
    # Git-Standard core.quotePath=true muss ohne Änderung der Git-Konfiguration
    # funktionieren: kein gequoteter Anzeigename darf als Dateipfad gelesen werden.
    assert ts._plaene_des_tickets(root, "3190") == {rel: text}
    zeilen = ts._plan_alter_zeilen(root, "3190", {"comments": []}, True)
    assert len(zeilen) == 1 and "Plan: BAUPLAN_Änderung.md" in zeilen[0]
    assert "Pläne nicht lesbar" not in zeilen[0]


def test_e3_alle_plaene_alt_archiv_fetch_und_einfrieren(verlauf, monkeypatch):
    root, code = verlauf
    pfade = []
    for i in range(10):
        path = root / (f"{ARCHIV}/vorhaben" if i == 9 else f"{VORHABEN}/test/3190-test") / f"BAUPLAN_{i}.md"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(papier(code=code if i else None), encoding="utf-8")
        pfade.append(path)
    commit(root, "Pläne")
    vorher = [p.read_bytes() for p in pfade]
    planliste = [p.relative_to(root).as_posix() for p in pfade]
    fp = plan_fingerprint.plan_fingerprint(str(root), planliste)
    abrufe = []

    def mit_abrufspur(cmd, *a, **kw):
        if cmd[:3] == ["git", "fetch", "origin"]:
            abrufe.append(cmd)
        return subprocess.run(cmd, *a, **{**kw, **verborgen_kwargs()})

    monkeypatch.setattr(ts, "subprocess", types.SimpleNamespace(**{**vars(subprocess), "run": mit_abrufspur}))
    monkeypatch.setattr(ts, "PLAN_ZAEHL_BUDGET", 0)
    daten = {"comments": [{"body": "Zustand: BAUPLAN_9.md · ersetzt durch https://example.invalid/neu"}]}
    kurz = ts._plan_alter_zeilen(root, "3190", daten, True)
    assert len(kurz) == 10
    assert "Gültigkeit ungeprüft" in kurz[1]  # Archiv ist lexikalisch zuerst.
    assert sum("Zählung ausgelassen" in z for z in kurz) == 9
    assert "Papier liegt im Archiv" in kurz[0]
    assert "ersetzt durch https://example.invalid/neu" in kurz[0]
    assert abrufe == []
    voll = ts._plan_alter_zeilen(root, "3190", daten, False)
    assert len(voll) == 10 and not any("Zählung ausgelassen" in z for z in voll)
    assert all("Abruf fehlgeschlagen" in z for z in voll)
    assert len(abrufe) == 1
    assert [p.read_bytes() for p in pfade] == vorher
    assert plan_fingerprint.plan_fingerprint(str(root), planliste) == fp


def test_e6_maschinenzeile_enge_abgrenzung():
    text = "Zustand: BAUPLAN_Alt.md · ersetzt durch https://example.invalid/neu"
    assert not sg._inhaltlich([text])
    assert herzschlag._ist_maschine(text)
    assert sg._inhaltlich(["Zustand: bitte prüfen"])
    assert not herzschlag._ist_maschine("Zustand: bitte prüfen")


def test_e6_hinweis_bytegleich_idempotent_und_kommentar(verlauf, monkeypatch):
    root, _ = verlauf
    ordner = root / f"{VORHABEN}/test/3190-test"
    ordner.mkdir(parents=True)
    alt, neu = ordner / "BAUPLAN_Alt.md", ordner / "BAUPLAN_Neu.md"
    alt.write_bytes(papier(ticket=3190).replace("\n", "\r\n").encode("utf-8"))
    alt_rel, neu_rel = alt.relative_to(root).as_posix(), neu.relative_to(root).as_posix()
    neu_text = papier(extra=f" · **Ersetzt:** `{alt_rel}`")
    neu.write_text(neu_text, encoding="utf-8")
    commit(root, "Pläne")
    vorher = alt.read_bytes()
    fp_alt = plan_fingerprint.plan_fingerprint(str(root), [alt_rel])
    fp_neu = plan_fingerprint.plan_fingerprint(str(root), [neu_rel])
    stand = {"fremd": False, "papiere": {}, "plaene": {neu_rel: {"text": neu_text}}}
    kopf = git(root, "rev-parse", "HEAD")
    assert ts._ersatz_landen(root, "3190", stand, nur_pruefen=True)
    assert alt.read_bytes() == vorher and git(root, "rev-parse", "HEAD") == kopf
    # Commit-Naht bleibt echt, Identität wird per Umgebung nur im Test gesetzt.
    monkeypatch.setenv("GIT_AUTHOR_NAME", "Test")
    monkeypatch.setenv("GIT_AUTHOR_EMAIL", "test@example.invalid")
    monkeypatch.setenv("GIT_COMMITTER_NAME", "Test")
    monkeypatch.setenv("GIT_COMMITTER_EMAIL", "test@example.invalid")
    jobs = ts._ersatz_landen(root, "3190", stand)
    nachher = alt.read_bytes()
    assert b"**Ersetzt durch:**" in nachher
    assert b"".join(z for z in nachher.splitlines(keepends=True) if b"**Ersetzt durch:**" not in z) == vorher
    assert neu.read_text(encoding="utf-8") == neu_text
    assert plan_fingerprint.plan_fingerprint(str(root), [alt_rel]) != fp_alt
    assert plan_fingerprint.plan_fingerprint(str(root), [neu_rel]) == fp_neu
    assert ts._ersatz_landen(root, "3190", stand) == jobs
    assert alt.read_bytes() == nachher
    ts._ersatz_landen(root, "3191", stand)  # Gleicher Link, anderer Auslöser: keine zweite Zeile.
    assert alt.read_bytes() == nachher
    gesendet = []
    monkeypatch.setattr(ts, "_wieder_ticket_lesen", lambda *a: ({"comments": []}, None))
    monkeypatch.setattr(ts, "_issue_kommentar", lambda nr, text, **kw: gesendet.append((nr, text)) or True)
    ts._ersatz_kommentare(jobs + jobs)
    assert len(gesendet) == 1 and gesendet[0][0] == 3190
    assert "/blob/main/" in gesendet[0][1]


def test_e6_probe_alter_formmangel(verlauf, monkeypatch):
    root, _ = verlauf
    alt = root / f"{VORHABEN}/test/3190-test/BAUPLAN_Alt.md"
    alt.parent.mkdir(parents=True)
    alt.write_text(papier(), encoding="utf-8")  # Bekannte fehlende Kurzfelder/Legende.
    basis = commit(root, "Alter Plan")
    git(root, "update-ref", "refs/remotes/origin/main", basis)
    assert dw.docwacht_tor([str(alt)], "abschluss", root=str(root), schreiben=False)[0] == "halt"
    zeilen = alt.read_text(encoding="utf-8").splitlines(keepends=True)
    zeilen.insert(1, "> ⚠ **Ersetzt durch:** [BAUPLAN_Neu.md](BAUPLAN_Neu.md) (Ticket #3190) — dieses Papier ist eine Momentaufnahme und wird nicht mehr nachgezogen.\n")
    alt.write_text("".join(zeilen), encoding="utf-8")
    # Probe zeigt vor dem Wurzel-Fix den Alt-Halt. Danach nur dieser Diff frei.
    assert dw.docwacht_tor([str(alt)], "abschluss", root=str(root), schreiben=False)[0] == "weiter"
    assert dw.nur_ersatz_hinweis(str(alt), basis, str(root))
    monkeypatch.setattr(pc, "REPO_ROOT", str(root))
    monkeypatch.setattr(pc, "DOCS", str(root / f"{VORHABEN}"))
    monkeypatch.setattr(pc, "check_f6", lambda: ("skip", "Netz im Probe-Repo aus", []))
    # Genau die beiden Konsumenten aus ks-papier und ks-vortest, keine Ersatz-Prüfung.
    assert pc.main(["--gate", "--files", str(alt)]) == 0
    alt.write_text("".join(zeilen) + "Weitere Inhaltsänderung\n", encoding="utf-8")
    assert dw.docwacht_tor([str(alt)], "abschluss", root=str(root), schreiben=False)[0] == "halt"
    assert pc.main(["--gate", "--files", str(alt)]) == 2

    # #6065 Runde 11: Paar-Suche darf den nur ersetzten Hauptplan nicht anfassen.
    from test_docwacht_bauplan_waechter import paar
    h, w = paar(root, f"{VORHABEN}/test/3190-paar")
    basis = commit(root, "Planpaar")
    git(root, "update-ref", "refs/remotes/origin/main", basis)
    zeilen = h.read_text(encoding="utf-8").splitlines(keepends=True)
    zeilen.insert(0, "> ⚠ **Ersetzt durch:** [BAUPLAN_Neu.md](BAUPLAN_Neu.md) (Ticket #3190) — dieses Papier ist eine Momentaufnahme und wird nicht mehr nachgezogen.\n")
    h.write_text("".join(zeilen), encoding="utf-8")
    assert dw.nur_ersatz_hinweis(str(h), basis, str(root))
    erg, meldungen = dw.docwacht_tor([str(h), str(w)], "abschluss", root=str(root), schreiben=False)
    assert erg == "weiter", meldungen
    assert meldungen[-1].startswith(dw.MELDE_PRAEFIX), meldungen
    schluss = meldungen[-1].replace("\\", "/")
    assert h.as_posix() not in schluss, meldungen  # Nur die Welle ist angefasst.
    assert w.as_posix() in schluss, meldungen
    assert any("R8" in z and h.name in z for z in meldungen[:-1])
    # Ein ausgefallener Vorfilter nimmt ein Papier dagegen nie aus dem Scope.
    original = dw.nur_ersatz_hinweis
    def kaputt(pfad, *a, **k):
        if Path(pfad) == h:
            raise LookupError("Probe Ersatzfilter")
        return original(pfad, *a, **k)
    monkeypatch.setattr(dw, "nur_ersatz_hinweis", kaputt)
    erg, meldungen = dw.docwacht_tor([str(h), str(w)], "abschluss", root=str(root), schreiben=False)
    assert erg == "nicht_geprueft", meldungen
    assert any("Probe Ersatzfilter" in z for z in meldungen)


def test_e6_fehlender_altplan_und_neu_ohne_feld_laut(verlauf, capsys):
    root, _ = verlauf
    rel = f"{VORHABEN}/test/3190-test/BAUPLAN_Neu.md"
    neu = root / rel
    neu.parent.mkdir(parents=True)
    text = papier(extra=f" · **Ersetzt:** `{VORHABEN}/test/3190-test/BAUPLAN_Fehlt.md`")
    neu.write_text(text, encoding="utf-8")
    stand = {"fremd": False, "papiere": {}, "plaene": {rel: {"text": text}}}
    assert ts._ersatz_landen(root, "3190", stand) == []
    assert "Ersatz-Hinweis nicht gesetzt" in capsys.readouterr().out
    neu.write_text(papier(), encoding="utf-8")
    git(root, "add", "--", rel)
    assert ts._ersatz_landen(root, "3190", stand, nur_pruefen=True) == []
    assert "kein `Ersetzt:` im Kopf" in capsys.readouterr().out
    stand["fremd"] = True
    assert ts._ersatz_landen(root, "3190", stand) == []


@pytest.mark.parametrize("haupt,welle", [("📋", "✅"), ("✅", "📋")])
def test_e8_echtes_tor_meldet_nur_hinweis(tmp_path, haupt, welle):
    from test_docwacht_bauplan_waechter import VORHABEN, paar

    h, w = paar(tmp_path, VORHABEN, haupt_status=haupt, welle_status=welle)
    ergebnis, zeilen = dw.docwacht_tor([str(h), str(w)], "abschluss", root=str(tmp_path), schreiben=False)
    assert ergebnis == "weiter", zeilen
    assert any("R8" in z for z in zeilen)


def test_e2_e5_echter_landen_weg_mit_gh_attrappe(welt):
    """Konsumenten-Probe: CLI, Auswahl eigener Pläne, PR-Weg und Kommentar wirklich fahren."""
    w = welt
    ordner = ticket(w)
    fake = w["tmp"] / "fake_gh.py"
    text = fake.read_text(encoding="utf-8")
    marker = 'elif argv[:2] == ["issue", "view"]:'
    assert text.count(marker) == 1
    fake.write_text(text.replace(marker,
        'elif argv[:2] == ["issue", "comment"]:\n'
        '    body = body_text()\n'
        '    s.setdefault("landekommentare", []).append(body)\n'
        '    s.setdefault("issues", {}).setdefault(argv[2], {}).setdefault("comments", []).append({"body": body})\n'
        + marker), encoding="utf-8")
    rel = f"{VORHABEN}/test/42-test/BAUPLAN_X.md"
    plan = ordner / rel
    plan.parent.mkdir(parents=True)
    plan.write_text(papier(ticket=42), encoding="utf-8")
    commit(ordner, "Ticket #42: Plan")
    # #5625: neuer Bauplan braucht beim Landen einen Kontra-Kommentar am Ticket.
    import pruef_zeilen as pz
    vermerk = pz.baue_kommentar(
        station="kontra", pruef_kennung="k1", fingerabdruck="a" * 64,
        plan_paare=[(rel, pz.inhalt_hash(plan.read_text(encoding="utf-8")))],
        urteile=[("claude/m", "GO")], fundstelle="k.log", einwaende=[], fuellstand="10 % · test")
    stand = (json.loads(w["state"].read_text(encoding="utf-8")) if w["state"].exists()
             else {"prs": [], "calls": [], "merges": []})
    stand.setdefault("issues", {}).setdefault("42", {})["comments"] = [
        {"url": "https://github.com/o/r/issues/42#issuecomment-1", "body": vermerk}]
    w["state"].write_text(json.dumps(stand), encoding="utf-8")
    vorher = plan.read_bytes()
    kopf = git(ordner, "rev-parse", "HEAD")
    vorschau = tool(w, "landen", "42", "--nur-pruefen", "--zustand", rel + "=gebaut", echt=True)
    assert vorschau.returncode == 0, vorschau.stdout + vorschau.stderr
    assert plan.read_bytes() == vorher and git(ordner, "rev-parse", "HEAD") == kopf
    assert not json.loads(w["state"].read_text(encoding="utf-8")).get("landekommentare")
    gelandet = tool(w, "landen", "42", "--zustand", rel + "=gebaut", echt=True)
    assert gelandet.returncode in (0, 4), gelandet.stdout + gelandet.stderr
    kommentare = json.loads(w["state"].read_text(encoding="utf-8"))["landekommentare"]
    lande = next(k for k in kommentare if k.startswith("LANDE-TELEMETRIE"))
    assert lande.splitlines()[1] == "Zustand: BAUPLAN_X.md · gebaut"

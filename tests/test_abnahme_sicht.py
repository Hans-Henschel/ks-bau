"""W17-1 Abnahme-Sperre: echtes Wegwerf-Git-Repo mit Merge-Commits, Fake-gh, kein Netz.

Faengt: Sichtbar-Regel, Urteil ueber die Kommentare, Einhaengung in `ende` und FERTIG, Ausfall.
Faengt nicht: die Echtheit des "ja" und von "Nicht gezeigt".
"""
import io
import json
import os
import re
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

import abnahme_sicht as ab
import nachzug
import ticket_sitzung
import welle_merge
from scripts import orca_ticket as ot
from test_orca_ticket import run
import test_schliessen_praxis_lauf as praxis_tests

welt = praxis_tests.welt                                     # Fixture des Schliess-Wegs
_ordnerlos = praxis_tests._ordnerlos
_ECHT = subprocess.run
NR = "2118"


def git(repo, *args, datum=None):
    env = {**os.environ, "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.invalid",
           "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@example.invalid",
           "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1"}
    if datum:
        env["GIT_AUTHOR_DATE"] = env["GIT_COMMITTER_DATE"] = datum
    # V2: je Test ein eigenes Repo (kein session-Aufbau), weil die Tests weitere Landungen hineinschreiben.
    p = _ECHT(["git", *args], cwd=str(repo), capture_output=True, text=True, encoding="utf-8",
              env=env, check=True, timeout=60, stdin=subprocess.DEVNULL)
    return p.stdout


def neues_repo(pfad):
    pfad.mkdir(parents=True)
    git(pfad, "init", "-q", "-b", "main")
    git(pfad, "commit", "-q", "--allow-empty", "-m", "Anfang", datum="2026-01-01T00:00:00Z")
    git(pfad, "update-ref", "refs/remotes/origin/main", "HEAD")
    return pfad


def landen(repo, nr, pr, datei, datum, quelle=None):
    git(repo, "checkout", "-q", "-b", f"ticket/{nr}-x{pr}")
    ziel = repo / datei
    ziel.parent.mkdir(parents=True, exist_ok=True)
    if quelle:
        git(repo, "mv", quelle, datei)
    else:
        ziel.write_text(str(pr), encoding="utf-8")
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "Bau", datum=datum)
    git(repo, "checkout", "-q", "main")
    git(repo, "merge", "-q", "--no-ff", "-m",
        f"Merge pull request #{pr} from beispiel/ticket/{nr}-x{pr}", f"ticket/{nr}-x{pr}", datum=datum)
    git(repo, "update-ref", "refs/remotes/origin/main", "HEAD")


def zeile(nr=NR, pr=56, ja="ja, passt", nicht="keine", kachel=("Sagt: a", "Tue: b", "Laie: c"),
          kopf=None, rest=()):
    return "\n".join([
        kopf or f"ABNAHME COCKPIT #{nr} stand=ks-bau#{pr}",
        f"Ja: „{ja}“ · 2026-02-02 · Chat ticket-{nr}",
        "Foto: foto.png, Stand mit Live-Daten nach der Landung",
        "Kachel: Lage", *kachel, f"Nicht gezeigt: {nicht}", *rest])


def kom(text, zeit="2026-02-03T00:00:00Z"):
    return {"body": text, "createdAt": zeit}


def pruefen(repo, kommentare, nr=NR):
    return ab.pruefen(nr, lambda *a: git(repo, *a), lambda: kommentare)


@pytest.fixture
def repo(tmp_path):
    r = neues_repo(tmp_path / "bau")
    landen(r, NR, 56, "tools/cockpit/kachel.py", "2026-02-01T00:00:00Z")
    return r


def test_sichtbar_regel(tmp_path):
    for pfad in ("tools/cockpit/a.html", "tools/cockpit/u/b.py", "scripts/cockpit_daten.py",
                 "config/uebersetzer_freigabe.json"):
        assert ab.sichtbar(pfad), pfad
    for pfad in ("tools/cockpit/x_start.py", "scripts/cockpit_start.py", "scripts/cockpit_umstellen.py",
                 "tools/cockpit/pruefen_e15.py", "tools/cockpit/messung_detailseiten.py",
                 "tools/cockpit/vergleich_a.py", "scripts/nachzug.py", "scripts/u/cockpit_a.py",
                 "config/x.json", "docs/tools/cockpit/a.md"):
        assert not ab.sichtbar(pfad), pfad
    r = neues_repo(tmp_path / "still")
    landen(r, NR, 1, "scripts/nachzug.py", "2026-02-01T00:00:00Z")

    def nie():
        raise AssertionError("ohne sichtbare Landung wird nichts gelesen")

    assert ab.pruefen(NR, lambda *a: git(r, *a), nie) is None


def test_nummern_praefix_trifft_nicht(tmp_path):
    r = neues_repo(tmp_path / "bau")
    landen(r, "6117", 9, "tools/cockpit/a.py", "2026-02-01T00:00:00Z")
    assert pruefen(r, [], nr="61") is None
    assert "ks-bau#9" in pruefen(r, [], nr="6117")


def test_gueltige_abnahme_gibt_frei(repo):
    assert "ABNAHME COCKPIT #2118 stand=ks-bau#56" in pruefen(repo, [])
    marke = "\n\n<!-- ks-sitzung abc -->"
    assert pruefen(repo, [kom(zeile() + marke)]) is None
    ohne = "\n".join([f"ABNAHME COCKPIT #{NR} stand=ks-bau#56 ohne-sicht",
                      f"Ja: „ja“ · 2026-02-02 · Chat ticket-{NR}", "Grund: reine Reparatur"])
    assert pruefen(repo, [kom(ohne)]) is None
    assert pruefen(repo, [kom(zeile(ja="ja, kein Einwand"))]) is None
    # Kachel-, Sagt-, Tue- und Laie-Zeilen duerfen die verbotenen Wendungen tragen.
    assert pruefen(repo, [kom(zeile(rest=("Kachel: Halte-Tafel", "Sagt: vorläufig", "Tue: durch die Sitzung",
                                          "Laie: c")))]) is None
    import schliessen_gegenprobe
    assert zeile().startswith(schliessen_gegenprobe.MASCHINEN_ANFAENGE)


def test_mehrere_kacheln_ein_ja(repo):
    text = zeile(rest=("Kachel: Baum", "Sagt: a", "Tue: b", "Laie: c",
                       "Kachel: Uhr · Sätze: Chat ticket-2118"))
    assert pruefen(repo, [kom(text)]) is None
    # Jede Kachel zaehlt: eine halbe nach vollstaendigen sperrt.
    assert pruefen(repo, [kom(text + "\nKachel: Netz\nSagt: a")]) is not None


@pytest.mark.parametrize("kommentar", [
    kom(zeile(pr=55)),
    kom(zeile(), "2026-01-31T00:00:00Z"),
    kom(zeile(ja="passt so")),
    kom(zeile(ja="Nein, ich sage nicht ja")),
    kom(zeile(ja="jawohl")),
    kom(zeile(ja="ja, abgenommen durch die Sitzung")),
    kom(zeile(ja="ja, vorläufig")),
    kom(zeile(ja="ja, Halte-Tafel abnahme=aus")),
    kom(zeile(rest=("abgenommen durch die Sitzung",))),
    kom(zeile(nr="999")),
    kom(zeile(kachel=("Sagt: a",))),
    kom(zeile(nicht="Uhr")),
    kom(zeile().replace("Foto: foto.png, Stand mit Live-Daten nach der Landung\n", "")),
    kom(zeile().replace(" · 2026-02-02 · Chat ticket-2118", "")),
    kom(zeile().replace("Kachel: Lage", "Kachel:")),
    kom(zeile(rest=("Kachel:  · Sätze: Chat ticket-2118",))),
    kom(zeile(rest=("```",))),
    kom(zeile(rest=("Beispiel ~~~ Form",))),
], ids=["alter-stand", "vor-merge", "kein-ja", "verneint", "jawohl", "sitzung", "vorlaeufig", "tafel",
        "sitzung-eigene-zeile", "fremde-nummer","kachel-halb", "nicht-gezeigt", "ohne-foto", "ohne-datum",
        "kachel-leer", "kachel-leer-saetze", "codezaun", "tildenzaun"])
def test_ungueltige_abnahme_sperrt(repo, kommentar):
    assert "ABNAHME COCKPIT #2118 stand=ks-bau#56" in pruefen(repo, [kommentar])
    # Der juengste ABNAHME-Kommentar zaehlt: ein aelterer gueltiger rettet nicht.
    alt = kom(zeile(), "2026-02-01T12:00:00Z")
    neu = kom(kommentar["body"], "2026-02-04T00:00:00Z")
    if kommentar["createdAt"] > "2026-02-01T00:00:00Z":
        assert pruefen(repo, [alt, neu]) is not None


def test_neue_landung_entwertet_alte_abnahme(repo):
    assert pruefen(repo, [kom(zeile())]) is None
    landen(repo, NR, 77, "scripts/cockpit_daten.py", "2026-02-05T00:00:00Z")
    assert "stand=ks-bau#77" in pruefen(repo, [kom(zeile())])
    # Eine spaetere unsichtbare Landung entwertet nichts.
    landen(repo, NR, 78, "scripts/x.py", "2026-02-07T00:00:00Z")
    assert pruefen(repo, [kom(zeile(pr=77), "2026-02-06T00:00:00Z")]) is None
    # Aus dem Cockpit hinausverschoben ist auch eine sichtbare Aenderung.
    landen(repo, NR, 79, "scripts/verschoben.py", "2026-02-08T00:00:00Z", quelle="tools/cockpit/kachel.py")
    assert "stand=ks-bau#79" in pruefen(repo, [kom(zeile(pr=77), "2026-02-06T00:00:00Z")])


def _bau_git(welt, monkeypatch, repo):
    """Nur die Git-Grenze der Abnahme: `log` und `fetch` im ks-bau-Ordner gegen das Wegwerf-Repo."""
    alt = welt.git

    def neu(*args, **kw):
        if args[0] == "log":
            welt.calls.append(("git", *args))
            return SimpleNamespace(stdout=git(repo, *args), returncode=0)
        return alt(*args, **kw)

    monkeypatch.setattr(welt, "git", neu)


def _unberuehrt(welt):
    assert welt.effects == [] and welt.state == "OPEN"
    assert not [c for c in welt.calls if c[:3] in (("gh", "issue", "close"), ("gh", "issue", "comment"))]


@pytest.mark.parametrize("variante", ["ordner", "ordnerlos", "verworfen", "pruefen", "verworfen-zu"])
def test_ende_sperrt_in_allen_varianten(welt, repo, monkeypatch, capsys, variante):
    _bau_git(welt, monkeypatch, repo)
    erwartet = "ABNAHME COCKPIT #2118 stand=ks-bau#56"
    if variante == "ordner":
        assert run(welt, "--hans-wort", "ja") != 0
        assert erwartet in capsys.readouterr().err
    elif variante == "ordnerlos":
        _ordnerlos(welt, monkeypatch)
        welt.target.rmdir()
        with pytest.raises(ot.Abbruch, match="ABNAHME COCKPIT"):
            ot.ohne_ordner_beenden(welt, NR, "ja", False)
    elif variante == "verworfen-zu":
        # Fortsetzung eines geschlossenen, verworfenen Tickets raeumt wie heute; nur offene sperren.
        class Durch(Exception):
            pass

        def durch(*args, **kw):
            raise Durch

        for name, wert in (("_ordnerlos_weg", "alt"), ("worktrees", []), ("orca_eintrag_ohne_ordner", None),
                           ("_ticket_zweige", [])):
            monkeypatch.setattr(ot, name, lambda *a, _w=wert, **kw: _w)
        monkeypatch.setattr(ot, "verworfen_ablegen", durch)
        welt.kommentare.append(kom(f"<!-- ks-verworfen #{NR} x@y -->", "2026-12-04T00:00:00Z"))
        with pytest.raises(ot.Abbruch, match="ABNAHME COCKPIT"):
            ot._verworfen_ohne_ordner_markiert(welt, NR, "ja")
        welt.state = "CLOSED"
        with pytest.raises(Durch):
            ot._verworfen_ohne_ordner_markiert(welt, NR, "ja")
        # Der Zustand entscheidet, nicht die Marke: geschlossen ohne Marke raeumt ebenso.
        marke = welt.kommentare.pop()
        with pytest.raises(Durch):
            ot._verworfen_ohne_ordner_markiert(welt, NR, "ja")
        # Ordner noch da: derselbe Zustand entscheidet.
        monkeypatch.setattr(ot, "pruefen",
                            lambda *a, **kw: SimpleNamespace(urteil="ungelandet", zustand=welt.state))
        monkeypatch.setattr(ot, "ordner_sauber_pruefen", durch)
        ziel = ot.Ziel(welt.target, welt.zweig)
        with pytest.raises(Durch):
            ot._verwerfen_markiert(welt, ziel, "ja", [])
        welt.state = "OPEN"
        with pytest.raises(ot.Abbruch, match="ABNAHME COCKPIT"):
            ot._verwerfen_markiert(welt, ziel, "ja", [])
        welt.kommentare.append(marke)
    elif variante == "verworfen":
        frei, grund = ot.praxis_freigabe(welt, NR, ohne_ordner=True, verworfen=True)
        assert frei is False and erwartet in grund
    else:
        welt.calls.clear()
        assert erwartet in ot.praxis_vorschau(welt, NR, "OPEN")
        assert not [c for c in welt.calls if c[:2] == ("git", "fetch")]
    _unberuehrt(welt)
    welt.kommentare.append(kom(zeile(), "2026-12-05T00:00:00Z"))
    assert ot.praxis_lage(welt, NR).frei


@pytest.fixture
def hook(tmp_path, monkeypatch):
    ordner = tmp_path / "731"
    ordner.mkdir()
    (ordner / "Auftrag.md").write_text("\n".join([
        "## Rolle", "Ticket-Sitzung: x", "## Erster Schritt", "Planer: #732",
        "Starter-Ticket: #732", "Meldeweg: kommentar", ""]), encoding="utf-8")
    monkeypatch.setenv("KS_NACHZUG_MERK_ORDNER", str(tmp_path / "merk"))
    monkeypatch.setenv("KS_FREMD_ABLAGE", str(tmp_path / "ablage"))
    monkeypatch.delenv("KS_SELBSTLAUF_STILL", raising=False)
    monkeypatch.setattr(welle_merge, "_gh_befehl", lambda: ["fake-gh"])
    w = SimpleNamespace(reads=[], writes=[], gh_kaputt=False, kommentare=[
        kom("## Stand\nFertig: gebaut\nWartet auf Hans: Nichts")])

    def lauf(args, **kw):
        if args[0] == "git":
            return _ECHT(args, **kw)
        assert args[0] == "fake-gh", args
        if args[1:3] == ["issue", "comment"]:
            eingabe = kw.get("input") or ""          # Kommentar kommt seit #6418 AB-1 als Bytes
            w.writes.append([*args, eingabe.decode("utf-8") if isinstance(eingabe, bytes) else eingabe])
            return subprocess.CompletedProcess(args, 0, "", "")
        assert args[1:3] == ["issue", "view"], args
        w.reads.append(args)
        ticket = {"number": 731, "title": "Beispiel", "body": "", "labels": [], "state": "OPEN",
                  "comments": [{**k, "url": "https://github.com/example/project/issues/731#issuecomment-%d" % i}
                               for i, k in enumerate(w.kommentare, 1)]}
        return subprocess.CompletedProcess(args, int(w.gh_kaputt), json.dumps(ticket), "gh defekt")

    monkeypatch.setattr(nachzug.subprocess, "run", lauf)

    def bauen():
        r = neues_repo(ticket_sitzung.grundkopie_von(ticket_sitzung.WERKZEUG_PROJEKT))
        landen(r, "731", 56, "tools/cockpit/kachel.py", "2025-12-01T00:00:00Z")
        return r

    def bericht(capsys, text=None, **extra):
        text = text or ("FERTIG: gebaut\nErgebnis: gebaut\nBefunde: keine\n"
                        "Belege: https://github.com/example/project/pull/42")
        daten = dict(cwd=str(ordner), session_id="probe-731", last_assistant_message=text, **extra)
        monkeypatch.setattr(sys, "stdin", io.TextIOWrapper(
            io.BytesIO(json.dumps(daten).encode("utf-8")), encoding="utf-8"))
        assert nachzug.main(["--bericht"]) == 0
        aus = capsys.readouterr()
        return (json.loads(aus.out) if aus.out.strip() else {}), aus.err

    w.bauen, w.bericht = bauen, bericht
    return w


def test_fertig_erster_und_zweiter_durchlauf(hook, capsys):
    hook.bauen()
    aus, _ = hook.bericht(capsys)
    assert aus.get("decision") == "block", aus
    assert "ENTSCHEIDUNG:" in aus["reason"] and "stand=ks-bau#56" in aus["reason"]
    assert len(hook.reads) == 1 and not hook.writes
    aus, _ = hook.bericht(capsys, stop_hook_active=True)
    assert "decision" not in aus and "stand=ks-bau#56" in aus["systemMessage"]
    assert not hook.writes
    hook.kommentare.append(kom(zeile(nr="731")))
    hook.reads.clear()
    aus, _ = hook.bericht(capsys)
    assert aus.get("decision") != "block", aus
    assert hook.writes
    assert len([r for r in hook.reads if "number,title,body,comments,labels,state" in r]) == 1


def test_ausfall_ist_laut(hook, welt, tmp_path, monkeypatch, capsys):
    # (c) kein ks-bau-Klon: FERTIG geht mit Vorzeile hinaus, `ende` meldet Ausfall.
    aus, _ = hook.bericht(capsys)
    assert aus.get("decision") != "block", aus
    # Kurz (nur Ausnahmeart, keine wechselnden Zahlen) in der Meldung, voll nur im Protokoll.
    kurz = re.compile(r"^Abnahme ungeprüft: \w+$", re.M)
    assert any(kurz.search(chr(10).join(w)) for w in hook.writes), hook.writes
    assert re.search(r"Abnahme ungeprüft: \w+: .+", _)
    # Formfehler-Meldung traegt die Vorzeile: voll (Ticket-Kommentar) und kurz (Orca).
    orca = []
    with monkeypatch.context() as m:
        m.setattr(nachzug, "_starter", lambda ordner: ("x", None))
        m.setattr(nachzug, "_meldeweg", lambda ordner: None)
        m.setattr(nachzug, "_starter_ticket", lambda ordner: None)
        m.setattr(nachzug, "_melde_ziel", lambda ordner, cwd: (None, "kein GitHub-Eltern", None))
        m.setattr(nachzug, "_orca_senden", lambda starter, betreff, koerper: orca.append(koerper))
        vorher = len(hook.writes)
        hook.bericht(capsys, text="FERTIG: gebaut")
    assert orca and kurz.search(orca[0]) and "WARNUNG Formfehler" in orca[0], orca
    assert len(hook.writes) > vorher and kurz.search(chr(10).join(hook.writes[-1])), hook.writes

    def kaputt(*args, **kw):
        if args[0] == "log":
            raise ot.Abbruch("log kaputt")
        return alt(*args, **kw)

    alt = welt.git
    monkeypatch.setattr(welt, "git", kaputt)
    lage = ot.praxis_lage(welt, NR)
    assert lage.ausfall and not lage.frei and "Abnahme" in lage.grund
    # (b) sichtbare Landung belegt, Kommentare unlesbar: Fund.
    r = neues_repo(tmp_path / "b")
    landen(r, NR, 56, "tools/cockpit/a.py", "2026-02-01T00:00:00Z")

    def nicht_lesbar():
        raise ot.Abbruch("gh defekt")

    assert "Abnahme nicht lesbar, erneut versuchen" in ab.pruefen(NR, lambda *a: git(r, *a), nicht_lesbar)
    # Fetch scheitert: ein lokal belegter Fund sperrt trotzdem, ohne Fund bleibt es beim lauten Ausfall.
    lokal = [r]

    def ohne_fetch(*args, **kw):
        if args[0] == "fetch" and kw.get("cwd") == Path(welt.grundkopie_pfad(ticket_sitzung.WERKZEUG_PROJEKT)):
            raise ot.Abbruch("fetch kaputt")
        if args[0] == "log":
            return SimpleNamespace(stdout=git(lokal[0], *args), returncode=0)
        return alt(*args, **kw)

    monkeypatch.setattr(welt, "git", ohne_fetch)
    assert run(welt, "--hans-wort", "ja") != 0
    assert "Abnahme fehlt" in capsys.readouterr().err
    _unberuehrt(welt)
    lokal[0] = neues_repo(tmp_path / "leer")
    lage = ot.praxis_lage(welt, NR)
    assert lage.ausfall and not lage.frei and "Abnahme: fetch kaputt" in lage.grund, lage.grund
    hook.bauen()
    # Merker ohne Vorzeile: derselbe Bericht geht nach behobenem Ausfall nicht ein zweites Mal hinaus.
    hook.kommentare.append(kom(zeile(nr="731")))
    vorher = len(hook.writes)
    aus, _ = hook.bericht(capsys)
    assert aus.get("decision") != "block" and len(hook.writes) == vorher, hook.writes[vorher:]
    hook.kommentare.pop()
    hook.gh_kaputt = True
    hook.writes.clear()
    aus, _ = hook.bericht(capsys, stop_hook_active=False)
    assert aus.get("decision") == "block" and "Abnahme nicht lesbar" in aus["reason"], aus
    assert "FERTIG erneut melden" in aus["reason"] and "ENTSCHEIDUNG" not in aus["reason"], aus
    assert not hook.writes
    # Git laeuft in die Zeitgrenze: die Beleg-Pruefung eines Repo-Pfads passt noch in die Frist.
    takt = [100.0]
    echt = nachzug.subprocess.run

    def haengt(args, **kw):
        if args[:2] == ["git", "log"]:
            takt[0] += kw["timeout"] + 0.1  # 0,1 s Abbruch des Kindprozesses
            raise subprocess.TimeoutExpired(args, kw["timeout"])
        if args[:2] == ["git", "cat-file"]:
            return subprocess.CompletedProcess(args, 0, "blob\n", "")
        return echt(args, **kw)

    monkeypatch.setattr(nachzug, "_monotonic", lambda: takt[0])
    monkeypatch.setattr(nachzug.subprocess, "run", haengt)
    hook.gh_kaputt = False
    aus, fehler = hook.bericht(capsys, text="FERTIG: Frist\nErgebnis: gebaut\nBefunde: keine\nBelege: docs/a.md")
    assert aus.get("decision") != "block", aus
    assert any("Abnahme ungeprüft: TimeoutExpired" in chr(10).join(w) for w in hook.writes), (aus, fehler)

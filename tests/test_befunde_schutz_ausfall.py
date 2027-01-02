"""#6065: Formfunde und Befund-Tests hart, Pruefer-Ausfaelle getrennt (im Prozess)."""
import pytest
import befunde_schutz as s


def test_befund_tests_bestimmen_ausgang(tmp_path, monkeypatch, capsys):
    pfade = [s.BEFUND_PRAEFIX + "probe.md"]
    for check_code in (0, 2, 3):
        for test_code, hart in ((0, None), (1, 2), (2, 1), (3, 1), (4, 1), (5, 1)):
            gerufen = []
            def tests(dateien):
                gerufen.append(tuple(dateien))
                return test_code
            # #6065: Formfund stoppt vor Tests, nur Ausfall laesst sie laufen.
            erwartet = 2 if check_code == 2 else (hart if hart is not None else check_code)
            assert s.lauf(pfade, check_fn=lambda: check_code, pytest_fn=tests) == erwartet
            assert gerufen == ([] if check_code == 2 else [s.TESTDATEIEN])
            capsys.readouterr()
        assert s.lauf(pfade, check_fn=lambda: check_code,
                      pytest_fn=lambda _: pytest.fail("Tests trotz --ohne-tests"),
                      ohne_tests=True) == check_code
    def kaputt(*a, **k):
        raise RuntimeError("kaputt")
    for test_code, erwartet in ((0, 3), (1, 2), (2, 1), (5, 1)):
        gerufen = []
        monkeypatch.setattr(s, "_pytest_standard", lambda d: gerufen.append(tuple(d)) or test_code)
        monkeypatch.setattr(s, "_check_standard", kaputt)
        assert s.lauf(pfade) == erwartet
        assert gerufen == [s.TESTDATEIEN]
        monkeypatch.setattr(s, "geaenderte_pfade", kaputt)
        assert s.main(["--basis", "B", "--kopf", "K"]) == erwartet
        assert s.main(["--dateien", str(tmp_path / "fehlt")]) == erwartet
    assert s.lauf(pfade, check_fn=lambda: 0, pytest_fn=kaputt) == 1
    assert s.main(["--basis", "B"]) == 1


@pytest.mark.parametrize("station", ["ausfaelle", "fehlerbilder", "graph", "ticketweg", "fremdrepo", "marker"])
@pytest.mark.parametrize("fehlerart", ["AktenFehler", "OSError", "UnicodeError"])
@pytest.mark.parametrize("mit_fund", [False, True])
def test_check_pruefschritte_sammeln_ausfaelle(monkeypatch, capsys, station, fehlerart, mit_fund):
    """W13-C2 E4: jeder Akten-Ausfall laesst spaetere Formpruefungen laufen."""
    import argparse
    import befunde

    gerufen = []
    reihenfolge = ["ausfaelle", "fehlerbilder", "graph", "ticketweg", "fremdrepo", "marker"]
    exception = {"AktenFehler": befunde.AktenFehler,
                 "OSError": OSError, "UnicodeError": UnicodeError}[fehlerart]

    def pruefen(name, fehler):
        gerufen.append(name)
        if mit_fund:
            fehler.append("Formfund " + name)
        if name == station:
            raise exception("Ausfall " + name)

    monkeypatch.setattr(befunde, "pruefe_ausfaelle", lambda f, h, **kwargs: pruefen("ausfaelle", f))
    monkeypatch.setattr(befunde, "pruefe_fehlerbilder", lambda f, h, **kwargs: pruefen("fehlerbilder", f))

    def graph(f, h, akte=None, **kwargs):
        name = ("ticketweg" if akte is befunde.TICKETWEG_AKTE else
                "fremdrepo" if akte is befunde.FREMDREPO_AKTE else "graph")
        pruefen(name, f)

    def marker(basis, **kwargs):
        f = []
        pruefen("marker", f)
        return f

    monkeypatch.setattr(befunde, "pruefe_graph", graph)
    monkeypatch.setattr(befunde, "marker_fehler", marker)
    assert befunde.cmd_check(argparse.Namespace(max_hinweise=10)) == (2 if mit_fund else 3)
    assert gerufen == reihenfolge
    aus = capsys.readouterr()
    assert "Ausfall " + station in aus.err
    assert ("FORMFEHLER" in aus.out) is mit_fund
    assert "Form ok" not in aus.out
    if mit_fund:
        for name in reihenfolge[:-1]:
            assert "Formfund " + name in aus.out
        if station != "marker":
            assert "Formfund marker" in aus.out


@pytest.mark.parametrize("station", ["marker", "ausfall", "fehlerbilder", "graph"])
@pytest.mark.parametrize("umgekehrt", [False, True])
@pytest.mark.parametrize("haupt_ausfall", [False, True])
@pytest.mark.parametrize("systemfehler", [False, True])
def test_unlesbare_akte_verdeckt_keinen_fund(tmp_path, monkeypatch, capsys, station,
                                           umgekehrt, haupt_ausfall, systemfehler):
    """W13-C2 E4/R6: echte Einzeldateien behalten Funde neben UTF-8-Ausfall.

    Auch ohne lesbare Hauptdatei bleiben eigenstaendige Formfehler beweisbar.
    """
    import argparse
    import befunde

    monkeypatch.setattr(befunde, "MARKER_BASIS", tmp_path)
    for name in ("AUSFALL", "FEHLERBILDER", "GRAPH", "TICKETWEG", "FREMDREPO"):
        pfad = tmp_path / (name + ".md")
        monkeypatch.setattr(befunde, name, pfad)
        if name == "AUSFALL":
            text = ("## Die bekannten Fehlerbilder\n\n**A · Probe.**\n\n## Die Reihe\n\n"
                    "| Datum | Set | Modell | Bild | Ausfallgrund |\n|---|---|---|---|---|\n")
        elif name == "FEHLERBILDER":
            text = "## 1 · Probe\n"
        else:
            akte = befunde.ABSCHNITTS_AKTEN[name.lower()]
            text = akte.register_kopf + "\n\n**A · Probe.**\n"
        pfad.write_text(text, encoding="utf-8")

    ordner = tmp_path / ("marker" if station == "marker" else
                           befunde.EINZEL_ORDNER[station][1])
    ordner.mkdir()
    namen = ["probe_20261230T010000Z_aaaaaa.md", "probe_20261230T020000Z_bbbbbb.md"]
    if umgekehrt:
        namen.reverse()
    fund = ordner / namen[0]
    kaputt = ordner / namen[1]
    texte = {
        "marker": "<!-- befunde:probe -->\n",
        "ausfall": "Keine Tabelle\n",
        "fehlerbilder": "Kein Bauart-Kopf und kein Belegfall\n",
        "graph": "Keine Befund-Ueberschrift\n",
    }
    fund.write_text(texte[station], encoding="utf-8")
    kaputt.write_bytes(b"\xff")
    if haupt_ausfall and station != "marker":
        getattr(befunde, befunde.EINZEL_ORDNER[station][0]).write_bytes(b"\xff")

    if systemfehler:
        from pathlib import Path
        echt = Path.read_text
        def lesen(path, *args, **kwargs):
            if path == kaputt or (haupt_ausfall and station != "marker" and
                    path == getattr(befunde, befunde.EINZEL_ORDNER[station][0])):
                raise OSError("Probe Akte gesperrt")
            return echt(path, *args, **kwargs)
        monkeypatch.setattr(Path, "read_text", lesen)
    assert befunde.cmd_check(argparse.Namespace(max_hinweise=10)) == 2
    aus = capsys.readouterr()
    assert str(fund).replace("\\", "/") in aus.out.replace("\\", "/")
    assert "FORMFEHLER" in aus.out
    assert ("ABBRUCH" in aus.err) is systemfehler
    meldung = aus.err if systemfehler else aus.out
    assert str(kaputt).replace("\\", "/") in meldung.replace("\\", "/")
    if not systemfehler:
        assert "als UTF-8 speichern" in meldung
    assert "Form ok" not in aus.out
    if station == "marker":
        with pytest.raises(OSError if systemfehler else UnicodeError):
            befunde.marker_fehler(tmp_path)

    # Gegenprobe: kein Fund aus einem unbekannten Katalog/Register ableiten.
    typ = "Z" if haupt_ausfall else "A"
    sauber = {
        "marker": "Kein Marker\n",
        "ausfall": ("| Datum | Set | Modell | Bild | Ausfallgrund |\n|---|---|---|---|---|\n"
                    f"| 2026-12-30 | ticket-6065 | Probe | {typ} | Grund |\n"),
        "fehlerbilder": (f"**Bauart:** {99 if haupt_ausfall else 1}\n"
                         "**Belegfall 1 — 2026-12-30:** Probe in `probe.py:1`.\n"),
        "graph": ("## 48-probe · Probe\n\n"
                  "**Datum 2026-12-30 · Set ticket-6065 · Welle W13-C2**\n\n"
                  f"**Typ:** {typ}\n\n"
                  "**Befund (Technik):** Probe.\n\n**Befund (Laie):** Probe.\n"),
    }
    fund.write_text(sauber[station], encoding="utf-8")
    assert befunde.cmd_check(argparse.Namespace(max_hinweise=10)) == (3 if systemfehler else 2)
    aus = capsys.readouterr()
    assert ("FORMFEHLER" in aus.out) is not systemfehler
    meldung = aus.err if systemfehler else aus.out
    assert str(kaputt) in meldung
    assert ("ABBRUCH" in aus.err) is systemfehler


@pytest.mark.parametrize("mangel", ["akte", "abschnitt", "tabelle", "leere_tabelle",
                                    "katalog", "typ_register", "waise", "bauart",
                                    "dekodierung", "systemfehler", "absturz"])
def test_lesbare_akte_mit_mangel_haelt_an(tmp_path, monkeypatch, capsys, mangel):
    """#6065 Runde 9/C19: lesbare Strukturfehler sind Fund, nicht Pruefer-Ausfall."""
    import argparse
    import befunde as b
    monkeypatch.setattr(b, "MARKER_BASIS", tmp_path)
    for name in ("AUSFALL", "FEHLERBILDER", "GRAPH", "TICKETWEG", "FREMDREPO"):
        p = tmp_path / (name + ".md")
        monkeypatch.setattr(b, name, p)
        if name == "AUSFALL":
            text = (b.KATALOG_UEBERSCHRIFT + "\n\n**A · Probe.**\n\n" + b.REIHE_UEBERSCHRIFT
                    + "\n\n| Datum | Set | Modell | Bild | Ausfallgrund |\n|---|---|---|---|---|\n")
        elif name == "FEHLERBILDER":
            text = "## 1 · Probe\n"
        else:
            text = b.ABSCHNITTS_AKTEN[name.lower()].register_kopf + "\n\n**A · Probe.**\n"
        p.write_text(text, encoding="utf-8")
    if mangel == "akte":
        monkeypatch.setattr(b, "AUSFALL", tmp_path / "fehlt.md")
    elif mangel == "dekodierung":
        b.AUSFALL.write_bytes(b"\xff")
    elif mangel == "systemfehler":
        from pathlib import Path
        echt = Path.read_text
        def lesen(path, *args, **kwargs):
            if path == b.AUSFALL:
                raise OSError("Probe Akte gesperrt")
            return echt(path, *args, **kwargs)
        monkeypatch.setattr(Path, "read_text", lesen)
    elif mangel == "typ_register":
        b.GRAPH.write_text(b.GRAPH_AKTE.register_kopf + "\n", encoding="utf-8")
    elif mangel == "bauart":
        ordner = b.einzel_ordner("fehlerbilder")
        ordner.mkdir()
        (ordner / "probe_20261230T010000Z_aaaaaa.md").write_text(
            "**Bauart:** 99\n**Belegfall 1 — 2026-12-30:** `probe.py:1`\n", encoding="utf-8")
    else:
        text = b.AUSFALL.read_text(encoding="utf-8")
        if mangel == "abschnitt":
            text = text.replace(b.REIHE_UEBERSCHRIFT, "## Falscher Abschnitt")
        elif mangel in ("tabelle", "leere_tabelle"):
            text = text[:text.index("| Datum")] + ("| |\n" if mangel == "leere_tabelle" else "")
        elif mangel == "katalog":
            text = text.replace("**A · Probe.**", "")
        elif mangel == "waise":
            text = text.replace(b.REIHE_UEBERSCHRIFT,
                                "> **Gelöst Z** — 2026-12-30 · `probe.py:1` · Probe.\n\n"
                                + b.REIHE_UEBERSCHRIFT)
        elif mangel == "absturz":
            text += "\n<!-- befunde:probe -->\n"
            def kaputt(*a, **k):
                raise IndexError("Probe Akten-Schritt")
            monkeypatch.setattr(b, "pruefe_ausfaelle", kaputt)
        b.AUSFALL.write_text(text, encoding="utf-8")
    assert b.cmd_check(argparse.Namespace(max_hinweise=10)) == (3 if mangel == "systemfehler" else 2)
    aus = capsys.readouterr()
    if mangel == "systemfehler":
        assert "OSError" in aus.err and "FORMFEHLER" not in aus.out
    else:
        assert "FORMFEHLER" in aus.out
        if mangel == "dekodierung":
            assert str(b.AUSFALL) in aus.out and "als UTF-8 speichern" in aus.out
        if mangel == "absturz":
            assert "Traceback" in aus.err and "Probe Akten-Schritt" in aus.err
        else:
            assert "ABBRUCH" not in aus.err


@pytest.mark.parametrize("pruefer,station", [
    ("docwacht", "r5c"), ("docwacht", "katalog"),
    ("docwacht", "sortierung"), ("docwacht", "ausgabe"),
    ("papier", "regel"), ("papier", "diagnose"), ("papier", "ausgabe"),
    ("befunde", "marker"), ("befunde", "marker_teil"), ("befunde", "ausgabe"),
    ("schutz", "ausgabe"),
])
@pytest.mark.parametrize("mit_fund", [False, True])
def test_bewiesener_fund_gewinnt_immer(tmp_path, monkeypatch, capsys,
                                      pruefer, station, mit_fund):
    """#6065 Runde 10: ein bewiesener Fund ueberlebt spaetere Stationen.

    Naechster Test: test_check_pruefschritte_sammeln_ausfaelle; dieser prueft
    weder Ausgabe/Diagnose noch Teilrueckgaben vor einem spaeteren Absturz.
    Rueckverfolgung: liste.md, Faellt die Pruefung selbst aus: Fund gewinnt.
    V4: Fehlereinspritzung an der genannten Absturzstation ist der Testgegenstand.
    """
    import argparse
    import builtins
    from pathlib import Path
    import befunde as b
    import papier_check as p
    import docwacht_bauplan_waechter as w

    def kaputt(*a, **k):
        raise LookupError("Probe spaete Station " + station)

    if pruefer == "docwacht":
        monkeypatch.syspath_prepend(str(Path(__file__).parent))
        from test_docwacht_bauplan_waechter import haupt_text
        text = haupt_text()
        if station == "r5c":
            if mit_fund:
                text = text.replace("**Bei Dir:**", "**Nicht das Kurzfeld:**")
            monkeypatch.setattr(w, "_r5_ziel_abnahme", kaputt)
        elif station == "katalog":
            echt = w._check_k
            def katalog(text, name):
                yield from echt(text, name)
                yield {"check": "K", "detail": "unbekannter spaeterer Befund", "zeile": 1}
            monkeypatch.setattr(w, "_check_k", katalog)
            if mit_fund:
                text = text.replace("**Stand:**", "**Stand:** 2026-12-30<br>")
        else:
            if mit_fund:
                text = text.replace("## Hans-Übersicht", "## Vision-Anker", 1)
            monkeypatch.setattr(w, "_sortiert" if station == "sortierung" else "formatiere_befunde", kaputt)
        plan = tmp_path / "BAUPLAN_Probe.md"
        plan.write_text(text, encoding="utf-8")
        entscheid, zeilen = w.docwacht_tor([str(plan)], "abschluss", root=str(tmp_path))
        assert entscheid == ("halt" if mit_fund else "nicht_geprueft")
        assert any(" R" in z and "form" in z for z in zeilen) is mit_fund
    elif pruefer == "papier":
        plan = tmp_path / "BAUPLAN_Probe.md"
        plan.write_text("[Link](fehlt.md)\n" if mit_fund else "sauber\n", encoding="utf-8")
        monkeypatch.setattr(p, "DOCS", str(tmp_path))
        monkeypatch.setattr(p, "aktive_docs", lambda files=None: [str(plan)])
        monkeypatch.setattr(p, "check_f6", lambda: ("ok", "Probe", []))
        monkeypatch.setattr(p, "check_h", lambda path: [])
        if station == "regel":
            echt = p.check_a
            def regel(path, text):
                echt(path, text)  # Fund entsteht vor dem Ausfall, keine Rueckgabe.
                kaputt()
            monkeypatch.setattr(p, "check_a", regel)
        else:
            monkeypatch.setattr(p, "_null_doc_diagnose" if station == "diagnose" else "render_text", kaputt)
        assert p.main(["--gate"]) == (2 if mit_fund else 3)
        aus = capsys.readouterr()
        assert ("fehlt.md" in aus.out + aus.err) is mit_fund
        assert "Probe spaete Station" in aus.err
    elif pruefer == "befunde":
        monkeypatch.setattr(b, "MARKER_BASIS", tmp_path)
        akte = tmp_path / "ausfall.md"
        akte.write_text(b.KATALOG_UEBERSCHRIFT + "\n\n**A · Probe.**\n\n" +
                        b.REIHE_UEBERSCHRIFT + "\n\n| Datum | Set | Modell | Bild | Ausfallgrund |\n"
                        "|---|---|---|---|---|\n" +
                        ("| 2026-12-30 | ticket-6065 | Probe | A | |\n" if mit_fund else ""),
                        encoding="utf-8")
        monkeypatch.setattr(b, "AUSFALL", akte)
        monkeypatch.setattr(b, "pruefe_fehlerbilder", lambda *a, **k: None)
        monkeypatch.setattr(b, "pruefe_graph", lambda *a, **k: None)
        if station == "marker":
            monkeypatch.setattr(b, "marker_fehler", kaputt)
        elif station == "marker_teil":
            # Ein Marker ist schon bewiesen, bevor die naechste Zeile abstuerzt.
            akte.write_text(b.KATALOG_UEBERSCHRIFT + "\n\n**A · Probe.**\n\n" +
                            b.REIHE_UEBERSCHRIFT + "\n\n| Datum | Set | Modell | Bild | Ausfallgrund |\n"
                            "|---|---|---|---|---|\n", encoding="utf-8")
            (tmp_path / "marker.md").write_text(
                ("<!-- befunde:probe -->\n" if mit_fund else "") + "ABSTURZ\n", encoding="utf-8")
            echt = b.MARKER_ZEILE
            class Marker:
                def match(self, zeile):
                    if zeile == "ABSTURZ":
                        kaputt()
                    return echt.match(zeile)
            monkeypatch.setattr(b, "MARKER_ZEILE", Marker())
        else:
            monkeypatch.setattr(builtins, "print", kaputt)
        code = b.cmd_check(argparse.Namespace(max_hinweise=10))
        assert code == (2 if mit_fund else 3)
        aus = capsys.readouterr()
        assert (("Marker-Zeile" if station == "marker_teil" else "Ausfallgrund leer")
                in aus.out + aus.err) is mit_fund
    else:
        echt = s._ausgabe
        def ausgabe(zeile):
            if "=rot:" in zeile or "=gruen" in zeile:
                kaputt()
            echt(zeile)
        monkeypatch.setattr(s, "_ausgabe", ausgabe)
        code = s.lauf([s.BEFUND_PRAEFIX + "probe.md"],
                      check_fn=lambda: 2 if mit_fund else 0, ohne_tests=True)
        assert code == (2 if mit_fund else 3)
        aus = capsys.readouterr()
        assert ("check Exit 2" in aus.out + aus.err) is mit_fund


def test_formfund_vor_pfad_ausfall(monkeypatch, capsys):
    """#6065: Formfund bleibt hart und startet auch neben Pfad-Ausfall keine Tests."""
    def kaputt(*a, **k):
        raise RuntimeError("git kaputt")
    monkeypatch.setattr(s, "geaenderte_pfade", kaputt)
    monkeypatch.setattr(s, "_check_standard", lambda: 2)
    gerufen = []
    monkeypatch.setattr(s, "_pytest_standard", lambda d: gerufen.append(tuple(d)) or 0)
    assert s.main(["--basis", "B", "--kopf", "K"]) == 2
    assert gerufen == []
    text = capsys.readouterr().out
    assert "git kaputt" in text and "befunde_schutz=rot: check Exit 2" in text
    assert s.main(["--basis", "B", "--kopf", "K", "--ohne-tests"]) == 2
    assert gerufen == []


@pytest.mark.parametrize("testcode,erwartet", [(1, 2), (2, 1)])
def test_befund_testausgang_vor_ausgabe(monkeypatch, capsys, testcode, erwartet):
    """#6065: rote oder nicht gesammelte Tests bleiben trotz Ausgabe-Ausfall hart.

    Naechster Test: test_befund_tests_bestimmen_ausgang; kein spaeter Ausgabe-Absturz.
    Rueckverfolgung: liste.md, E4: nicht gelaufene Tests sind nicht bestanden.
    """
    echt = s._ausgabe
    def ausgabe(zeile):
        if "=rot:" in zeile or "=fehler:" in zeile:
            raise LookupError("Probe Test-Ausgabe")
        echt(zeile)
    monkeypatch.setattr(s, "_ausgabe", ausgabe)
    assert s.lauf([s.BEFUND_PRAEFIX + "probe.md"], check_fn=lambda: 0,
                  pytest_fn=lambda _: testcode) == erwartet
    aus = capsys.readouterr()
    assert ("=rot: Tests" if testcode == 1 else "pytest Exit 2") in aus.out + aus.err


@pytest.mark.parametrize("testcode,erwartet", [(1, 2), (0, 3), (2, 1), (None, 1)])
@pytest.mark.parametrize("fremd", [False, True])
def test_ausgabefehler_verhindert_befund_tests_nicht(tmp_path, monkeypatch, capsys,
                                                  testcode, erwartet, fremd):
    """#6065 Runde 11: Status-Ausfall darf check und verlangte Tests nicht auslassen.

    Naechster Test: test_befund_testausgang_vor_ausgabe; scheitert erst nach Testlauf.
    Rueckverfolgung: Auftrag Runde 11.3 / Konzept: nicht gelaufene Tests nicht bestanden.
    V4: Dateiliste echt; Prozess-/Ausgabe-Grenzen fuer den Startfehler ersetzt.
    """
    liste = tmp_path / "pfade.txt"
    liste.write_text(s.BEFUND_PRAEFIX + "probe.md\n", encoding="utf-8")
    gerufen = []
    def check(*a, **k):
        gerufen.append("check")
        return 0
    def tests(kommando, **k):
        from types import SimpleNamespace
        assert "pytest" in kommando
        gerufen.append("tests")
        if testcode is None:
            raise OSError("Probe Tests nicht gestartet")
        return SimpleNamespace(returncode=testcode)
    def ausgabe(zeile):
        raise OSError("Probe Statusausgabe")
    monkeypatch.setattr(s, "_ausgabe", ausgabe)
    monkeypatch.setattr(s, "_check_standard", check)
    monkeypatch.setattr(s, "_fremder_check", check)
    monkeypatch.setattr(s.subprocess, "run", tests)
    argv = ["--dateien", str(liste)]
    if fremd:
        monkeypatch.setattr(s, "pruef_repo", lambda _: tmp_path)
        argv += ["--repo", str(tmp_path)]
    assert s.main(argv) == erwartet
    assert gerufen == ["check", "tests"]
    assert "Probe Statusausgabe" in capsys.readouterr().err


@pytest.mark.parametrize("station", ["papier_ort", "einzel_ausfall", "einzel_graph", "block"])
@pytest.mark.parametrize("mit_fund", [False, True])
def test_akten_grenzen_verdecken_keinen_fund(tmp_path, monkeypatch, capsys, station, mit_fund):
    """#6065 Runde 10: Orts-/Ordner-/Block-Ausfall verdeckt keine lesbare Form.

    Naechster Test: test_unlesbare_akte_verdeckt_keinen_fund; prueft UTF-8,
    nicht unaufloesbare Orte, Ordnerzugriff oder wiederholtes Block-Parsen.
    Rueckverfolgung: liste.md, C19/E4 und 'Faellt die Pruefung selbst aus': Fund gewinnt.
    V4: Dateisystem-/Parser-Ausfall wird gezielt an der Fehlergrenze eingespritzt.
    """
    import argparse
    from pathlib import Path
    import befunde as b

    monkeypatch.setattr(b, "MARKER_BASIS", tmp_path)
    for name in ("AUSFALL", "FEHLERBILDER", "GRAPH", "TICKETWEG", "FREMDREPO"):
        pfad = tmp_path / (name + ".md")
        monkeypatch.setattr(b, name, pfad)
        if name == "AUSFALL":
            text = (b.KATALOG_UEBERSCHRIFT + "\n\n**A · Probe.**\n\n" + b.REIHE_UEBERSCHRIFT
                    + "\n\n| Datum | Set | Modell | Bild | Ausfallgrund |\n|---|---|---|---|---|\n")
            if mit_fund and station in ("papier_ort", "einzel_ausfall"):
                text += "| 2026-12-30 | ticket-6065 | Probe | A | |\n"
        elif name == "FEHLERBILDER":
            text = "## 1 · Probe\n"
        else:
            text = b.ABSCHNITTS_AKTEN[name.lower()].register_kopf + "\n\n**A · Probe.**\n"
            if mit_fund and station == "einzel_graph" and name == "GRAPH":
                text += "\n## Kaputte Kopfzeile\n"
        pfad.write_text(text, encoding="utf-8")
    if station == "papier_ort":
        monkeypatch.setattr(b, "MARKER_BASIS", b._UnaufgeloesterPfad(RuntimeError("Probe Papier-Ort")))
    elif station.startswith("einzel_"):
        ordner = b.einzel_ordner("ausfall" if station == "einzel_ausfall" else "graph")
        ordner.mkdir()
        echt = Path.iterdir
        def iterdir(p):
            if p == ordner:
                raise OSError("Probe Ordner-Zugriff")
            return echt(p)
        monkeypatch.setattr(Path, "iterdir", iterdir)
    else:
        ordner = b.einzel_ordner("graph")
        ordner.mkdir()
        text = ("## 48-probe · Probe\n\n"
                "**Datum 2026-12-30 · Set ticket-6065 · Welle W13-C2**\n\n"
                "**Typ:** A\n\n**Befund (Technik):** Probe.\n\n**Befund (Laie):** Probe.\n")
        (ordner / "probe_20261230T010000Z_aaaaaa.md").write_text(text, encoding="utf-8")
        (ordner / "probe_20261230T020000Z_bbbbbb.md").write_text(
            "Ohne Kopf\n" if mit_fund else text.replace("48-probe", "49-probe"), encoding="utf-8")
        echt = b.graph_bloecke
        def bloecke(zeilen):
            if zeilen and zeilen[0].startswith("## 48-probe"):
                raise LookupError("Probe Block-Lesen")
            return echt(zeilen)
        monkeypatch.setattr(b, "graph_bloecke", bloecke)
    assert b.cmd_check(argparse.Namespace(max_hinweise=10)) == (2 if mit_fund else 3)
    aus = capsys.readouterr()
    assert ("FORMFEHLER" in aus.out) is mit_fund
    assert "Probe " in aus.err
    # #6065 Runde 14: benannter Ordner-OSError ohne Stack, unerwartete weiter mit.
    assert ("Traceback" in aus.err) is (not station.startswith("einzel_"))
    if mit_fund:
        assert ("Ausfallgrund leer" if station in ("papier_ort", "einzel_ausfall") else
                "Kopf" if station == "einzel_graph" else "Einzeldatei beginnt nicht") in aus.out

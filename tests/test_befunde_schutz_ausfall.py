"""W13-C2: Form-Pruefung meldet, Befund-Tests bleiben hart (im Prozess)."""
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
            erwartet = hart if hart is not None else {0: 0, 2: 4, 3: 3}[check_code]
            assert s.lauf(pfade, check_fn=lambda: check_code, pytest_fn=tests) == erwartet
            assert gerufen == [s.TESTDATEIEN]
            capsys.readouterr()
        assert s.lauf(pfade, check_fn=lambda: check_code,
                      pytest_fn=lambda _: pytest.fail("Tests trotz --ohne-tests"),
                      ohne_tests=True) == {0: 0, 2: 4, 3: 3}[check_code]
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


@pytest.mark.parametrize("mit_fund", [False, True])
def test_check_formfehler_vor_marker_ausfall(monkeypatch, capsys, mit_fund):
    """W13-C2 E4: Formfehler gehen vor Marker-Ausfall; ohne Fund bleibt Exit 3."""
    import argparse
    import befunde
    def form(fehler, hinweise):
        if mit_fund:
            fehler.append("Probe FORMFEHLER")
    def kaputt(*a):
        raise OSError("Marker nicht lesbar")
    monkeypatch.setattr(befunde, "pruefe_ausfaelle", form)
    monkeypatch.setattr(befunde, "pruefe_fehlerbilder", lambda *a: None)
    monkeypatch.setattr(befunde, "pruefe_graph", lambda *a: None)
    monkeypatch.setattr(befunde, "marker_fehler", kaputt)
    assert befunde.cmd_check(argparse.Namespace(max_hinweise=10)) == (2 if mit_fund else 3)
    aus = capsys.readouterr()
    assert ("Probe FORMFEHLER" in aus.out) is mit_fund
    assert "Marker nicht lesbar" in aus.err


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

    monkeypatch.setattr(befunde, "pruefe_ausfaelle", lambda f, h: pruefen("ausfaelle", f))
    monkeypatch.setattr(befunde, "pruefe_fehlerbilder", lambda f, h: pruefen("fehlerbilder", f))

    def graph(f, h, akte=None):
        name = ("ticketweg" if akte is befunde.TICKETWEG_AKTE else
                "fremdrepo" if akte is befunde.FREMDREPO_AKTE else "graph")
        pruefen(name, f)

    def marker(basis):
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


def test_formfund_vor_pfad_ausfall(monkeypatch, capsys):
    """W13-C2: bewiesener Formfund bleibt 4 neben unbestimmten Pfaden."""
    def kaputt(*a, **k):
        raise RuntimeError("git kaputt")
    monkeypatch.setattr(s, "geaenderte_pfade", kaputt)
    monkeypatch.setattr(s, "_check_standard", lambda: 2)
    gerufen = []
    monkeypatch.setattr(s, "_pytest_standard", lambda d: gerufen.append(tuple(d)) or 0)
    assert s.main(["--basis", "B", "--kopf", "K"]) == 4
    assert gerufen == [s.TESTDATEIEN]
    text = capsys.readouterr().out
    assert "git kaputt" in text and "befunde_schutz=formfund" in text
    assert s.main(["--basis", "B", "--kopf", "K", "--ohne-tests"]) == 4
    assert gerufen == [s.TESTDATEIEN]

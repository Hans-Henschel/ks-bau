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
    def form(fehler, hinweise, **kwargs):
        if mit_fund:
            fehler.append("Probe FORMFEHLER")
    def kaputt(*a, **kwargs):
        raise OSError("Marker nicht lesbar")
    monkeypatch.setattr(befunde, "pruefe_ausfaelle", form)
    monkeypatch.setattr(befunde, "pruefe_fehlerbilder", lambda *a, **kwargs: None)
    monkeypatch.setattr(befunde, "pruefe_graph", lambda *a, **kwargs: None)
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
def test_unlesbare_akte_verdeckt_keinen_fund(tmp_path, monkeypatch, capsys, station,
                                           umgekehrt, haupt_ausfall):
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

    assert befunde.cmd_check(argparse.Namespace(max_hinweise=10)) == 2
    aus = capsys.readouterr()
    assert str(fund).replace("\\", "/") in aus.out.replace("\\", "/")
    assert "FORMFEHLER" in aus.out
    assert "ABBRUCH" in aus.err
    assert str(kaputt).replace("\\", "/") in aus.err.replace("\\", "/")
    assert "Form ok" not in aus.out
    if station == "marker":
        with pytest.raises(UnicodeError):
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
    assert befunde.cmd_check(argparse.Namespace(max_hinweise=10)) == 3
    aus = capsys.readouterr()
    assert "FORMFEHLER" not in aus.out
    assert "ABBRUCH" in aus.err and str(kaputt) in aus.err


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

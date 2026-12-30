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

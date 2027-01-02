"""Tests #2233 E15: die Lande-Telemetrie-Zeile nennt den Grund statt „nicht geschrieben“.

Befund 56-t2008: Ein nativer Claude-Bau erzeugt keine Bau-Huelle; die Landung schreibt
`landen_tests_gruen` und die Audit-Werte nicht, und die Zeile am Issue sagt nur
„nicht geschrieben“ bzw. „unvollstaendig (Einzelheiten in der Landungs-Ausgabe)“.
Geprueft wird ausschliesslich der Zeilentext ueber feste Naehte (Monkeypatch):
`langfuse_bewertung.spuren_backend.laeufe_der_welle` / `score_haengen`,
`langfuse_bewertung.pruefvorgang_zaehler._spuren_an`, `ticket_sitzung._commits_vor_main`,
`bilanz_belege.bau_modelle`, `pruefvorgang_zaehler.drucke_abschluss_baustein`.
"""
import importlib.util
from pathlib import Path
from types import SimpleNamespace


SKRIPTE = Path(__file__).resolve().parents[1] / "scripts"
NR = "42"
ZWEIG = "ticket/42-test"
PRUEFUNG_GRUND = "Prüfung d5888946f88a: nur ein auswertbares Urteil"
UNPARSBAR_ZEILE = "urteil_stimmt_mit_zweitpruefer übersprungen (%s)" % PRUEFUNG_GRUND


def _modul():
    spec = importlib.util.spec_from_file_location("ticket_sitzung_e15_test", SKRIPTE / "ticket_sitzung.py")
    modul = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modul)
    return modul


def _ergebnis():
    return SimpleNamespace(gruen=True, anzahl=9, dauer_s=3.0)


def _bau_huelle():
    return {"id": "obs-1", "start_time": "2026-11-08T18:00:00+00:00",
            "extra": {"metadata": {"welle_id": "ticket-42", "anlass": "bau", "model": "m-1"}}}


class _Welt:
    """Gefaelschte Naehte; sammelt die gehaengten Scores."""

    def __init__(self, monkeypatch, *, huellen=(), abgeschnitten=False, backend_fehler=None,
                 spuren_an=True, commits=2, bau_modelle=()):
        import bilanz_belege
        import langfuse_bewertung as lb
        self.scores = []
        self.ts = _modul()
        sb = lb.spuren_backend

        def laeufe(welle_id, limit=None):
            if backend_fehler:
                raise sb.SpurenBackendFehler(backend_fehler)
            return list(huellen), abgeschnitten

        def haengen(huelle, name, wert, datentyp, score_id, kommentar=""):
            self.scores.append((name, wert))

        monkeypatch.setattr(sb, "laeufe_der_welle", laeufe)
        monkeypatch.setattr(sb, "score_haengen", haengen)
        monkeypatch.setattr(lb.pruefvorgang_zaehler, "_spuren_an", lambda: spuren_an)
        monkeypatch.setattr(self.ts, "_commits_vor_main", lambda zweig: commits)
        monkeypatch.setattr(bilanz_belege, "bau_modelle",
                            lambda *a, **k: list(bau_modelle))
        self.stand = {"fremd": False}

    def landen_tests(self):
        self.stand["landen_tests_gruen_gesendet"] = self.ts._landen_tests_wert(
            NR, _ergebnis(), self.stand)

    def baustein(self, monkeypatch, bewertung=None, anlass=""):
        import pruefvorgang_zaehler as pz
        z = pz.PruefvorgangZaehlung(welle_id="ticket-42", bau_huellen=0, runs_gesamt=0,
                                    gruende=[])
        z.wellen_werte_bewertung = bewertung
        z.wellen_werte_anlass = anlass
        monkeypatch.setattr(pz, "drucke_abschluss_baustein", lambda welle_id, **kw: z)
        self.ts._abschluss_baustein(NR, self.stand, ZWEIG)
        return z

    def zeile(self):
        return self.ts._landen_zeile(NR, SimpleNamespace(pr=7), self.stand)


def _bewertung(uebersprungen, zeilen, ohne_bau_huelle=False):
    import langfuse_bewertung as lb
    b = lb.WellenBewertung(welle_id="ticket-42")
    b.uebersprungen = uebersprungen
    b.zeilen = list(zeilen)
    b.ohne_bau_huelle = ohne_bau_huelle
    return b


def _bewertung_nativ():
    return _bewertung(2, ["audit_go_runde1 übersprungen (keine Bau-Hülle)",
                          "audit_runden übersprungen (keine Bau-Hülle)"], ohne_bau_huelle=True)


# --- Beispiel 1: nativ gebautes Ticket nennt den Grund ----------------------------------

def test_beispiel1_landen_tests_gruen_nennt_nativen_bau(monkeypatch, capsys):
    """Beispiel 1: keine Bau-Huelle + Mitschrift an + Commits + Claude-Trailer →
    „landen_tests_gruen nicht geschrieben (keine Bau-Hülle: nativer Bau“."""
    w = _Welt(monkeypatch, huellen=[], commits=2, bau_modelle=["claude-opus-5-5"])
    w.landen_tests()
    w.baustein(monkeypatch, _bewertung_nativ())
    capsys.readouterr()
    zeile = w.zeile()
    assert w.scores == []
    assert "landen_tests_gruen nicht geschrieben (keine Bau-Hülle: nativer Bau" in zeile


def test_beispiel1_abschluss_baustein_nennt_grund_statt_einzelheiten(monkeypatch, capsys):
    """Beispiel 1: der Abschluss-Baustein nennt dieselbe Ursache, nicht „Einzelheiten“."""
    w = _Welt(monkeypatch, huellen=[], commits=2, bau_modelle=["claude-opus-5-5"])
    w.landen_tests()
    w.baustein(monkeypatch, _bewertung_nativ())
    capsys.readouterr()
    zeile = w.zeile()
    assert "Einzelheiten in der Landungs-Ausgabe" not in zeile
    abschnitt = zeile.split("Abschluss-Baustein", 1)[1].split("landen_tests_gruen", 1)[0]
    assert "keine Bau-Hülle: nativer Bau" in abschnitt


# --- Beispiel 2: Graph-/CLI-Bau bleibt unveraendert --------------------------------------

def test_beispiel2_cli_bau_schreibt_wie_heute(monkeypatch, capsys):
    """Beispiel 2: Huelle anlass=bau mit Modell, vollstaendige Bewertung → Zeile unveraendert
    „Abschluss-Baustein geschrieben, landen_tests_gruen geschrieben“."""
    w = _Welt(monkeypatch, huellen=[_bau_huelle()], commits=2, bau_modelle=[])
    w.landen_tests()
    w.baustein(monkeypatch, _bewertung(0, []))
    capsys.readouterr()
    assert w.scores == [("landen_tests_gruen", 1)]
    assert "Abschluss-Baustein geschrieben, landen_tests_gruen geschrieben" in w.zeile()


# --- Beispiel 3: jeder Grund steht in der Zeile ------------------------------------------

def test_beispiel3_unparsbar_grund_im_abschluss_stand(monkeypatch):
    """Beispiel 3: UNPARSBAR-Prueferlauf (Gegenprobe #1863) → Grund im Stand, nicht „Einzelheiten“."""
    import pruefvorgang_zaehler as pz
    z = pz.PruefvorgangZaehlung(welle_id="ticket-42")
    z.wellen_werte_bewertung = _bewertung(1, [UNPARSBAR_ZEILE])
    z.wellen_werte_anlass = ""
    stand = _modul()._abschluss_stand(z, pz.WELLEN_WERTE_ANLASS_AUS, pz.WELLEN_WERTE_ANLASS_AUSFALL)
    assert PRUEFUNG_GRUND in stand
    assert "Einzelheiten" not in stand


def test_beispiel3_unparsbar_grund_in_der_zeile(monkeypatch, capsys):
    """Beispiel 3: derselbe Grund steht in der Lande-Telemetrie-Zeile."""
    w = _Welt(monkeypatch, huellen=[_bau_huelle()], commits=2, bau_modelle=[])
    w.landen_tests()
    w.baustein(monkeypatch, _bewertung(1, [UNPARSBAR_ZEILE]))
    capsys.readouterr()
    zeile = w.zeile()
    assert PRUEFUNG_GRUND in zeile
    assert "Einzelheiten" not in zeile


def test_beispiel3_mitschrift_aus_grund_in_der_zeile(monkeypatch, capsys):
    """Beispiel 3: Mitschrift aus → „landen_tests_gruen nicht geschrieben (Mitschrift aus“."""
    w = _Welt(monkeypatch, spuren_an=False, commits=2, bau_modelle=[])
    w.landen_tests()
    capsys.readouterr()
    w.stand["abschluss_baustein"] = "nicht geschrieben (Tracing aus)"
    assert "landen_tests_gruen nicht geschrieben (Mitschrift aus" in w.zeile()


def test_beispiel3_spuren_backend_grund_in_der_zeile(monkeypatch, capsys):
    """Beispiel 3: Spuren-Backend-Fehler → „landen_tests_gruen nicht geschrieben (Spuren-Backend“."""
    w = _Welt(monkeypatch, backend_fehler="Verbindung abgelehnt", commits=2, bau_modelle=[])
    w.landen_tests()
    capsys.readouterr()
    w.stand["abschluss_baustein"] = "geschrieben"
    zeile = w.zeile()
    assert "landen_tests_gruen nicht geschrieben (Spuren-Backend" in zeile
    assert "Verbindung abgelehnt" in zeile


def test_beispiel3_abgeschnitten_grund_in_der_zeile(monkeypatch, capsys):
    """Beispiel 3: abgeschnittene Abfrage → „landen_tests_gruen nicht geschrieben (…abgeschnitten“."""
    w = _Welt(monkeypatch, abgeschnitten=True, commits=2, bau_modelle=[])
    w.landen_tests()
    capsys.readouterr()
    w.stand["abschluss_baustein"] = "geschrieben"
    zeile = w.zeile()
    assert "landen_tests_gruen nicht geschrieben (" in zeile
    assert "abgeschnitten" in zeile.split("landen_tests_gruen", 1)[1]

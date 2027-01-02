"""S1a-1 (SYS-SICHTBARKEIT-01): die Trace-Huelle in cli_adapter.py.

Was hier festgenagelt wird, ist NICHT "der Trace kommt an" — das haengt an einem
Fremddienst und gehoert nicht in einen Test. Festgenagelt wird die **Unschaedlich-
keit**: `cli_adapter.py` ist P0-Infrastruktur aller sechs Sets, die Huelle darf
unter keinen Umstaenden einen Lauf verhindern, verdoppeln oder seinen Exit-Code
veraendern.

Kein Test schiesst gegen den echten Dienst — die Trace-Schicht wird durchgehend
durch eine Attrappe ersetzt (dieselbe Technik wie tests/fixtures/w_graph3_fake_*).

Bauplan: BAUPLAN_SYS-SICHTBARKEIT-01 im Papier-Archiv (Schicht 4).
"""
import contextlib
import io
import os
import sys
import tempfile
import types
import unittest
import uuid
from argparse import Namespace
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import cli_adapter  # noqa: E402
from _ort_hilfe import PROBE_LAUFWERK  # noqa: E402


@pytest.fixture(autouse=True)
def _heim_ohne_opencode_einstellung(tmp_path_factory, monkeypatch):
    """W-LADELAST-1: opencode-Laeufe lesen die globale opencode-Einstellung —
    hier zeigt das Heim auf einen leeren Ordner, nie auf die echte Datei
    (pytest wendet autouse-Fixtures auch auf die unittest-Klassen an)."""
    # Direkte Env-Schreibzugriffe der Huelle ebenfalls am Testende zurueckbauen.
    for name in ("OTEL_EXPORTER_OTLP_TRACES_ENDPOINT", cli_adapter.TRACE_OTLP_VAR,
                 cli_adapter.TRACE_MODUS_VAR, "LANGSMITH_TRACING"):
        vorher = os.environ.get(name)
        # setenv merkt auch den anfangs fehlenden Namen fuer den Rueckbau vor.
        monkeypatch.setenv(name, vorher or "")
        if vorher is None:
            monkeypatch.delenv(name)
    import cockpit_orca_limits
    heim = tmp_path_factory.mktemp("heim_ohne_opencode")
    monkeypatch.setattr(cockpit_orca_limits, "VERLAUF_PFAD", heim / "kein_verlauf.json")
    monkeypatch.setattr(cli_adapter, "_opencode_global_dir",
                        lambda: heim / ".config" / "opencode", raising=False)


class TraceHuelleBasis(unittest.TestCase):
    """Gemeinsames Gerüst: Zähler für die Läufe + Umgebungs-Schalter."""

    def setUp(self):
        self.laeufe = []
        self._alt_env = cli_adapter.os.environ.get("KS_SPUREN_AN")
        # E6a: `_trace_modus_setzen` setzt den SDK-Schalter im eigenen Prozess.
        self._alt_sdk = cli_adapter.os.environ.get("LANGSMITH_TRACING")
        self._alt_module = sys.modules.get("langsmith")

    def tearDown(self):
        for name, alt in (("KS_SPUREN_AN", self._alt_env),
                          ("LANGSMITH_TRACING", self._alt_sdk)):
            if alt is None:
                cli_adapter.os.environ.pop(name, None)
            else:
                cli_adapter.os.environ[name] = alt
        if self._alt_module is None:
            sys.modules.pop("langsmith", None)
        else:
            sys.modules["langsmith"] = self._alt_module

    # -- Hilfen ------------------------------------------------------------ #

    def tracing_an(self, wert="true"):
        cli_adapter.os.environ.pop("LANGSMITH_TRACING", None)
        cli_adapter.os.environ["KS_SPUREN_AN"] = wert

    def tracing_aus(self):
        cli_adapter.os.environ.pop("KS_SPUREN_AN", None)

    def fn(self, rc=0):
        """Ein Fake-`cmd_run`, das jeden Aufruf mitzählt."""
        def _fn(args):
            self.laeufe.append(args)
            return rc
        return _fn

    def langsmith_attrappe(self, traceable):
        """Setzt ein Fake-`langsmith`-Modul mit dem übergebenen `traceable`."""
        modul = types.ModuleType("langsmith")
        modul.traceable = traceable
        sys.modules["langsmith"] = modul
        return modul

    def args(self, **kw):
        basis = {"cli": "opencode", "model": "glm-5.2", "set_id": "ticket-9001",
                 "welle_id": "W-TEST", "rolle": None, "effort": None}
        basis.update(kw)
        return Namespace(**basis)


class TestRiegel1AusWeiche(TraceHuelleBasis):

    def test_ohne_schalter_kein_import_und_gleicher_exit(self):
        """Riegel 1: ohne KS_SPUREN_AN wird langsmith NIE angefasst."""
        self.tracing_aus()

        def _explodiert(*_a, **_k):
            raise AssertionError("traceable darf ohne Schalter nicht gerufen werden")

        self.langsmith_attrappe(_explodiert)
        rc = cli_adapter._mit_trace(self.fn(rc=4), self.args())
        self.assertEqual(rc, 4)
        self.assertEqual(len(self.laeufe), 1)

    def test_sdk_schalter_allein_ist_kein_tor(self):
        """E6a: `LANGSMITH_TRACING` allein schaltet die Huelle NICHT an — nur
        `KS_SPUREN_AN` ist das Tor; das SDK bleibt unberuehrt."""
        self.tracing_aus()
        cli_adapter.os.environ["LANGSMITH_TRACING"] = "true"

        def _explodiert(*_a, **_k):
            raise AssertionError("traceable darf ohne KS_SPUREN_AN nicht laufen")

        self.langsmith_attrappe(_explodiert)
        self.assertFalse(cli_adapter._trace_an())
        rc = cli_adapter._mit_trace(self.fn(rc=2), self.args())
        self.assertEqual(rc, 2)
        self.assertEqual(len(self.laeufe), 1)

    def test_unbekannter_wert_gilt_als_aus(self):
        """Fail-open: alles ausser den bekannten An-Werten heisst AUS."""
        self.tracing_an("vielleicht")

        def _explodiert(*_a, **_k):
            raise AssertionError("darf nicht gerufen werden")

        self.langsmith_attrappe(_explodiert)
        self.assertEqual(cli_adapter._mit_trace(self.fn(rc=0), self.args()), 0)
        self.assertEqual(len(self.laeufe), 1)

    def test_bekannte_an_werte(self):
        for wert in cli_adapter.TRACE_AN_WERTE + ("TRUE", " True "):
            with self.subTest(wert=wert):
                cli_adapter.os.environ["KS_SPUREN_AN"] = wert
                self.assertTrue(cli_adapter._trace_an(), wert)


@pytest.mark.parametrize("fehlend", [
    "opentelemetry.sdk.trace",
    "opentelemetry.exporter.otlp.proto.http.trace_exporter",
])
def test_ohne_otel_pakete_kein_langsmith_und_kein_versand(monkeypatch, capsys, fehlend):
    """#3639: Fehlendes langsmith allein deckt den Hersteller-Rueckfall nicht ab."""
    import builtins
    echt = builtins.__import__
    importe = []

    def gesperrt(name, *args, **kwargs):
        if name == fehlend:
            raise ModuleNotFoundError(name)
        if name == "langsmith" or name.startswith("langsmith."):
            importe.append(name)
            raise AssertionError("Kein Hersteller-Import ohne OTel")
        return echt(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", gesperrt)
    monkeypatch.setenv("KS_SPUREN_AN", "true")
    for name in ("LANGSMITH_TRACING", cli_adapter.TRACE_MODUS_VAR, cli_adapter.TRACE_OTLP_VAR):
        monkeypatch.delenv(name, raising=False)
    # Netz bleibt auch bei einer Regression gesperrt.
    import socket
    monkeypatch.setattr(socket, "getaddrinfo", lambda *a, **k: pytest.fail("Netzversuch"))
    monkeypatch.setattr(socket.socket, "connect", lambda *a, **k: pytest.fail("Netzversuch"))
    monkeypatch.setattr(cli_adapter, "_LETZTER_LAUF", {})
    laeufe = []
    args = Namespace()
    assert cli_adapter._mit_trace(lambda arg: laeufe.append(arg) or 7, args) == 7
    assert laeufe == [args]
    assert cli_adapter._verbrauch_in_spur("pi", "probe", {
        "input_tokens": 1, "output_tokens": 2}) == "export_fehler"
    assert importe == []
    meldung = capsys.readouterr().err
    assert "OpenTelemetry" in meldung
    assert "OHNE Mitschrift" in meldung


@pytest.mark.parametrize("adresse", [
    "http://[::1:4318",
    "sammler.invalid:4318",
    "http:///v1/traces",
    "http://127.0.0.1:43x18",
    "http://127.0.0.1:99999",
    "http://benutzer:geheim@[::1:4318",
])
@pytest.mark.parametrize("sdk_vorher", ["true", "false"])
def test_kaputte_sammler_adresse_laeuft_ohne_mitschrift(
        monkeypatch, capsys, adresse, sdk_vorher):
    """#3639: Nutzbare Pakete schuetzen nicht vor einem unlesbaren Ziel."""
    import builtins
    import socket

    echt = builtins.__import__
    importe = []

    def gesperrt(name, *args, **kwargs):
        if name == "langsmith" or name.startswith("langsmith."):
            importe.append(name)
            raise AssertionError("Kein Hersteller-Import bei kaputtem Ziel")
        return echt(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", gesperrt)
    monkeypatch.setattr(socket, "getaddrinfo", lambda *a, **k: pytest.fail("Netzversuch"))
    monkeypatch.setattr(socket.socket, "connect", lambda *a, **k: pytest.fail("Netzversuch"))
    # Systemgrenze Paket-Verfuegbarkeit: der echte Ziel-Riegel bleibt aktiv.
    monkeypatch.setattr(cli_adapter, "_otel_pakete_nutzbar", lambda: True)
    monkeypatch.setenv("KS_SPUREN_AN", "true")
    monkeypatch.setenv("LANGSMITH_TRACING", sdk_vorher)
    monkeypatch.setenv(cli_adapter.TRACE_OTLP_VAR, adresse)
    monkeypatch.delenv(cli_adapter.TRACE_MODUS_VAR, raising=False)
    laeufe = []
    args = Namespace()
    ergebnis = object()
    assert cli_adapter._mit_trace(lambda arg: laeufe.append(arg) or ergebnis, args) is ergebnis
    assert laeufe == [args]
    assert importe == []
    assert os.environ["LANGSMITH_TRACING"] == "false"
    meldung = capsys.readouterr().err
    assert "[trace]" in meldung
    assert "OHNE Mitschrift" in meldung
    assert adresse not in meldung
    assert "geheim" not in meldung
    assert "benutzer" not in meldung


@pytest.mark.parametrize("ursache", [
    "pakete_fehlen", "adresse_unbrauchbar", "langsmith_fehlt",
    "huelle_wirft", "huelle_startet_nicht",
])
@pytest.mark.parametrize("cli, model, kind_sendet", [
    ("agy", "gemini-3.6-flash-low", False),
    ("claude", "sonnet", True),
    ("opencode", "glm-5.2", False),
])
def test_ohne_mitschrift_kein_sammel_dienst(
        monkeypatch, tmp_path, capsys, ursache, cli, model, kind_sendet):
    """#3639: Der echte Laufstart braucht ohne Sender keinen Sammel-Dienst."""
    import builtins
    import socket

    echt = builtins.__import__

    def traceable(**kwargs):
        if ursache == "huelle_wirft":
            raise RuntimeError("Huelle unbrauchbar")
        assert ursache == "huelle_startet_nicht"
        return lambda fn: lambda **felder: None

    def importieren(name, *args, **kwargs):
        if ursache == "pakete_fehlen" and name == "opentelemetry.sdk.trace":
            raise ModuleNotFoundError(name)
        if name == "langsmith" or name.startswith("langsmith."):
            if ursache == "langsmith_fehlt":
                raise ModuleNotFoundError(name)
            if ursache in ("huelle_wirft", "huelle_startet_nicht"):
                return types.SimpleNamespace(traceable=traceable)
            pytest.fail("Hersteller-Import trotz gesperrter Huellen-Mitschrift")
        return echt(name, *args, **kwargs)

    if ursache != "pakete_fehlen":
        # Paket-Grenze ersetzt; Ziel-Pruefung und Versand-Sperre bleiben echt.
        monkeypatch.setattr(cli_adapter, "_otel_pakete_nutzbar", lambda: True)
    monkeypatch.setattr(builtins, "__import__", importieren)
    monkeypatch.setattr(socket, "getaddrinfo", lambda *a, **k: pytest.fail("Netzversuch"))
    monkeypatch.setattr(socket.socket, "connect", lambda *a, **k: pytest.fail("Netzversuch"))
    monkeypatch.setenv("KS_SPUREN_AN", "true")
    monkeypatch.setenv(cli_adapter.TRACE_OTLP_VAR,
                       "http:///v1/traces" if ursache == "adresse_unbrauchbar"
                       else "http://127.0.0.1:4318")
    monkeypatch.delenv(cli_adapter.TRACE_MODUS_VAR, raising=False)
    monkeypatch.setenv("KS_FAKE_CLI", __file__)
    monkeypatch.delenv("KS_FAKE_CLI_ARGS", raising=False)
    for name in ("_LETZTER_LAUF", "_KIND_TELEMETRIE", "_TRACEPARENT", "_HUELLE_FADEN"):
        monkeypatch.setattr(cli_adapter, name, {})
    aufrufe = []

    def collector():
        aufrufe.append("collector")
        sys.stderr.write("[trace] die Mitschrift dieses Laufs laeuft\n")

    def spawn(*args, **kwargs):
        aufrufe.append("kind")
        assert cli_adapter._TRACE_VERSAND_GESPERRT.get()
        assert cli_adapter._verbrauch_in_spur(cli, model, {
            "input_tokens": 1, "output_tokens": 2}) == "export_fehler"
        return "OK\n", "", 0

    monkeypatch.setattr(cli_adapter, "_collector_sicherstellen", collector)
    monkeypatch.setattr(cli_adapter, "_langfuse_pruefen", lambda: aufrufe.append("langfuse"))
    monkeypatch.setattr(cli_adapter, "_spawn", spawn)
    prompt = tmp_path / "prompt.txt"
    prompt.write_text("Antworte OK", encoding="utf-8")
    if cli == "opencode":
        rolle = tmp_path / ".opencode/agent/ks-maschine.md"
        rolle.parent.mkdir(parents=True)
        rolle.write_text("---\nmode: primary\n---\nTestrolle", encoding="utf-8")
    args = Namespace(cli=cli, model=model,
                     prompt_file=str(prompt), effort=None, timeout=0, rolle=None,
                     workspace_root=str(tmp_path), set_id="ticket-3639", welle_id="W-AR-2b")
    assert cli_adapter._mit_trace(cli_adapter.cmd_run, args) == 0
    # Opencode traegt Plugin-Env, sendet seit dessen Abschaltung aber nicht selbst.
    assert bool(cli_adapter._KIND_TELEMETRIE) is (cli in ("claude", "opencode"))
    assert aufrufe == (["collector", "langfuse", "kind"] if kind_sendet else ["kind"])
    meldung = capsys.readouterr().err
    assert "OHNE Mitschrift" in meldung
    assert ("die Mitschrift dieses Laufs laeuft" in meldung) is kind_sendet
    assert not cli_adapter._TRACE_VERSAND_GESPERRT.get()


@pytest.mark.parametrize("legacy_tracing", [None, "true"])
@pytest.mark.parametrize("zahlen, quelle", [
    (None, "fehlt"),
    ({}, "fehlt"),
    ({"unvollstaendig": True}, "unvollstaendig"),
    ({"input_tokens": 1, "output_tokens": 2}, "export_fehler"),
])
def test_verbrauch_sendet_nicht_bei_unbrauchbarem_ziel(
        monkeypatch, capsys, legacy_tracing, zahlen, quelle):
    """#3639: Der separate Verbrauchsweg braucht denselben Ziel-Riegel."""
    import builtins
    import socket

    echt = builtins.__import__
    importe = []

    def gesperrt(name, *args, **kwargs):
        if name == "langsmith" or name.startswith("langsmith."):
            importe.append(name)
            raise AssertionError("Kein Hersteller-Import bei kaputtem Ziel")
        return echt(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", gesperrt)
    monkeypatch.setattr(socket, "getaddrinfo", lambda *a, **k: pytest.fail("Netzversuch"))
    monkeypatch.setattr(socket.socket, "connect", lambda *a, **k: pytest.fail("Netzversuch"))
    monkeypatch.setattr(cli_adapter, "_otel_pakete_nutzbar", lambda: True)
    monkeypatch.setattr(cli_adapter, "_LETZTER_LAUF", {})
    monkeypatch.setenv("KS_SPUREN_AN", "true")
    monkeypatch.setenv(cli_adapter.TRACE_OTLP_VAR, "http://127.0.0.1:43x18")
    monkeypatch.setenv("LANGSMITH_TRACING", "true")
    if legacy_tracing is None:
        monkeypatch.delenv("LANGCHAIN_TRACING_V2", raising=False)
    else:
        monkeypatch.setenv("LANGCHAIN_TRACING_V2", legacy_tracing)

    def verbrauch():
        assert cli_adapter._verbrauch_in_spur("pi", "probe", zahlen) == quelle
        assert cli_adapter._LETZTER_LAUF["verbrauch_quelle"] == quelle

    # Separater Einstieg UND Aufruf aus der ungehuellten Huelle.
    verbrauch()
    assert importe == []
    assert capsys.readouterr().err.count("OHNE Mitschrift") == int(quelle == "export_fehler")
    assert cli_adapter._mit_trace(lambda args: verbrauch() or 7, Namespace()) == 7
    assert importe == []
    assert capsys.readouterr().err.count("OHNE Mitschrift") == 1


class TestRiegel2Import(TraceHuelleBasis):

    def test_fehlendes_paket_bricht_nichts(self):
        """Riegel 2: kein langsmith -> Lauf unveraendert, Exit unveraendert."""
        self.tracing_an()
        sys.modules["langsmith"] = None  # erzwingt ImportError beim from-Import
        rc = cli_adapter._mit_trace(self.fn(rc=3), self.args())
        self.assertEqual(rc, 3)
        self.assertEqual(len(self.laeufe), 1)


class TestRiegel3Ausfuehrung(TraceHuelleBasis):

    def test_fehler_vor_dem_lauf_haelt_den_lauf_nicht_auf(self):
        """Trace-Schicht wirft, BEVOR der Lauf startet -> Lauf wird nachgeholt."""
        self.tracing_an()

        def _traceable(**_kw):
            raise RuntimeError("Trace-Aufbau kaputt")

        self.langsmith_attrappe(_traceable)
        rc = cli_adapter._mit_trace(self.fn(rc=5), self.args())
        self.assertEqual(rc, 5)
        self.assertEqual(len(self.laeufe), 1, "der Lauf muss GENAU einmal laufen")

    def test_fehler_nach_dem_lauf_veraendert_den_exit_nicht(self):
        """Trace-Schicht wirft NACH dem Lauf -> Exit des Laufs bleibt gueltig."""
        self.tracing_an()

        def _traceable(**_kw):
            def _deko(fn):
                def _huelle(**felder):
                    fn(**felder)                    # der echte Lauf
                    raise RuntimeError("Upload kaputt")
                return _huelle
            return _deko

        self.langsmith_attrappe(_traceable)
        rc = cli_adapter._mit_trace(self.fn(rc=1), self.args())
        self.assertEqual(rc, 1)
        self.assertEqual(len(self.laeufe), 1)

    def test_ausnahme_aus_dem_lauf_wird_durchgereicht(self):
        """Der Lauf selbst wirft -> unveraendert weiter, NICHT geschluckt."""
        self.tracing_an()

        def _traceable(**_kw):
            def _deko(fn):
                return lambda **felder: fn(**felder)
            return _deko

        self.langsmith_attrappe(_traceable)

        def _fn(args):
            self.laeufe.append(args)
            raise OSError("CLI weg")

        with self.assertRaises(OSError):
            cli_adapter._mit_trace(_fn, self.args())
        self.assertEqual(len(self.laeufe), 1, "kein zweiter Versuch nach echtem Fehler")


class TestEinmalRiegel(TraceHuelleBasis):
    """Audit-Runde 1, Blocker 1: der Lauf darf nie null- und nie zweimal laufen."""

    def test_kern_wird_gar_nicht_gerufen(self):
        """Dekorator kehrt zurueck, OHNE den Kern zu starten -> nachholen."""
        self.tracing_an()

        def _traceable(**_kw):
            return lambda fn: (lambda **felder: "nie gelaufen")

        self.langsmith_attrappe(_traceable)
        rc = cli_adapter._mit_trace(self.fn(rc=7), self.args())
        self.assertEqual(rc, 7, "der Exit muss vom nachgeholten Lauf kommen")
        self.assertEqual(len(self.laeufe), 1, "genau einmal, nicht null")

    def test_kern_wird_zweimal_gerufen(self):
        """Dekorator startet den Kern zweimal -> zweiter Start verweigert."""
        self.tracing_an()

        def _traceable(**_kw):
            def _deko(fn):
                def _huelle(**felder):
                    fn(**felder)
                    return fn(**felder)      # zweiter Start
                return _huelle
            return _deko

        self.langsmith_attrappe(_traceable)
        rc = cli_adapter._mit_trace(self.fn(rc=2), self.args())
        self.assertEqual(rc, 2, "der Exit des ERSTEN Laufs gilt")
        self.assertEqual(len(self.laeufe), 1, "der Modell-Lauf darf sich nie wiederholen")


class TestGeschluckteAusnahme(TraceHuelleBasis):
    """Audit-Runde 2, Blocker 1+2: die Trace-Schicht verschluckt oder ERSETZT
    die Ausnahme des Laufs. Genau diese Faelle fehlten in Runde 1 — und genau
    hier lief der Modell-Lauf zweimal (selbst reproduziert: 2 Laeufe)."""

    def _traceable_schluckt(self):
        def _traceable(**_kw):
            def _deko(kern):
                def _huelle(**felder):
                    try:
                        return kern(**felder)
                    except Exception:
                        return None            # schluckt still
                return _huelle
            return _deko
        return _traceable

    def test_geschluckte_ausnahme_startet_keinen_zweiten_lauf(self):
        self.tracing_an()
        self.langsmith_attrappe(self._traceable_schluckt())

        def _fn(args):
            self.laeufe.append(args)
            raise ValueError("Lauf gescheitert")

        with self.assertRaises(ValueError):
            cli_adapter._mit_trace(_fn, self.args())
        self.assertEqual(len(self.laeufe), 1,
                         "der Lauf darf nach einer geschluckten Ausnahme NICHT wiederholt werden")

    def test_ersetzte_ausnahme_wird_nicht_weitergereicht(self):
        """Die Trace-Schicht faengt die Lauf-Ausnahme und wirft eine eigene."""
        self.tracing_an()

        def _traceable(**_kw):
            def _deko(kern):
                def _huelle(**felder):
                    try:
                        return kern(**felder)
                    except Exception:
                        raise RuntimeError("Trace-Ersatzfehler")
                return _huelle
            return _deko

        self.langsmith_attrappe(_traceable)

        def _fn(args):
            self.laeufe.append(args)
            raise ValueError("die ECHTE Ursache")

        with self.assertRaises(ValueError) as ctx:
            cli_adapter._mit_trace(_fn, self.args())
        self.assertIn("ECHTE Ursache", str(ctx.exception))
        self.assertEqual(len(self.laeufe), 1)

    def test_geschlucktes_abbruchsignal_bleibt_abbruchsignal(self):
        """KeyboardInterrupt darf nicht durch eine Trace-Ausnahme ersetzt werden."""
        self.tracing_an()

        def _traceable(**_kw):
            def _deko(kern):
                def _huelle(**felder):
                    try:
                        return kern(**felder)
                    except BaseException:
                        raise RuntimeError("Trace-Ersatzfehler")
                return _huelle
            return _deko

        self.langsmith_attrappe(_traceable)

        def _fn(args):
            self.laeufe.append(args)
            raise KeyboardInterrupt()

        with self.assertRaises(KeyboardInterrupt):
            cli_adapter._mit_trace(_fn, self.args())
        self.assertEqual(len(self.laeufe), 1)


class TestAdversarial(TraceHuelleBasis):
    """Audit-Runde 3: die zwei Angriffe, die der abgebrochene Prüfer benannte,
    bevor er ausfiel. Selbst nachgestellt statt weggewinkt."""

    def test_verzoegerter_kernstart_startet_keinen_zweiten_lauf(self):
        """Die Trace-Schicht startet den Kern ERST NACH ihrer Rueckkehr."""
        self.tracing_an()
        spaeter = []

        def _traceable(**_kw):
            def _deko(kern):
                def _huelle(**felder):
                    spaeter.append(lambda: kern(**felder))   # nur vormerken
                    return None
                return _huelle
            return _deko

        self.langsmith_attrappe(_traceable)
        rc = cli_adapter._mit_trace(self.fn(rc=6), self.args())
        self.assertEqual(rc, 6)
        self.assertEqual(len(self.laeufe), 1, "der Nachhol-Lauf ist der einzige")

        # Jetzt holt die Trace-Schicht den Kern verspaetet nach — der Einmal-
        # Riegel muss ihn abweisen, statt den Modell-Lauf zu wiederholen.
        with self.assertRaises(RuntimeError):
            spaeter[0]()
        self.assertEqual(len(self.laeufe), 1, "auch verzoegert: nie ein zweiter Lauf")

    def test_ersatz_durch_baseexception_verdraengt_die_ursache_nicht(self):
        """Der Ersatz ist KEIN Exception — die echte Ursache muss trotzdem raus."""
        self.tracing_an()

        class EigenesSignal(BaseException):
            pass

        def _traceable(**_kw):
            def _deko(kern):
                def _huelle(**felder):
                    try:
                        return kern(**felder)
                    except BaseException:
                        raise EigenesSignal("Ersatz aus der Trace-Schicht")
                return _huelle
            return _deko

        self.langsmith_attrappe(_traceable)

        def _fn(args):
            self.laeufe.append(args)
            raise ValueError("die ECHTE Ursache")

        with self.assertRaises(ValueError) as ctx:
            cli_adapter._mit_trace(_fn, self.args())
        self.assertIn("ECHTE Ursache", str(ctx.exception))
        self.assertEqual(len(self.laeufe), 1)

    def test_signal_aus_der_trace_schicht_bleibt_signal(self):
        """Gegenprobe: ohne Lauf-Ausnahme muss ein Signal unveraendert durch."""
        self.tracing_an()

        def _traceable(**_kw):
            def _deko(kern):
                def _huelle(**felder):
                    kern(**felder)
                    raise KeyboardInterrupt()
                return _huelle
            return _deko

        self.langsmith_attrappe(_traceable)
        with self.assertRaises(KeyboardInterrupt):
            cli_adapter._mit_trace(self.fn(rc=0), self.args())
        self.assertEqual(len(self.laeufe), 1)


class TestAbbruchSignale(TraceHuelleBasis):
    """Audit-Runde 1, Blocker 2: Strg-C und sys.exit duerfen nicht verschluckt werden."""

    def _traceable_durchreicher(self):
        def _traceable(**_kw):
            return lambda fn: (lambda **felder: fn(**felder))
        return _traceable

    def test_keyboardinterrupt_vor_dem_lauf_startet_keinen_lauf(self):
        self.tracing_an()

        def _traceable(**_kw):
            raise KeyboardInterrupt()

        self.langsmith_attrappe(_traceable)
        with self.assertRaises(KeyboardInterrupt):
            cli_adapter._mit_trace(self.fn(rc=0), self.args())
        self.assertEqual(len(self.laeufe), 0, "nach Strg-C darf KEIN Lauf mehr starten")

    def test_systemexit_nach_dem_lauf_wird_nicht_verschluckt(self):
        self.tracing_an()

        def _traceable(**_kw):
            def _deko(fn):
                def _huelle(**felder):
                    fn(**felder)
                    raise SystemExit(9)
                return _huelle
            return _deko

        self.langsmith_attrappe(_traceable)
        with self.assertRaises(SystemExit) as ctx:
            cli_adapter._mit_trace(self.fn(rc=0), self.args())
        self.assertEqual(ctx.exception.code, 9)

    def test_keyboardinterrupt_aus_dem_lauf_geht_durch(self):
        self.tracing_an()
        self.langsmith_attrappe(self._traceable_durchreicher())

        def _fn(args):
            self.laeufe.append(args)
            raise KeyboardInterrupt()

        with self.assertRaises(KeyboardInterrupt):
            cli_adapter._mit_trace(_fn, self.args())
        self.assertEqual(len(self.laeufe), 1)


class TestErgebnisFelder(TraceHuelleBasis):
    """Audit-Runde 1, Blocker 3: die zugesicherten Lauf-Werte muessen im Trace stehen."""

    def setUp(self):
        super().setUp()
        self._alt_slot = dict(cli_adapter._LETZTER_LAUF)

    def tearDown(self):
        cli_adapter._LETZTER_LAUF.clear()
        cli_adapter._LETZTER_LAUF.update(self._alt_slot)
        super().tearDown()

    def test_ergebnis_traegt_die_vier_lauf_werte(self):
        cli_adapter._LETZTER_LAUF.clear()
        cli_adapter._LETZTER_LAUF.update({
            "duration_s": 12.5, "returncode": 0,
            "run_status": "ok", "abbruch_grund": None})
        ergebnis = cli_adapter._trace_ergebnis(0)
        self.assertEqual(ergebnis["exit_code"], 0)
        for feld in cli_adapter.TRACE_ERGEBNIS_FELDER:
            self.assertIn(feld, ergebnis)

    def test_kein_modelltext_im_ergebnis(self):
        cli_adapter._LETZTER_LAUF.clear()
        cli_adapter._LETZTER_LAUF.update({
            "run_status": "ok", "raw_output": "GEHEIME MODELLANTWORT",
            "stderr_tail": "auch nicht"})
        ergebnis = cli_adapter._trace_ergebnis(0)
        self.assertNotIn("raw_output", ergebnis)
        self.assertNotIn("stderr_tail", ergebnis)
        self.assertNotIn("GEHEIM", repr(ergebnis))

    def test_slot_wird_vor_dem_lauf_geleert(self):
        """Kein Wert eines frueheren Laufs darf am neuen Eintrag haengen."""
        self.tracing_an()
        cli_adapter._LETZTER_LAUF.update({"run_status": "alt-und-falsch"})
        gesehen = {}

        def _traceable(**_kw):
            def _deko(fn):
                def _huelle(**felder):
                    gesehen["ergebnis"] = fn(**felder)
                    return gesehen["ergebnis"]
                return _huelle
            return _deko

        self.langsmith_attrappe(_traceable)
        cli_adapter._mit_trace(self.fn(rc=0), self.args())
        self.assertNotIn("run_status", gesehen["ergebnis"])

    def test_cmd_run_fuellt_den_slot(self):
        """Verdrahtung: cmd_run muss den Slot ueberhaupt befuellen."""
        quelle = Path(cli_adapter.__file__).read_text(encoding="utf-8")
        self.assertIn("_LETZTER_LAUF.update({", quelle)

    def test_frueher_rueckweg_laesst_keine_alten_werte_stehen(self):
        """Audit-Runde 2, Befund 4: ECHTER frueher Return aus cmd_run.

        Kein Quelltext-Vergleich, sondern der Lauf selbst: cmd_run bricht an der
        fehlenden Prompt-Datei ab (erster Rueckweg) — danach darf im Slot kein
        Wert des vorherigen Laufs mehr stehen.
        """
        cli_adapter._LETZTER_LAUF.update({
            "run_status": "ok", "duration_s": 99.9,
            "returncode": 0, "abbruch_grund": None})
        args = self.args()
        args.prompt_file = str(Path(__file__).parent / "gibt-es-nicht-4711.md")
        args.model = "opencode-go/glm-5.3-flash"  # Freigabe vor dem geprueften Prompt-Rueckweg.
        rc = cli_adapter.cmd_run(args)
        self.assertEqual(rc, cli_adapter.EX_RUN_ERROR)
        self.assertEqual(cli_adapter._LETZTER_LAUF, {},
                         "der Slot muss beim fruehen Rueckweg LEER sein")
        self.assertEqual(cli_adapter._trace_ergebnis(rc), {"exit_code": rc},
                         "keine erfundenen Lauf-Werte ohne Lauf")

    def test_ende_zu_ende_ergebnisfelder_erreichen_die_trace_schicht(self):
        """Was cmd_run ablegt, muss beim Dekorator ankommen — nicht nur im Slot."""
        self.tracing_an()
        gesehen = {}

        def _traceable(**_kw):
            def _deko(kern):
                def _huelle(**felder):
                    gesehen["ergebnis"] = kern(**felder)
                    return gesehen["ergebnis"]
                return _huelle
            return _deko

        self.langsmith_attrappe(_traceable)

        def _fn(args):
            self.laeufe.append(args)
            cli_adapter._LETZTER_LAUF.update({
                "duration_s": 1.5, "returncode": 0,
                "run_status": "ok", "abbruch_grund": None})
            return 0

        cli_adapter._mit_trace(_fn, self.args())
        self.assertEqual(gesehen["ergebnis"]["exit_code"], 0)
        self.assertEqual(gesehen["ergebnis"]["run_status"], "ok")
        self.assertEqual(gesehen["ergebnis"]["duration_s"], 1.5)


class TestFelder(TraceHuelleBasis):

    def test_prompt_fassung_deterministisch_und_zeilenenden(self):
        wert = cli_adapter.prompt_fassung("a\nb")
        self.assertRegex(wert, r"^[0-9a-f]{12}$")
        self.assertEqual(wert, cli_adapter.prompt_fassung("a\r\nb"))
        self.assertEqual(wert, cli_adapter.prompt_fassung("a\nb"))
        self.assertEqual(cli_adapter.prompt_fassung(""), "e3b0c44298fc")
        self.assertEqual(cli_adapter.prompt_fassung_argument("ABCDEF123456"), "abcdef123456")

    def test_prompt_fassung_fehlt_ohne_angabe(self):
        self.tracing_an()
        gesehen = {}

        def traceable(**_kw):
            def deko(kern):
                def huelle(**felder):
                    gesehen.update(felder)
                    return kern(**felder)
                return huelle
            return deko

        self.langsmith_attrappe(traceable)
        cli_adapter._mit_trace(self.fn(), self.args())
        self.assertNotIn("prompt_fassung", gesehen)
        self.assertNotIn("prompt_fassung", gesehen["langsmith_extra"]["metadata"])

    def test_a11_prompt_vorlage_nicht_pruefstoff_an_huelle(self):
        import gegencheck
        from unittest.mock import patch

        self.tracing_an()
        gesehen = []

        def traceable(**_kw):
            def deko(kern):
                def huelle(**felder):
                    gesehen.append(felder["langsmith_extra"]["metadata"]["prompt_fassung"])
                    self.assertEqual(felder["prompt_fassung"], gesehen[-1])
                    return kern(**felder)
                return huelle
            return deko

        def warte(argv, puls_datei, **_kw):
            wert = argv[argv.index("--prompt-fassung") + 1]
            cli_adapter._mit_trace(self.fn(), self.args(prompt_fassung=wert))
            return 0, '{"raw_output":"GO","meta":{"returncode":0}}', ""

        self.langsmith_attrappe(traceable)
        with tempfile.TemporaryDirectory() as ordner:
            pfad = Path(ordner) / "auftrag.md"
            with patch.object(gegencheck.adapter_puls, "warte_beobachtet", warte):
                for rohtext in ("Papier A", "Papier B"):
                    pfad.write_text(gegencheck.prompt_mit_format(rohtext, "plan"), encoding="utf-8")
                    gegencheck.run_adapter("claude", "test", pfad, 0, pruef_art="plan")
                with patch.object(gegencheck, "PROMPT_ROLLEN_BLOCK", "Andere Vorlage\n"):
                    pfad.write_text(gegencheck.prompt_mit_format("Papier B", "plan"), encoding="utf-8")
                    gegencheck.run_adapter("claude", "test", pfad, 0, pruef_art="plan")
        self.assertEqual(gesehen[0], gesehen[1])
        self.assertNotEqual(gesehen[1], gesehen[2])

    def test_prompt_fassung_ungueltig_argparse(self):
        for wert in ("xyz", "", "123456789ab", "123456789abcd", "abcdef12345g"):
            with self.subTest(wert=wert), self.assertRaises(SystemExit) as exc:
                cli_adapter.main(["run", "--cli", "claude", "--model", "test",
                                  "--prompt-file", "nicht-gelesen.md", "--prompt-fassung", wert])
            self.assertEqual(exc.exception.code, 2)

    def test_fehlende_kennung_wird_sichtbar_nicht_still(self):
        felder = cli_adapter._trace_felder(self.args(set_id=None, welle_id=None))
        self.assertEqual(felder["set_id"], cli_adapter.TRACE_UNBEKANNT)
        self.assertEqual(felder["welle_id"], cli_adapter.TRACE_UNBEKANNT)

    def test_kein_prompt_und_keine_antwort_im_trace(self):
        """Die Kern-Zusicherung von S1a-1: nur Huelle, kein Inhalt.

        Die Feldmenge bleibt eine GESCHLOSSENE Allowlist — das ist der Sinn
        dieses Tests. Sie waechst nur, wenn eine Etappe ein Feld bewusst
        hinzunimmt, und dann sichtbar hier: S1c (SYS-SICHTBARKEIT-01) hat
        `anlass` ergaenzt (bau/pruefung/panel/abnahme/smoke). E11b-0 hat
        `pruef_art` ergaenzt (plan/audit/kontra/smoke). `effort` steht nicht
        dabei, weil es nur bei gesetztem Wert mitreist. W1c-E1 (#1502): `rolle`
        steht bei opencode IMMER dabei — das Maschinen-Schild zaehlt als gesetzt.
        """
        args = self.args()
        args.prompt_file = "/geheim/prompt.md"
        args.timeout = 900
        felder = cli_adapter._trace_felder(args)
        self.assertEqual(set(felder),
                         {"cli", "model", "set_id", "welle_id", "anlass",
                          "pruef_art", "rolle", "konto", "kostenart"})
        self.assertNotIn("prompt.md", repr(felder))

    def test_cli_und_model_bekommen_keinen_platzhalter(self):
        """Audit-Runde 1, Befund 4: Platzhalter gilt NUR fuer set_id/welle_id."""
        felder = cli_adapter._trace_felder(self.args(cli=None, model=None))
        self.assertNotEqual(felder["cli"], cli_adapter.TRACE_UNBEKANNT)
        self.assertNotEqual(felder["model"], cli_adapter.TRACE_UNBEKANNT)

    def test_optionale_felder_nur_wenn_gesetzt(self):
        # W1c-E1 (#1502): ohne Rolle traegt opencode das Maschinen-Schild,
        # ein CLI ohne Schild (claude) bleibt ohne Merkmal.
        ohne = cli_adapter._trace_felder(self.args())
        self.assertEqual(ohne["rolle"], cli_adapter.OC_MASCHINEN_ROLLE)
        self.assertNotIn("rolle", cli_adapter._trace_felder(self.args(cli="claude")))
        self.assertNotIn("effort", ohne)
        mit = cli_adapter._trace_felder(self.args(rolle="ks-code-auditor", effort="high"))
        self.assertEqual(mit["rolle"], "ks-code-auditor")
        self.assertEqual(mit["effort"], "high")

    def test_pruefkennungen_stehen_in_feldern_und_metadaten(self):
        self.tracing_an()
        gesehen = {}

        def _traceable(**_kw):
            def _deko(kern):
                def _huelle(**felder):
                    gesehen.update(felder)
                    return kern(**felder)
                return _huelle
            return _deko

        self.langsmith_attrappe(_traceable)
        werte = {
            "pruefung_id": "abc123", "pruef_runde": "2",
            "pruef_platz": "1", "pruef_versuch": "3",
            "prompt_fassung": "123456abcdef",
        }
        cli_adapter._mit_trace(self.fn(), self.args(**werte))
        for name, wert in werte.items():
            self.assertEqual(gesehen[name], wert)
            self.assertEqual(gesehen["langsmith_extra"]["metadata"][name], wert)

    def test_pruefkennungen_fehlen_ohne_angabe_vollstaendig(self):
        felder = cli_adapter._trace_felder(self.args())
        for name in (
            "pruefung_id", "pruef_runde", "pruef_platz", "pruef_versuch",
        ):
            self.assertNotIn(name, felder)
            self.assertNotEqual(felder.get(name), cli_adapter.TRACE_UNBEKANNT)

    def test_pruefkennungen_aendern_bei_ausgeschalteter_mitschrift_nichts(self):
        self.tracing_aus()
        rc = cli_adapter._mit_trace(
            self.fn(rc=4),
            self.args(pruefung_id="abc", pruef_runde="1",
                      pruef_platz="0", pruef_versuch="0"),
        )
        self.assertEqual(rc, 4)
        self.assertEqual(len(self.laeufe), 1)

    def test_felder_sind_durchweg_zeichenketten(self):
        """Grund: eine Serialisierung kann an Nicht-Strings scheitern."""
        for wert in cli_adapter._trace_felder(self.args(effort=3)).values():
            self.assertIsInstance(wert, str)


class TestVerdrahtung(TraceHuelleBasis):

    def test_main_reicht_run_durch_die_huelle(self):
        """main() ruft cmd_run NICHT mehr direkt — sonst greift S1a-1 nie."""
        quelle = Path(cli_adapter.__file__).read_text(encoding="utf-8")
        self.assertIn("_mit_trace(cmd_run, args)", quelle)

    def test_langsmith_wird_nicht_auf_modulebene_importiert(self):
        """Zeile 2 sichert 'Reine Stdlib' zu — der Import gehoert in die Huelle."""
        kopf = Path(cli_adapter.__file__).read_text(encoding="utf-8").split("def _trace_an")[0]
        for zeile in kopf.splitlines():
            nackt = zeile.strip()
            self.assertFalse(nackt.startswith("import langsmith"), zeile)
            self.assertFalse(nackt.startswith("from langsmith"), zeile)


class TestBaum1RunIdUndFaden(TraceHuelleBasis):
    """BAUM-1 (W-LANGFUSE-BAUM-1, E0): Run-ID vorab festlegen, Faden als
    Huellen-Merkmal `ks_tp` mitgeben — im Kind-Env (beide Zweige) muss
    DENSELBEN Faden ankommen wie an der Huelle, abgeleitet aus der Run-ID.
    Kein Netz: die echte Umrechnung und ein echter OpenTelemetry-Kontext
    (NonRecordingSpan) nach der Bauart der Huelle."""

    def setUp(self):
        super().setUp()
        cli_adapter._TRACEPARENT.clear()

    def tearDown(self):
        cli_adapter._TRACEPARENT.clear()
        super().tearDown()

    def test_run_id_wird_vorab_geschickt_und_merkmale_fuehren_denselben_faden(self):
        gesehen = {}

        def traceable(name=None, run_type=None):
            def deko(f):
                def gehuellt(*a, **kw):
                    gesehen.update(kw)
                    return f(**{k: v for k, v in kw.items()
                                if k != "langsmith_extra"})
                return gehuellt
            return deko

        self.langsmith_attrappe(traceable)
        self.tracing_an()
        cli_adapter._mit_trace(self.fn(), self.args())
        extra = gesehen["langsmith_extra"]
        run_id = extra.get("run_id")
        self.assertIsInstance(run_id, uuid.UUID)
        faden = cli_adapter._faden_aus_run_id(run_id)
        self.assertEqual(extra["metadata"].get(cli_adapter.TRACE_FADEN_MERKMAL),
                         faden)
        # Abgeleitet heißt: dieselbe Umrechnung des Anbieters — W3C-Aufbau
        # `00-<32 Hex>-<16 Hex>-01`, belegt
        # langsmith/_internal/_otel_utils.py:6-31 + run_trees.py:378-382.
        self.assertEqual(
            faden,
            "00-%s-%s-01" % (run_id.hex, run_id.bytes[:8].hex()))

    def test_faden_im_kind_env_gleicht_ks_tp_aus_der_run_id(self):
        from opentelemetry.trace import (
            NonRecordingSpan, SpanContext, TraceFlags, TraceState, use_span)
        from langsmith._internal._otel_utils import (
            get_otel_trace_id_from_uuid, get_otel_span_id_from_uuid)

        gesehen = {}
        gleich_aus = []
        gleich_fn = {}

        def traceable(name=None, run_type=None):
            def deko(f):
                def gehuellt(*a, **kw):
                    gesehen.update(kw)
                    felder = {k: v for k, v in kw.items()
                              if k != "langsmith_extra"}
                    uid = (kw.get("langsmith_extra") or {}).get("run_id")
                    ctx = SpanContext(
                        trace_id=get_otel_trace_id_from_uuid(uid),
                        span_id=get_otel_span_id_from_uuid(uid),
                        is_remote=False,
                        trace_flags=TraceFlags(TraceFlags.SAMPLED),
                        trace_state=TraceState())
                    # Ein echter Kontext, wie die echte Huelle ihn setzt —
                    # der Kern fuellt hier den Faden-Slot und der Lauf liest
                    # ihn gleich wieder (genau der echte Pfad).
                    with use_span(NonRecordingSpan(ctx)):
                        return f(**felder)
                return gehuellt
            return deko

        def lesender_fn(args):
            gleich_aus.append(args)
            gleich_fn["werte"] = {
                "faden": cli_adapter._traceparent(),
                "opencode": cli_adapter._kind_telemetrie("opencode", args),
                "claude": cli_adapter._kind_telemetrie(
                    "claude", types.SimpleNamespace(
                        cli="claude", model="glm-5.2", set_id=None,
                        welle_id=None, anlass=None, rolle=None, effort=None)),
            }
            return 0

        self.langsmith_attrappe(traceable)
        self.tracing_an()
        cli_adapter._mit_trace(lesender_fn, self.args())
        ks_tp = gesehen["langsmith_extra"]["metadata"].get(
            cli_adapter.TRACE_FADEN_MERKMAL)
        gleich = gleich_fn["werte"].copy()
        self.assertEqual(gleich["faden"], ks_tp)
        self.assertEqual(gleich["opencode"]["OPENCODE_TRACEPARENT"], ks_tp)
        self.assertEqual(
            gleich["claude"]["OTEL_RESOURCE_ATTRIBUTES"].split(
                "ks.traceparent=", 1)[1], ks_tp)

    def test_fail_open_ohne_umrechnung(self):
        """Kann das Paket den Faden nicht hergeben, fehlt nur das Merkmal —
        kein Bruch, kein stiller Ersatz."""
        self.assertIsNone(cli_adapter._faden_aus_run_id("keine-uuid"))
        self.assertIsNone(cli_adapter._faden_aus_run_id(None))


class TestE1a1Modus(TraceHuelleBasis):
    """E1a-1 (SYS-LANGSTACK-01): der Anbieter-Schalter fuer den OTel-Weg.

    Festgenagelt wird wieder NICHT "die Spur kommt an" (Fremddienst), sondern:
    der Schalter wird gesetzt, wenn er leer ist, und NIE ueberschrieben, wenn der
    Aufrufer selbst etwas vorgibt.
    """

    def setUp(self):
        super().setUp()
        self._alt_modus = cli_adapter.os.environ.get(cli_adapter.TRACE_MODUS_VAR)

    def tearDown(self):
        if self._alt_modus is None:
            cli_adapter.os.environ.pop(cli_adapter.TRACE_MODUS_VAR, None)
        else:
            cli_adapter.os.environ[cli_adapter.TRACE_MODUS_VAR] = self._alt_modus
        super().tearDown()

    def test_setzt_den_sdk_schalter_fuer_traceable(self):
        """E6a: bei `KS_SPUREN_AN` an und OHNE `LANGSMITH_TRACING` setzt die
        Huelle den SDK-Schalter im eigenen Prozess (Vertrag von `@traceable`)."""
        cli_adapter.os.environ.pop("LANGSMITH_TRACING", None)
        self.tracing_an()
        cli_adapter._trace_modus_setzen()
        self.assertEqual(cli_adapter.os.environ["LANGSMITH_TRACING"], "true")

    def test_setzt_den_sdk_schalter_auch_gegen_einen_alten_wert(self):
        """E6a: bewusst IMMER gesetzt, nicht nur wenn leer — bei KS_SPUREN_AN
        an entscheidet allein der neue Schalter."""
        cli_adapter.os.environ["LANGSMITH_TRACING"] = "false"
        self.tracing_an()
        cli_adapter._trace_modus_setzen()
        self.assertEqual(cli_adapter.os.environ["LANGSMITH_TRACING"], "true")

    def test_setzt_den_modus_wenn_leer(self):
        cli_adapter.os.environ.pop(cli_adapter.TRACE_MODUS_VAR, None)
        cli_adapter._trace_modus_setzen()
        self.assertEqual(cli_adapter.os.environ[cli_adapter.TRACE_MODUS_VAR],
                         cli_adapter.TRACE_MODUS)

    def test_ueberschreibt_die_vorgabe_des_aufrufers_nie(self):
        cli_adapter.os.environ[cli_adapter.TRACE_MODUS_VAR] = "langsmith"
        cli_adapter._trace_modus_setzen()
        self.assertEqual(cli_adapter.os.environ[cli_adapter.TRACE_MODUS_VAR],
                         "langsmith")

    def test_leerer_wert_gilt_als_nicht_gesetzt(self):
        cli_adapter.os.environ[cli_adapter.TRACE_MODUS_VAR] = "   "
        cli_adapter._trace_modus_setzen()
        self.assertEqual(cli_adapter.os.environ[cli_adapter.TRACE_MODUS_VAR],
                         cli_adapter.TRACE_MODUS)

    def test_huelle_setzt_den_modus_vor_dem_import(self):
        """Ohne Schalter kein Modus — Riegel 1 liegt davor."""
        cli_adapter.os.environ.pop(cli_adapter.TRACE_MODUS_VAR, None)
        self.tracing_aus()
        cli_adapter._mit_trace(self.fn(), self.args())
        self.assertNotIn(cli_adapter.TRACE_MODUS_VAR, cli_adapter.os.environ)
        self.assertEqual(len(self.laeufe), 1)


class TestE1a1Faden(TraceHuelleBasis):
    """E1a-1: der W3C-Faden an das Kind — vorhanden oder sauber abwesend."""

    def setUp(self):
        super().setUp()
        cli_adapter._TRACEPARENT.clear()
        self._alt_prop = sys.modules.get("opentelemetry.propagate")

    def tearDown(self):
        cli_adapter._TRACEPARENT.clear()
        if self._alt_prop is None:
            sys.modules.pop("opentelemetry.propagate", None)
        else:
            sys.modules["opentelemetry.propagate"] = self._alt_prop
        super().tearDown()

    def propagate_attrappe(self, wert):
        """Fake-`opentelemetry.propagate.inject`, das `wert` einsetzt (oder nichts)."""
        modul = types.ModuleType("opentelemetry.propagate")

        def _inject(traeger, *a, **kw):
            if wert is not None:
                traeger["traceparent"] = wert

        modul.inject = _inject
        sys.modules["opentelemetry.propagate"] = modul
        return modul

    def test_faden_wird_gelesen_wenn_eine_spur_offen_ist(self):
        self.propagate_attrappe("00-1234-5678-01")
        self.assertEqual(cli_adapter._traceparent(), "00-1234-5678-01")

    def test_ohne_offene_spur_kein_faden(self):
        self.propagate_attrappe(None)
        self.assertIsNone(cli_adapter._traceparent())

    def test_fehler_beim_lesen_bricht_den_lauf_nicht(self):
        modul = types.ModuleType("opentelemetry.propagate")

        def _inject(traeger, *a, **kw):
            raise RuntimeError("kaputt")

        modul.inject = _inject
        sys.modules["opentelemetry.propagate"] = modul
        self.assertIsNone(cli_adapter._traceparent())

    def test_huelle_legt_den_faden_vor_dem_lauf_ab(self):
        """`_spawn` muss ihn beim Start des Kindes schon finden."""
        self.propagate_attrappe("00-abcd-ef01-01")
        gesehen = []

        def fn(args):
            gesehen.append(dict(cli_adapter._TRACEPARENT))
            return 0

        def traceable(name=None, run_type=None):
            def deko(f):
                return f
            return deko

        self.langsmith_attrappe(traceable)
        self.tracing_an()
        cli_adapter._mit_trace(fn, self.args())
        self.assertEqual(gesehen, [{cli_adapter.TRACEPARENT_VAR: "00-abcd-ef01-01"}])

    def test_slot_wird_vor_jedem_lauf_geleert(self):
        """Kein Faden eines frueheren Laufs darf stehenbleiben."""
        cli_adapter._TRACEPARENT[cli_adapter.TRACEPARENT_VAR] = "alt"
        self.propagate_attrappe(None)

        def traceable(name=None, run_type=None):
            def deko(f):
                return f
            return deko

        self.langsmith_attrappe(traceable)
        self.tracing_an()
        cli_adapter._mit_trace(self.fn(), self.args())
        self.assertEqual(cli_adapter._TRACEPARENT, {})

    def test_faden_geht_als_extra_an_clean_child_env(self):
        """Verdrahtung: `_spawn` reicht den Slot durch, nicht die rohe Umgebung.
        Seit E1a-2 teilt er sich den extra-Aufruf mit der Kind-Telemetrie
        (Claude-Zweig) — beide Slots muessen in demselben Merge auftauchen.
        W-OC-TITEL-SOFORT-1 fuegt dort auch die OpenCode-Sub-Marke hinzu."""
        quelle = Path(cli_adapter.__file__).read_text(encoding="utf-8")
        self.assertIn(
            "clean_child_env(extra={**_KIND_TELEMETRIE, **_TRACEPARENT,\n"
            "                                   **(extra_env or {}),\n"
            "                                   **(oc_sitzung_art.OC_SUB_ENV\n"
            "                                      if cli == \"opencode\" else {})} or None)",
            quelle)


class TestE1a1Metadaten(TraceHuelleBasis):
    """E1a-1: unsere drei Werte gehen ZUSAETZLICH als Metadaten mit."""

    def test_metadaten_tragen_set_welle_anlass(self):
        gesehen = {}

        def traceable(name=None, run_type=None):
            def deko(f):
                def gehuellt(*a, **kw):
                    gesehen.update(kw)
                    return f(*a, **{k: v for k, v in kw.items()
                                    if k != "langsmith_extra"})
                return gehuellt
            return deko

        self.langsmith_attrappe(traceable)
        self.tracing_an()
        cli_adapter._mit_trace(self.fn(), self.args(anlass="pruefung"))
        extra = gesehen.get("langsmith_extra")
        self.assertIsInstance(extra, dict)
        metadaten = dict(extra["metadata"])
        faden = metadaten.pop(cli_adapter.TRACE_FADEN_MERKMAL, None)
        self.assertEqual(metadaten,
                         {"set_id": "ticket-9001", "welle_id": "W-TEST",
                          "anlass": "pruefung", "pruef_art": "unbekannt",
                          "cli": "opencode", "model": "glm-5.2",
                          "konto": "opencode:opencode", "kostenart": "ungewiss",
                          # W1c-E1 (#1502): opencode-Maschinen-Schild zaehlt.
                          "rolle": cli_adapter.OC_MASCHINEN_ROLLE})
        # BAUM-1: der Faden kommt als Merkmal dazu und gleicht der Run-ID.
        self.assertEqual(faden, cli_adapter._faden_aus_run_id(extra["run_id"]))

    def test_eingabe_felder_bleiben_unveraendert_daneben(self):
        """Der heutige Weg wird NICHT ersetzt — das ist die Reissleine."""
        gesehen = {}

        def traceable(name=None, run_type=None):
            def deko(f):
                def gehuellt(*a, **kw):
                    gesehen.update(kw)
                    return f(*a, **{k: v for k, v in kw.items()
                                    if k != "langsmith_extra"})
                return gehuellt
            return deko

        self.langsmith_attrappe(traceable)
        self.tracing_an()
        cli_adapter._mit_trace(self.fn(), self.args())
        for feld in ("cli", "model", "set_id", "welle_id", "anlass"):
            self.assertIn(feld, gesehen)


@pytest.mark.parametrize("basis", [None, "http://127.0.0.1:19999/"])
def test_traces_endpoint_vorbelegt_geht_an_den_lokalen_sammler(monkeypatch, capsys, basis):
    # Fehler: 0.18.2 bevorzugt sonst das fremde traces-spezifische Ziel.
    fremd = "https://probe:vertraulich@fremd.invalid/v1/traces"
    monkeypatch.delenv(cli_adapter.TRACE_OTLP_VAR, raising=False)
    monkeypatch.delenv("KS_OTEL_COLLECTOR_ENDPOINT", raising=False)
    monkeypatch.setenv("OTEL_EXPORTER_OTLP_TRACES_ENDPOINT", fremd)
    monkeypatch.setenv("LANGSMITH_TRACING", "false")
    monkeypatch.setenv(cli_adapter.TRACE_MODUS_VAR, "otel")
    if basis is not None:
        monkeypatch.setenv("KS_OTEL_COLLECTOR_ENDPOINT", basis)
    ziel = (basis or cli_adapter.OTEL_COLLECTOR_ENDPOINT).rstrip("/") + "/v1/traces"

    cli_adapter._trace_modus_setzen()

    assert os.environ[cli_adapter.TRACE_OTLP_VAR] == ziel
    assert os.environ["OTEL_EXPORTER_OTLP_TRACES_ENDPOINT"] == ziel
    meldung = capsys.readouterr().err
    assert "OTEL_EXPORTER_OTLP_TRACES_ENDPOINT" in meldung
    assert "ueberschrieben" in meldung
    for geheim in (fremd, "vertraulich", "fremd.invalid", ziel):
        assert geheim not in meldung


@pytest.mark.parametrize("vorher", [None, "", "http://127.0.0.1:19999/v1/traces"])
def test_traces_endpoint_folgt_aufruferziel_ohne_falsche_warnung(monkeypatch, capsys, vorher):
    ziel = "http://127.0.0.1:19999/v1/traces"
    monkeypatch.setenv(cli_adapter.TRACE_OTLP_VAR, ziel)
    monkeypatch.setenv("LANGSMITH_TRACING", "false")
    monkeypatch.setenv(cli_adapter.TRACE_MODUS_VAR, "otel")
    if vorher is None:
        monkeypatch.delenv("OTEL_EXPORTER_OTLP_TRACES_ENDPOINT", raising=False)
    else:
        monkeypatch.setenv("OTEL_EXPORTER_OTLP_TRACES_ENDPOINT", vorher)
    cli_adapter._trace_modus_setzen()
    assert os.environ[cli_adapter.TRACE_OTLP_VAR] == ziel
    assert os.environ["OTEL_EXPORTER_OTLP_TRACES_ENDPOINT"] == ziel
    assert capsys.readouterr().err == ""


@pytest.mark.parametrize(
    "basis,pfad,vorher",
    [
        ("", "/v1/traces", None),
        ("/", "/v1/traces", None),
        ("/v1/traces", "/v1/traces", None),
        ("/v1/traces/", "/v1/traces", None),
        ("/v1/traces/?a=b", "/v1/traces?a=b", None),
        ("", "/v1/traces", "/v1/traces"),
        ("?probe=1%2F2&wert=3", "/v1/traces?probe=1%2F2&wert=3", None),
        ("/proxy///?probe=1", "/proxy/v1/traces?probe=1", None),
        ("/v1/traces?probe=1", "/v1/traces?probe=1", None),
        ("/custom/traces", "/custom/traces", None),
    ],
)
def test_basis_ziel_ohne_pfad_wird_vervollstaendigt(monkeypatch, capsys, basis, pfad, vorher):
    # Fehler: eine OTel-Basis ohne Pfad schickt Spuren sonst an /;
    # ein abschliessender Schraegstrich verdoppelt sonst den Spuren-Pfad.
    # Der Nachbartest prueft nur bereits vollstaendige Aufruferziele.
    adresse = "http://127.0.0.1:19999"
    monkeypatch.setenv(cli_adapter.TRACE_OTLP_VAR, adresse + basis)
    monkeypatch.setenv("LANGSMITH_TRACING", "false")
    monkeypatch.setenv(cli_adapter.TRACE_MODUS_VAR, "otel")
    if vorher is None:
        monkeypatch.delenv("OTEL_EXPORTER_OTLP_TRACES_ENDPOINT", raising=False)
    else:
        monkeypatch.setenv("OTEL_EXPORTER_OTLP_TRACES_ENDPOINT", adresse + vorher)

    cli_adapter._trace_modus_setzen()

    assert os.environ[cli_adapter.TRACE_OTLP_VAR] == adresse + pfad
    assert os.environ["OTEL_EXPORTER_OTLP_TRACES_ENDPOINT"] == adresse + pfad
    assert capsys.readouterr().err == ""


@pytest.mark.parametrize("cli", ["claude", "pi", "opencode"])
def test_traces_endpoint_aendert_kind_umgebung_nicht(monkeypatch, cli):
    monkeypatch.setenv("KS_SPUREN_AN", "1")
    monkeypatch.setenv("KS_OTEL_COLLECTOR_ENDPOINT", "http://127.0.0.1:19999")
    monkeypatch.delenv(cli_adapter.TRACE_OTLP_VAR, raising=False)
    monkeypatch.setenv("OTEL_EXPORTER_OTLP_TRACES_ENDPOINT", "https://fremd.invalid/v1/traces")
    monkeypatch.setenv("LANGSMITH_TRACING", "false")
    monkeypatch.setenv(cli_adapter.TRACE_MODUS_VAR, "otel")
    args = Namespace(cli=cli, model="probe", set_id="ticket-9001", welle_id="W-TEST", anlass="probe")
    telemetrie = cli_adapter._kind_telemetrie(cli, args)
    vorher = cli_adapter.clean_child_env(extra=telemetrie)

    cli_adapter._trace_modus_setzen()

    assert cli_adapter._kind_telemetrie(cli, args) == telemetrie
    assert cli_adapter.clean_child_env(extra=telemetrie) == vorher
    if cli == "claude":
        assert vorher["OTEL_EXPORTER_OTLP_TRACES_ENDPOINT"] == "http://127.0.0.1:19999/v1/traces"
    else:
        assert "OTEL_EXPORTER_OTLP_TRACES_ENDPOINT" not in vorher
    assert cli_adapter.TRACE_OTLP_VAR not in vorher


class TestE1a1Ziel(TraceHuelleBasis):
    """E1a-1 Nachbesserung + E6 (W-LANGFUSE-DOPPEL-1): das Sende-Ziel.

    E1a-1: der Anbieter-Helfer baut eine URL, die es nicht gibt — deshalb wird
    der Vollpfad von Hand gesetzt. E6: das Ziel ist seit W-LANGFUSE-DOPPEL-1 der
    LOKALE Sammel-Dienst (Vollpfad wegen des SDK-Befunds, Bauplan B0:248),
    nicht mehr `api.smith.langchain.com`. Siehe Konstanten-Block in
    `cli_adapter.py`.
    """

    def setUp(self):
        super().setUp()
        self._alt = {v: cli_adapter.os.environ.get(v) for v in
                     (cli_adapter.TRACE_MODUS_VAR, cli_adapter.TRACE_OTLP_VAR,
                      "KS_OTEL_COLLECTOR_ENDPOINT")}

    def tearDown(self):
        for name, wert in self._alt.items():
            if wert is None:
                cli_adapter.os.environ.pop(name, None)
            else:
                cli_adapter.os.environ[name] = wert
        super().tearDown()

    def test_setzt_den_vollen_pfad_wenn_leer(self):
        cli_adapter.os.environ.pop(cli_adapter.TRACE_OTLP_VAR, None)
        cli_adapter.os.environ.pop("KS_OTEL_COLLECTOR_ENDPOINT", None)
        cli_adapter._trace_modus_setzen()
        self.assertEqual(cli_adapter.os.environ[cli_adapter.TRACE_OTLP_VAR],
                         cli_adapter.OTEL_COLLECTOR_ENDPOINT + "/v1/traces")

    def test_ziel_ist_der_lokale_sammel_dienst_nicht_langsmith(self):
        """E6: die Huelle geht durch Umbenennung und Fan-out (Bauplan B4)."""
        cli_adapter.os.environ.pop(cli_adapter.TRACE_OTLP_VAR, None)
        cli_adapter.os.environ.pop("KS_OTEL_COLLECTOR_ENDPOINT", None)
        cli_adapter._trace_modus_setzen()
        ziel = cli_adapter.os.environ[cli_adapter.TRACE_OTLP_VAR]
        self.assertTrue(ziel.startswith("http://127.0.0.1:4318/"), ziel)
        self.assertNotIn("smith.langchain.com", ziel)

    def test_pfad_endet_nie_auf_nacktem_otel(self):
        """Genau der 404-Pfad des Anbieters darf nicht herauskommen."""
        cli_adapter.os.environ.pop(cli_adapter.TRACE_OTLP_VAR, None)
        cli_adapter._trace_modus_setzen()
        ziel = cli_adapter.os.environ[cli_adapter.TRACE_OTLP_VAR]
        self.assertFalse(ziel.endswith("/otel"), ziel)
        self.assertTrue(ziel.endswith("/v1/traces"), ziel)

    def test_eigene_basis_wird_uebernommen(self):
        cli_adapter.os.environ.pop(cli_adapter.TRACE_OTLP_VAR, None)
        cli_adapter.os.environ["KS_OTEL_COLLECTOR_ENDPOINT"] = "http://127.0.0.1:19999/"
        cli_adapter._trace_modus_setzen()
        self.assertEqual(cli_adapter.os.environ[cli_adapter.TRACE_OTLP_VAR],
                         "http://127.0.0.1:19999/v1/traces")

    def test_vorgabe_des_aufrufers_bleibt(self):
        cli_adapter.os.environ[cli_adapter.TRACE_OTLP_VAR] = "https://woanders/x"
        cli_adapter._trace_modus_setzen()
        # Neuer Vertrag: Aufrufer-Host und Praefix bleiben, Spuren-Pfad kommt dazu.
        self.assertEqual(cli_adapter.os.environ[cli_adapter.TRACE_OTLP_VAR],
                         "https://woanders/x/v1/traces")


class TestB1AutoWelleId(unittest.TestCase):
    """B1, seit W-ABBAU-3 E5: die Ableitung in cli_adapter kommt aus dem
    Ticket-Ordner (`set_schalter.ticket_kennung_aus_cwd(os.getcwd())`), nicht
    mehr aus einem Claim der früheren Sperrtafel."""

    def setUp(self):
        import set_schalter
        self.set_schalter = set_schalter
        self._orig_getcwd = cli_adapter.os.getcwd

    def tearDown(self):
        cli_adapter.os.getcwd = self._orig_getcwd

    def test_auto_welle_id_aus_ticket_ordner(self):
        ort = self.set_schalter.TICKET_DACH + "1001"
        cli_adapter.os.getcwd = lambda: ort
        self.assertEqual(cli_adapter._auto_welle_id(), "ticket-1001")

    def test_auto_welle_id_ausserhalb_ticket_ordner_ist_none(self):
        cli_adapter.os.getcwd = lambda: PROBE_LAUFWERK + "/01_Agent_ticket-9001"
        self.assertIsNone(cli_adapter._auto_welle_id())


class TestB1MainVerdrahtung(unittest.TestCase):
    """B1: main() leitet ab, wenn --welle-id fehlt; ein explizit gesetzter Wert
    gewinnt."""

    def setUp(self):
        self._orig_trace = cli_adapter._mit_trace
        self._orig_set = cli_adapter._auto_set_id
        self._orig_welle = cli_adapter._auto_welle_id
        self.captured = {}
        cli_adapter._mit_trace = lambda fn, args: self.captured.setdefault("args", args) or 0
        cli_adapter._auto_set_id = lambda: "ticket-9001"

    def tearDown(self):
        cli_adapter._mit_trace = self._orig_trace
        cli_adapter._auto_set_id = self._orig_set
        cli_adapter._auto_welle_id = self._orig_welle

    def _prompt(self):
        tf = tempfile.NamedTemporaryFile("w", suffix="_prompt.txt",
                                         delete=False, encoding="utf-8")
        tf.write("Bitte pruefen.\n")
        tf.close()
        self.addCleanup(os.unlink, tf.name)
        return tf.name

    def test_fehlendes_welle_id_wird_abgeleitet(self):
        cli_adapter._auto_welle_id = lambda: "ticket-1001"
        cli_adapter.main(["run", "--cli", "opencode", "--model", "m",
                          "--prompt-file", self._prompt()])
        args = self.captured["args"]
        self.assertEqual(args.set_id, "ticket-9001")
        self.assertEqual(args.welle_id, "ticket-1001")

    def test_expliziter_wert_gewinnt(self):
        def _darf_nicht(*_a, **_k):
            raise AssertionError("bei explizitem --welle-id nicht ableiten")
        cli_adapter._auto_welle_id = _darf_nicht
        cli_adapter.main(["run", "--cli", "opencode", "--model", "m",
                          "--prompt-file", self._prompt(),
                          "--welle-id", "W-MANUAL"])
        args = self.captured["args"]
        self.assertEqual(args.welle_id, "W-MANUAL")

    def test_kein_ticket_ordner_bleibt_leer_kein_raten(self):
        cli_adapter._auto_welle_id = lambda: None
        cli_adapter.main(["run", "--cli", "opencode", "--model", "m",
                          "--prompt-file", self._prompt()])
        args = self.captured["args"]
        self.assertIsNone(args.welle_id)


class TestB1MerkerReissleine(unittest.TestCase):
    """Seit W-ABBAU-3 E5 gibt es keinen Absturz-Merker mehr: weder ein
    abgeleitetes noch ein manuell mitgegebenes --welle-id startet einen
    Sperrtafel-Subprozess. Ende-zu-Ende durch cmd_run mit gefaketem
    _spawn; gemessen am Subprozess-Weg `lastsicht.run`."""

    def _lauf(self, welle_id, set_id):
        sperrtafel_calls = []
        starts = []
        orig_spawn = cli_adapter._spawn
        orig_bin = cli_adapter._resolve_bin
        orig_run = cli_adapter.lastsicht.run

        def fake_spawn(argv, stdin, timeout, **kw):
            starts.append(argv)
            assert "on_start" not in kw
            return "VERDIKT GO\n", "", 0

        def fang_run(fabrik, argv, *a, **k):
            if any(("welle" + "_locks") in str(teil) for teil in argv):
                sperrtafel_calls.append(list(argv))
            return orig_run(fabrik, argv, *a, **k)

        cli_adapter._spawn = fake_spawn
        cli_adapter._resolve_bin = lambda cli: "fake-bin"
        cli_adapter.lastsicht.run = fang_run
        tf = tempfile.NamedTemporaryFile("w", suffix="_prompt.txt",
                                         delete=False, encoding="utf-8")
        tf.write("Harmloser Prompt.\n")
        tf.close()
        args = Namespace(cli="opencode", model="opencode-go/glm-5.3-flash", prompt_file=tf.name,
                         lauf_rolle="bauer", effort=None, timeout=0, set_id=set_id, welle_id=welle_id)
        try:
            with contextlib.redirect_stdout(io.StringIO()), \
                    contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(cli_adapter.cmd_run(args), cli_adapter.EX_OK)
                self.assertEqual(len(starts), 1, "Sperrtafel-Zusage erreicht den Start")
        finally:
            cli_adapter._spawn = orig_spawn
            cli_adapter._resolve_bin = orig_bin
            cli_adapter.lastsicht.run = orig_run
            os.unlink(tf.name)
        return sperrtafel_calls

    def test_auto_wert_armiert_den_merker_nicht(self):
        self.assertEqual(self._lauf("ticket-1001", "ticket-9001"), [],
                         "kein Sperrtafel-Aufruf aus cmd_run")

    def test_manueller_wert_beruehrt_sperrtafel_nicht(self):
        self.assertEqual(self._lauf("W-MANUAL", "ticket-9001"), [],
                         "kein Sperrtafel-Aufruf aus cmd_run")


class TestB2AgyRolleLabel(unittest.TestCase):
    """B2 (Hans E2): agy traegt --rolle als reines Trace-Merkmal, NICHT als
    Start-Schalter — der Lauf startet (kein EX_USAGE) und _agy_argv bekommt die
    Rolle NICHT. claude bleibt fail-closed abgewiesen."""

    def _argv_und_exit(self, cli, model, rolle):
        captured = {}
        orig_spawn = cli_adapter._spawn
        orig_bin = cli_adapter._resolve_bin

        def fake_spawn(argv, stdin, timeout, **kw):
            captured["argv"] = list(argv)
            # #6530: ohne Ladebeleg im Protokoll zaehlt ein agy-Pruefer-Lauf nicht.
            if "--log-file" in argv:
                Path(argv[argv.index("--log-file") + 1]).write_text(
                    "loaded 1 named hooks\n")
            return "VERDIKT GO\n", "", 0

        cli_adapter._spawn = fake_spawn
        cli_adapter._resolve_bin = lambda c: "fake-bin"
        tf = tempfile.NamedTemporaryFile("w", suffix="_prompt.txt",
                                         delete=False, encoding="utf-8")
        tf.write("Bitte pruefen.\n")
        tf.close()
        args = Namespace(cli=cli, model=model, prompt_file=tf.name,
                         effort=None, timeout=0, rolle=rolle)
        try:
            # #6530: Protokoll-Ort und Home-Haken des Rechners gehoeren nicht zum Test.
            with tempfile.TemporaryDirectory() as ort, \
                    pytest.MonkeyPatch.context() as mp, \
                    contextlib.redirect_stdout(io.StringIO()), \
                    contextlib.redirect_stderr(io.StringIO()):
                mp.setattr(cli_adapter, "AGY_PROMPT_DIR", Path(ort) / "agy")
                mp.setattr(cli_adapter, "echtes_home", lambda: Path(ort) / "heim")
                code = cli_adapter.cmd_run(args)
        finally:
            cli_adapter._spawn = orig_spawn
            cli_adapter._resolve_bin = orig_bin
            os.unlink(tf.name)
        return code, captured.get("argv", [])

    def test_agy_startet_und_argv_traegt_keine_rolle(self):
        code, argv = self._argv_und_exit("agy", "agy/gemini-4-neon-medium", "ks-pruefer")
        self.assertEqual(code, cli_adapter.EX_OK,
                         "agy mit --rolle darf NICHT als EX_USAGE abprallen")
        self.assertNotIn("--rolle", argv,
                         "_agy_argv darf die Rolle NICHT als Start-Schalter bekommen")

    def test_agy_rolle_steht_als_trace_merkmal(self):
        args = Namespace(cli="agy", model="gemini-3.6-flash-low",
                         prompt_file="/geheim/p.md", effort=None, timeout=0,
                         rolle="ks-pruefer")
        felder = cli_adapter._trace_felder(args)
        self.assertEqual(felder["rolle"], "ks-pruefer")

    def test_claude_rolle_bleibt_fail_closed(self):
        """W1c-E1 (#1502): Test-ID bleibt, Erwartung umgedreht — claude traegt
        --rolle wie agy als reines Mitschrift-Feld: kein Exit 2 mehr, aber der
        START bleibt rollenlos (keine Rolle im claude-argv)."""
        code, argv = self._argv_und_exit("claude", "sonnet", "ks-pruefer")
        self.assertEqual(code, cli_adapter.EX_OK,
                         "claude mit --rolle darf NICHT mehr als EX_USAGE abprallen")
        self.assertNotIn("ks-pruefer", argv,
                         "_claude_argv darf die Rolle NICHT bekommen")



class TestW1cRolleUndSet(unittest.TestCase):
    """W1c (#1502): E1 Rolle an jedem Lauf (Etikett, laute Warnung bei Fehlen),
    E2 `set_id` faellt im Ticket-Ordner auf `ticket-<nr>` zurueck."""

    def setUp(self):
        import set_schalter
        self.set_schalter = set_schalter
        self._orig_getcwd = cli_adapter.os.getcwd
        self._orig_trace = cli_adapter._mit_trace

    def tearDown(self):
        cli_adapter.os.getcwd = self._orig_getcwd
        cli_adapter._mit_trace = self._orig_trace

    # --- E1 -------------------------------------------------------------- #
    def test_claude_mit_rolle_traegt_merkmal(self):
        args = Namespace(cli="claude", model="sonnet", rolle="ks-pruefer")
        self.assertEqual(cli_adapter._trace_felder(args)["rolle"], "ks-pruefer")

    def test_lauf_rolle_geht_vor_start_rolle(self):
        args = Namespace(cli="opencode", model="glm-5.2", rolle="ks-pruefer",
                         lauf_rolle="pruefer-audit")
        self.assertEqual(cli_adapter._trace_felder(args)["rolle"], "pruefer-audit")

    def _main(self, *extra):
        gesehen = {}

        def fake_trace(fn, args):
            gesehen["args"] = args
            return 0

        cli_adapter._mit_trace = fake_trace
        tf = tempfile.NamedTemporaryFile("w", suffix="_prompt.txt",
                                         delete=False, encoding="utf-8")
        tf.write("x\n")
        tf.close()
        err = io.StringIO()
        try:
            with contextlib.redirect_stderr(err):
                rc = cli_adapter.main(["run", "--prompt-file", tf.name,
                                       "--set-id", "S", "--welle-id", "W"]
                                      + list(extra))
        finally:
            os.unlink(tf.name)
        return rc, err.getvalue(), gesehen.get("args")

    def test_ohne_rolle_warnt_laut_und_laeuft(self):
        rc, err, args = self._main("--cli", "claude", "--model", "sonnet")
        self.assertEqual(rc, 0, "Warnung darf den Lauf nicht abbrechen")
        self.assertIn("[W1c] WARNUNG", err)
        self.assertIsNotNone(args, "der Lauf muss weiter in die Huelle gehen")

    def test_mit_lauf_rolle_keine_warnung(self):
        rc, err, args = self._main("--cli", "claude", "--model", "sonnet",
                                   "--lauf-rolle", "bauer")
        self.assertEqual(rc, 0)
        self.assertNotIn("[W1c] WARNUNG", err)
        self.assertEqual(cli_adapter._trace_felder(args)["rolle"], "bauer")

    def test_opencode_maschinen_schild_zaehlt_als_gesetzt(self):
        rc, err, _args = self._main("--cli", "opencode", "--model", "glm-5.2")
        self.assertEqual(rc, 0)
        self.assertNotIn("[W1c] WARNUNG", err)

    def test_fremde_lauf_rolle_ist_exit_2(self):
        with self.assertRaises(SystemExit) as fang, \
                contextlib.redirect_stderr(io.StringIO()):
            self._main("--cli", "claude", "--model", "sonnet",
                       "--lauf-rolle", "erfunden")
        self.assertEqual(fang.exception.code, 2)

    # --- E2 -------------------------------------------------------------- #
    def test_auto_set_id_im_ticket_ordner_ist_ticket_kennung(self):
        ort = self.set_schalter.TICKET_DACH + "1502"
        cli_adapter.os.getcwd = lambda: ort
        self.assertEqual(cli_adapter._auto_set_id(), "ticket-1502")

    def test_auto_set_id_ausserhalb_bleibt_none(self):
        cli_adapter.os.getcwd = lambda: PROBE_LAUFWERK + "/01_Agent_ticket-9001"
        self.assertIsNone(cli_adapter._auto_set_id())


class TestVerbrauchBaustein(TraceHuelleBasis):
    """W6 (#1508): `_verbrauch_in_spur` — genau eine Generation, nie geschaetzt."""

    def _attrappe_trace(self):
        gesehen = []

        class _Lauf:
            def __init__(self, kw):
                self.kw = kw

            def __enter__(self):
                return self

            def end(self, outputs=None):
                self.kw["outputs"] = outputs

            def __exit__(self, *a):
                gesehen.append(self.kw)
                return False

        modul = types.ModuleType("langsmith")
        modul.trace = lambda **kw: _Lauf(kw)
        sys.modules["langsmith"] = modul
        return gesehen

    def test_spur_aus_kein_kind_lauf(self):
        self.tracing_aus()
        gesehen = self._attrappe_trace()
        cli_adapter._LETZTER_LAUF.clear()
        r = cli_adapter._verbrauch_in_spur(
            "pi", "glm-5.2", {"input_tokens": 5, "output_tokens": 7})
        self.assertIsNone(r)
        self.assertEqual(gesehen, [])
        self.assertNotIn("verbrauch_quelle", cli_adapter._LETZTER_LAUF)

    def test_spur_an_mit_zahlen_genau_ein_llm_lauf(self):
        self.tracing_an()
        gesehen = self._attrappe_trace()
        cli_adapter._LETZTER_LAUF.clear()
        r = cli_adapter._verbrauch_in_spur(
            "agy", "gemini-3.7", {"input_tokens": 5, "output_tokens": 7,
                                  "cache_read": 2})
        self.assertEqual(r, "agy")
        self.assertEqual(len(gesehen), 1)
        kw = gesehen[0]
        self.assertEqual(kw["run_type"], "llm")
        self.assertEqual(kw["metadata"]["ls_model_name"], "gemini-3.7")
        self.assertEqual(kw["outputs"]["usage_metadata"], {
            "input_tokens": 5, "output_tokens": 7, "total_tokens": 12,
            "input_token_details": {"cache_read": 2}})
        self.assertEqual(cli_adapter._LETZTER_LAUF["verbrauch_quelle"], "agy")

    def test_mit_huellen_faden_wurzel_lauf_unter_dem_faden(self):
        """Audit R1: im OTel-Weg wird die Huelle auf den Faden umgeschrieben; die
        Generation muss deshalb als Wurzel unter dem Faden-Kontext entstehen."""
        from opentelemetry import trace as ot
        self.tracing_an()
        gesehen = self._attrappe_trace()
        innen = []
        modul = sys.modules["langsmith"]
        alt = modul.trace

        def _spaeher(**kw):
            ctx = ot.get_current_span().get_span_context()
            innen.append((ctx.trace_id, ctx.span_id))
            return alt(**kw)

        modul.trace = _spaeher
        faden = "00-" + "ab" * 16 + "-" + "cd" * 8 + "-01"
        cli_adapter._HUELLE_FADEN["tp"] = faden
        try:
            cli_adapter._LETZTER_LAUF.clear()
            r = cli_adapter._verbrauch_in_spur(
                "pi", "m", {"input_tokens": 1, "output_tokens": 2})
        finally:
            cli_adapter._HUELLE_FADEN.clear()
        self.assertEqual(r, "pi")
        self.assertEqual(gesehen[0]["parent"], "ignore")
        self.assertEqual(innen, [(int("ab" * 16, 16), int("cd" * 8, 16))])

    def test_ohne_zahlen_keine_generation_und_merkmal_fehlt(self):
        self.tracing_an()
        for zahlen in (None, {}, {"input_tokens": 5},
                       {"input_tokens": 0, "output_tokens": 0},
                       {"input_tokens": "5", "output_tokens": 1}):
            gesehen = self._attrappe_trace()
            cli_adapter._LETZTER_LAUF.clear()
            self.assertEqual(cli_adapter._verbrauch_in_spur("pi", "m", zahlen), "fehlt")
            self.assertEqual(gesehen, [], zahlen)
            self.assertEqual(cli_adapter._LETZTER_LAUF["verbrauch_quelle"], "fehlt")

    def test_unvollstaendig_keine_generation(self):
        self.tracing_an()
        gesehen = self._attrappe_trace()
        cli_adapter._LETZTER_LAUF.clear()
        self.assertEqual(cli_adapter._verbrauch_in_spur(
            "pi", "m", {"unvollstaendig": True}), "unvollstaendig")
        self.assertEqual(gesehen, [])
        self.assertEqual(cli_adapter._LETZTER_LAUF["verbrauch_quelle"], "unvollstaendig")

    def test_export_fehler_eigener_wert_und_laut(self):
        """B3: Export scheitert trotz echter Zahlen -> `export_fehler` (nicht
        `fehlt`), stderr laut, kein Abbruch."""
        import io
        from unittest import mock
        self.tracing_an()
        modul = types.ModuleType("langsmith")

        def _kaputt(**kw):
            raise RuntimeError("Export kaputt")

        modul.trace = _kaputt
        sys.modules["langsmith"] = modul
        cli_adapter._LETZTER_LAUF.clear()
        with mock.patch("sys.stderr", new_callable=io.StringIO) as err:
            r = cli_adapter._verbrauch_in_spur(
                "pi", "m", {"input_tokens": 5, "output_tokens": 7})
        self.assertEqual(r, "export_fehler")
        self.assertEqual(cli_adapter._LETZTER_LAUF["verbrauch_quelle"], "export_fehler")
        self.assertIn("Export kaputt", err.getvalue())

    def test_merkmal_wandert_in_die_huelle(self):
        self.assertIn("verbrauch_quelle", cli_adapter.TRACE_ERGEBNIS_OPTIONAL)
        cli_adapter._LETZTER_LAUF.clear()
        cli_adapter._LETZTER_LAUF["verbrauch_quelle"] = "fehlt"
        self.assertEqual(cli_adapter._trace_ergebnis(0)["verbrauch_quelle"], "fehlt")

    def test_verbrauch_cache_wandert_in_die_huelle(self):
        self.assertIn("verbrauch_cache", cli_adapter.TRACE_ERGEBNIS_OPTIONAL)
        cli_adapter._LETZTER_LAUF.clear()
        cli_adapter._LETZTER_LAUF["verbrauch_cache"] = "fehlt"
        self.assertEqual(cli_adapter._trace_ergebnis(0)["verbrauch_cache"], "fehlt")


def _pi_generation(monkeypatch, modell, zahlen):
    """Nur SDK-Grenze ersetzen; die echte Verbrauchs-Generation fahren."""
    gesehen = []

    @contextlib.contextmanager
    def trace(**kw):
        lauf = types.SimpleNamespace(end=lambda outputs: kw.update(outputs=outputs))
        yield lauf
        gesehen.append(kw)

    monkeypatch.setitem(sys.modules, "langsmith", types.SimpleNamespace(trace=trace))
    monkeypatch.setattr(cli_adapter, "_trace_an", lambda: True)
    monkeypatch.setattr(cli_adapter, "_LETZTER_LAUF", {})
    monkeypatch.setattr(cli_adapter, "_HUELLE_FADEN", {})
    assert cli_adapter._verbrauch_in_spur("pi", modell, zahlen) == "pi"
    assert len(gesehen) == 1 and gesehen[0]["name"] == "cli_adapter.verbrauch"
    return gesehen[0]


def test_pi_spur_traegt_erwartete_kosten(monkeypatch, capsys):
    """E2 Beispiel 3: Generation -> E1-Definition -> Dollar, nicht USD/Mio.

    Bestehender E1-Weg darf bereits gruen sein; keine Adapter-Rechnung erzwingen.
    Faengt keine echte Langfuse-Rechnung oder Preisdrift zwischen zwei Tagen.
    """
    import json
    from datetime import datetime, timezone
    from scripts import langfuse_modelle as lm
    from scripts.harness_vergleich_messung import listenpreis_kosten

    belege = Path(__file__).resolve().parents[1] / "tests" / "fixtures" / "langfuse_3583"  # V7 (Nachtrag Luecke 6 U1 #5029): die drei Katalog-Auszuege als Test-Daten (Zeilenende kann abweichen), kein Papier-Beleg
    quellen = {lm.OPENCODE_URL: json.loads((belege / "oc_models.json").read_text(encoding="utf-8")),
               lm.MODELSDEV_URL: json.loads((belege / "modelsdev_auszug.json").read_text(encoding="utf-8")),
               lm.MOAT_URL: (belege / "moat_auszug.md").read_text(encoding="utf-8")}
    katalog = lm.preise_abrufen(holen=quellen.__getitem__,
                               jetzt=datetime(2026, 12, 4, tzinfo=timezone.utc))
    zeit = "2026-12-04T00:00:00Z"
    # E0 belegt vorhandene eingebaute OpenAI-Definitionen; der gespeicherte
    # models.dev-Auszug enthaelt fuer OpenAI nur terra. Preise fuer diese zwei
    # Beispiel-Definitionen deshalb aus dem belegten Zen-JSON, nicht erfinden.
    for modell in ("gpt-6-luna", "gpt-6.1-sol"):
        katalog["openai/" + modell] = katalog["opencode/" + modell]
    definitionen = [lm.preis_koerper(n, p, zeit) for n, p in katalog.items()]
    # Router-Entscheid 2026-12-11 (V7): Beispiel 3 ist ein Lauf mit vier
    # Basisstufen-Generationen, nicht eine einzelne Grosskontext-Generation.
    # Die Gegenprobe 1 Mio in EINER Generation behaelt E1s Kontextpreis.
    for modell, token, anzahl, erwartet in (
            ("openai/gpt-6-luna", 250_000, 4, 0.60),
            ("opencode/gpt-6-luna", 250_000, 4, 0.60),
            ("openai/gpt-6-luna", 1_000_000, 1, 0.95),
            ("openai/gpt-6.1-sol", 1_000_000, 1, 19.0),
            ("preislos/unbekannt", 1_000_000, 1, None)):
        generationen = [_pi_generation(monkeypatch, modell,
                                      {"input_tokens": token, "output_tokens": token})
                        for _ in range(anzahl)]
        generation = generationen[0]
        name = generation["metadata"]["ls_model_name"]
        definition = lm.passende_definition(name, definitionen, zeit)
        usage = generation["outputs"]["usage_metadata"]
        if definition is None:
            assert erwartet is None
            assert listenpreis_kosten({"input": usage["input_tokens"]}, None) is None
            fehlend = lm.preise_fuer_namen({name: {"huellen": 1}}, katalog)
            assert fehlend["preise"] == {}
            assert fehlend["preis_fehlt"][0]["modell"] == name
            assert "preis_fehlt " + name in capsys.readouterr().out
            continue
        # Sowohl E1s Preis je Token als auch der unabhaengige USD/Mio-Rechner.
        info = katalog[name]
        dollar = sum(listenpreis_kosten(
            {"input": g["outputs"]["usage_metadata"]["input_tokens"],
             "output": g["outputs"]["usage_metadata"]["output_tokens"]}, info)
                     for g in generationen)
        assert dollar == pytest.approx(erwartet)
        stufe = definition["pricingTiers"][0 if token <= 272_000 else -1]
        assert anzahl * (usage["input_tokens"] * stufe["prices"]["input"] + usage["output_tokens"] * stufe["prices"]["output"]) == pytest.approx(erwartet)
        assert all("cost_details" not in g["outputs"] for g in generationen)


def test_pi_cache_tokens_als_eigene_nutzungsarten_ohne_doppelzaehlung(monkeypatch):
    """Faengt: Text-only Cache / pi-Aufschlag. Nicht: Langfuse-Cachepreis."""
    import yaml
    generation = _pi_generation(monkeypatch, "openai/gpt-6-luna",
                               {"input_tokens": 100, "output_tokens": 10,
                                "cache_read": 30, "cache_creation": 20})
    usage = generation["outputs"]["usage_metadata"]
    assert usage["input_tokens"] == 100
    assert usage["total_tokens"] == 110
    # SDK exportiert freie Metadaten numerisch als langsmith.metadata.<name>.
    assert generation["metadata"]["ks_cache_read"] == 30
    assert generation["metadata"]["ks_cache_creation"] == 20
    doc = yaml.safe_load((Path(__file__).resolve().parents[1] / "config/otel_collector.yaml").read_text(encoding="utf-8"))
    block = doc["processors"]["transform/pi_cache"]
    for art in ("read", "creation"):
        assert any('gen_ai.usage.cache_%s_input_tokens' % art in s and
                   'langsmith.metadata.ks_cache_%s' % art in s and
                   'span.name == "cli_adapter.verbrauch"' in s and
                   'span.attributes["langsmith.metadata.ks_verbrauch_cli"] == "pi"' in s
                   for s in block["trace_statements"])
    aufschlag = doc["processors"]["transform/cache_input"]["trace_statements"][0]
    assert 'IsMatch(span.name, "^claude_code\\\\.")' in aufschlag
    # Langfuse normalisiert 100 gesamt zu input=50/read=30/write=20.
    assert usage["input_tokens"] - 30 - 20 == 50
    ohne_cache = _pi_generation(monkeypatch, "m", {"input_tokens": 1, "output_tokens": 2,
                                                   "cache_read": 3, "cache_fehlt": True})
    assert "ks_cache_read" not in ohne_cache["metadata"]
    assert "ks_cache_creation" not in ohne_cache["metadata"]


def _opencode_generation_lauf(monkeypatch, tmp_path, capsys, tokens, newline=True):
    """Echter cmd_run + JSONL-Leser + Export; nur Fremdprozess/SDK ersetzen."""
    import json
    generationen = []

    @contextlib.contextmanager
    def trace(**kw):
        yield types.SimpleNamespace(end=lambda outputs: kw.update(outputs=outputs))
        generationen.append(kw)

    zeilen = [json.dumps({"type": "text", "part": {"text": "OK"}})]
    zeilen += [json.dumps({"type": "step_finish", "part": {"reason": "stop", "tokens": t}})
               for t in tokens]
    roh = ("\n".join(zeilen) + ("\n" if newline else "")).encode()
    proc = types.SimpleNamespace(pid=123456, stdin=io.BytesIO(), stdout=io.BytesIO(roh),
                                 stderr=io.BytesIO(), returncode=0, poll=lambda: 0,
                                 wait=lambda **kw: 0)
    monkeypatch.setattr(cli_adapter.subprocess, "Popen", lambda *a, **k: proc)
    monkeypatch.setattr(cli_adapter, "_resolve_bin", lambda c: "fake-bin")
    monkeypatch.setenv("KS_FAKE_CLI", __file__)
    monkeypatch.setattr(cli_adapter, "_collector_sicherstellen", lambda: None)
    monkeypatch.setattr(cli_adapter, "_langfuse_pruefen", lambda: None)
    monkeypatch.setitem(sys.modules, "langsmith", types.SimpleNamespace(trace=trace))
    monkeypatch.setattr(cli_adapter, "_trace_an", lambda: True)
    monkeypatch.setattr(cli_adapter, "_LETZTER_LAUF", {})
    monkeypatch.setattr(cli_adapter, "_HUELLE_FADEN", {})
    rolle = tmp_path / ".opencode/agent/ks-maschine.md"
    rolle.parent.mkdir(parents=True)
    rolle.write_text("---\nmode: primary\n---\nTestrolle", encoding="utf-8")
    prompt = tmp_path / "prompt.txt"
    prompt.write_text("Antworte OK", encoding="utf-8")
    args = Namespace(cli="opencode", model="opencode/gpt-6-luna", prompt_file=str(prompt),
                     effort=None, timeout=0, rolle=None, workspace_root=str(tmp_path),
                     set_id="ticket-3583", welle_id="3583-d")
    assert cli_adapter.cmd_run(args) == 0
    ausgabe = capsys.readouterr()
    return generationen, ausgabe, dict(cli_adapter._LETZTER_LAUF)


@pytest.mark.parametrize("newline", [True, False])
def test_opencode_lauf_meldet_verbrauch_generation_aus_step_finish(monkeypatch, tmp_path, capsys, newline):
    # Naechster: test_pi_spur_traegt_erwartete_kosten; nur hier echter
    # opencode-JSONL-Leser inkl. Restzeile, mehrere Schritte und Modellname.
    generationen, _, slot = _opencode_generation_lauf(monkeypatch, tmp_path, capsys, [
        {"input": 20654, "output": 8, "reasoning": 0, "cache": {"read": 0, "write": 0}},
        {"input": 12, "output": 3, "reasoning": 4, "cache": {"read": 0, "write": 0}}], newline)
    # Router-Urteil: keine Summen-Generation; Kontextstufe gilt je Schritt.
    assert len(generationen) == 2
    for g, eingabe, ausgabe in zip(generationen, (20654, 12), (8, 7)):
        assert g["name"] == "cli_adapter.verbrauch"
        assert g["metadata"]["ls_model_name"] == "opencode/gpt-6-luna"
        assert g["metadata"]["ks_verbrauch_cli"] == "opencode"
        assert g["outputs"]["usage_metadata"]["input_tokens"] == eingabe
        assert g["outputs"]["usage_metadata"]["output_tokens"] == ausgabe
        assert g["outputs"]["usage_metadata"]["total_tokens"] == eingabe + ausgabe
        assert "cost_details" not in g["outputs"]
    assert slot["verbrauch_quelle"] == "opencode"


def test_opencode_vier_schritte_bleiben_einzelne_preisstufen(monkeypatch, tmp_path, capsys):
    # Naechster: test_opencode_lauf_meldet_verbrauch_generation_aus_step_finish.
    # Nur hier: vier einzeln kleine Kontexte duerfen nicht als ein Grosskontext
    # abgerechnet werden (Router-Urteil Runde 1: je step_finish eine Generation).
    generationen, _, _ = _opencode_generation_lauf(monkeypatch, tmp_path, capsys, [
        {"input": 250_000, "output": 250_000, "reasoning": 0,
         "cache": {"read": 0, "write": 0}} for _ in range(4)])
    assert len(generationen) == 4
    for generation in generationen:
        usage = generation["outputs"]["usage_metadata"]
        assert usage["input_tokens"] == 250_000
        assert usage["output_tokens"] == 250_000
        assert usage["input_tokens"] < 272_000
        assert generation["metadata"]["ls_model_name"] == "opencode/gpt-6-luna"
        assert "cost_details" not in generation["outputs"]


def test_opencode_cache_tokens_ohne_doppelzaehlung(monkeypatch, tmp_path, capsys):
    # Naechster: test_pi_cache_tokens_als_eigene_nutzungsarten_ohne_doppelzaehlung;
    # nur hier opencode.input OHNE Cache, reasoning separat im Quellobjekt.
    generationen, _, _ = _opencode_generation_lauf(monkeypatch, tmp_path, capsys, [
        {"input": 50, "output": 10, "reasoning": 7, "cache": {"read": 30, "write": 20}},
        {"input": 5, "output": 2, "reasoning": 3, "cache": {"read": 4, "write": 1}}])
    assert len(generationen) == 2
    for g, eingabe, ausgabe, lesen, schreiben, frisch in zip(
            generationen, (100, 10), (17, 5), (30, 4), (20, 1), (50, 5)):
        u = g["outputs"]["usage_metadata"]
        assert u["input_tokens"] == eingabe
        assert u["output_tokens"] == ausgabe
        assert u["total_tokens"] == eingabe + ausgabe
        assert g["metadata"]["ks_cache_read"] == lesen
        assert g["metadata"]["ks_cache_creation"] == schreiben
        assert u["input_tokens"] - lesen - schreiben == frisch


@pytest.mark.parametrize("fehlend", ["tokens", "input", "output", "reasoning", "cache", "read", "write"])
def test_opencode_fehlende_tokens_sind_laut_unvollstaendig(monkeypatch, tmp_path, capsys, fehlend):
    # Naechster: test_opencode_cache_tokens_ohne_doppelzaehlung; nur hier
    # ein einzelner lueckenhafter Schritt nach einem vollstaendigen.
    import copy
    token = {"input": 50, "output": 10, "reasoning": 7, "cache": {"read": 30, "write": 20}}
    luecke = copy.deepcopy(token)
    if fehlend == "tokens":
        luecke = None
    elif fehlend in ("read", "write"):
        del luecke["cache"][fehlend]
    else:
        del luecke[fehlend]
    gs, ausgabe, slot = _opencode_generation_lauf(monkeypatch, tmp_path, capsys, [token, luecke])
    assert gs == []
    assert slot["verbrauch_quelle"] == "unvollstaendig"
    assert "unvollstaendig" in ausgabe.err


if __name__ == "__main__":
    unittest.main()

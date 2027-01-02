"""Der Trace-Riegel der Testsuite (SYS-SICHTBARKEIT-01, Folgepunkt aus W-S1A-1-TRACE).

Nagelt fest, dass eine Testsitzung NICHT in das echte LangSmith-Konto schreibt.
Anlass war belegt, nicht befuerchtet: nach dem Bau der Trace-Huelle standen
`fake/x` und `dummy/modell` als echte Eintraege im Projekt `ks-bau`.

Der Riegel selbst sitzt in `tests/conftest.py` als session-weite autouse-Fixture.
"""
import os
import re
import sys
import unittest
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import conftest as ks_conftest  # noqa: E402  (liegt im selben Verzeichnis)
import cli_adapter  # noqa: E402

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="Der Test muss die echte Fixture aus tests/conftest.py pruefen; nur ueber deren Import-Kette ist tests/test_schlank_w2_landung.py mit Kindprozessen erreichbar. Diese Datei selbst startet keine Kindprozesse.",
    zustaendig="ticket-3639",
)


class TestTraceRiegel(unittest.TestCase):

    def test_kein_trace_schalter_aktiv(self):
        """Die Kern-Zusicherung: waehrend der Suite ist kein Schalter gesetzt."""
        gesetzt = {n: os.environ[n] for n in ks_conftest.TRACE_SCHALTER
                   if n in os.environ}
        self.assertEqual(gesetzt, {},
                         "Trace-Schalter aktiv — die Suite schreibt ins echte Konto")

    def test_adapter_traceht_nicht(self):
        """Gegenprobe an der echten Abfrage: die Huelle bleibt aus."""
        self.assertFalse(cli_adapter._trace_an())

    def test_neutraler_schalter_ist_geriegelt(self):
        """E6a: `KS_SPUREN_AN` ist waehrend der Suite nicht gesetzt — sonst
        schriebe die Sitzung mit, sobald Hans ihn in seiner Umgebung setzt."""
        self.assertNotIn(ks_conftest.KS_SPUREN_SCHALTER, os.environ)
        self.assertFalse(cli_adapter._trace_an())

    def test_schalterliste_deckt_beide_namensraeume_und_beide_kurznamen(self):
        """Grundform ohne SDK: das Kreuzprodukt muss vollstaendig sein.

        *(Bewusst tautolog gegenueber der hartcodierten Liste — Audit-Beobachtung
        C1. Der Wert liegt darin, dass dieser Test auch OHNE installiertes
        LangSmith laeuft und ein versehentliches Streichen eines Namens faengt.
        Den echten SDK-Abgleich leistet der Test darunter.)*
        """
        for namensraum in ("LANGSMITH", "LANGCHAIN"):
            for kurz in ("TRACING", "TRACING_V2"):
                self.assertIn("%s_%s" % (namensraum, kurz),
                              ks_conftest.TRACE_SCHALTER)

    def test_schalterliste_stimmt_mit_dem_sdk_ueberein(self):
        """Kein geratener Name: die Liste wird AUS DEM SDK abgeleitet.

        *(Audit-Befund B1, 2026-08-06: die erste Fassung dieses Tests las
        `__defaults__` — das ist `(None,)`, der Default des Positions-Arguments
        `default`. Die Namensraeume stehen in `__kwdefaults__`, weil sie
        keyword-only sind. Der Test verglich also gegen eine hartcodierte Menge
        und belegte nichts. Jetzt kommen BEIDE Achsen aus dem SDK.)*

        Faellt aus, wenn LangSmith nicht installiert ist — der Riegel selbst
        haengt nicht daran (die Suite muss auch ohne SDK laufen).
        """
        try:
            import inspect
            from langsmith import utils as ls_utils
        except Exception:
            self.skipTest("langsmith nicht installiert")

        # Achse 1 — die Namensraeume: keyword-only, also __kwdefaults__.
        namensraeume = ls_utils.get_env_var.__wrapped__.__kwdefaults__["namespaces"]
        self.assertIn("LANGSMITH", namensraeume)

        # Achse 2 — die Kurznamen: aus dem Quelltext der Freigabe-Abfrage.
        # Dass DIESE Funktion die richtige Quelle ist, ist gemessen (2026-08-06,
        # Audit-Runde 2 fragte danach): ein Grep ueber das ganze SDK findet als
        # `get_env_var`-Trace-Kurznamen nur `TRACING` und `TRACING_V2`, beide in
        # `utils.py`. `TRACING_QUEUE_MAX_SIZE`/`TRACING_SAMPLING_RATE` sind
        # Parameter, keine An/Aus-Schalter; direkte `os.environ`-Zugriffe auf
        # einen Trace-Schalter gibt es im SDK nicht.
        quelle = inspect.getsource(ls_utils.tracing_is_enabled)
        kurznamen = set(re.findall(r'get_env_var\(\s*"(TRACING[A-Z0-9_]*)"', quelle))
        self.assertTrue(kurznamen, "keine Trace-Kurznamen im SDK gefunden")

        erwartet = {"%s_%s" % (ns, kurz)
                    for ns in namensraeume for kurz in kurznamen}
        self.assertEqual(set(ks_conftest.TRACE_SCHALTER), erwartet,
                         "Schalter-Liste deckt sich nicht mit dem SDK")

    def test_riegel_greift_an_der_echten_sdk_abfrage(self):
        """Verhaltens-Beleg statt Namensvergleich: das SDK sagt selbst NEIN."""
        try:
            from langsmith import utils as ls_utils
        except Exception:
            self.skipTest("langsmith nicht installiert")
        self.assertFalse(ls_utils.tracing_is_enabled(),
                         "das SDK haelt Tracing waehrend der Suite fuer aktiv")

    def test_api_key_wird_nicht_entfernt(self):
        """Bewusste Grenze: nur die Schalter fallen, nicht der Schluessel."""
        self.assertNotIn("LANGSMITH_API_KEY", ks_conftest.TRACE_SCHALTER)


def test_spuren_umgebung_wird_nach_jedem_test_zurueckgesetzt(monkeypatch):
    """Auch direkte Umgebungs-Aenderungen duerfen keinen Folgetest anstecken."""
    namen = ks_conftest.TRACE_SCHALTER + (
        "LANGSMITH_TRACING_MODE",
        "OTEL_EXPORTER_OTLP_ENDPOINT",
        "OTEL_EXPORTER_OTLP_TRACES_ENDPOINT",
    )
    # Jede Variable durchlaeuft gesetzt, geloescht und zuvor fehlend.
    # Ziele sind absichtlich unbrauchbar; es wird nichts versandt.
    for vorher in ("", "vorher.invalid", None):
        for name in namen:
            if vorher is None:
                monkeypatch.delenv(name, raising=False)
            else:
                monkeypatch.setenv(name, vorher)
        erwartet = {name: os.environ.get(name) for name in namen}
        fixture = ks_conftest._spuren_umgebung_je_test.__wrapped__()
        next(fixture)
        try:
            for index, name in enumerate(namen):
                if index % 2:
                    os.environ.pop(name, None)
                else:
                    os.environ[name] = "geaendert.invalid"
        finally:
            fixture.close()
        assert {name: os.environ.get(name) for name in namen} == erwartet
        assert all((name in os.environ) == (vorher is not None) for name in namen)

    from langsmith import utils as ls_utils

    for name in ks_conftest.TRACE_SCHALTER:
        monkeypatch.delenv(name, raising=False)
    ls_utils.get_env_var.cache_clear()
    fixture = ks_conftest._spuren_umgebung_je_test.__wrapped__()
    next(fixture)
    try:
        os.environ["LANGSMITH_TRACING"] = "true"
        assert ls_utils.tracing_is_enabled() is True
    finally:
        fixture.close()
    try:
        assert ls_utils.tracing_is_enabled() is False
    finally:
        # Auch beim roten Nachweis darf kein SDK-Zwischenspeicher uebrig bleiben.
        ls_utils.get_env_var.cache_clear()


if __name__ == "__main__":
    unittest.main()

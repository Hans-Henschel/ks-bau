"""Beispiel-Tests zu BAUPLAN_SYS-PCLAST-01_GL-21, Welle 2 (Abschnitt "Beispiele zur Abnahme").

Nur das ausfuehrbare Beispiel 9 hat hier einen Test; Beispiel 8 (zwei echte
Rechner, Darstellung in Langfuse) ist Handpruefung und nicht in tests/ abbildbar.
"""
import os
import socket
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest
import yaml

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="startet den echten Sammler otelcol-contrib als Kindprozess und oeffnet lokale Ports; ob host.name durch die echte Prozessor-Strecke kommt, belegt keine Attrappe",
    zustaendig="ticket-3586",
)

_REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(_REPO))
sys.path.insert(0, str(_REPO / "scripts"))

import otel_collector as oc  # noqa: E402
from scripts.start_hilfe import verborgen_kwargs  # noqa: E402

CONFIG = _REPO / "config" / "otel_collector.yaml"


@pytest.fixture
def collector_exe():
    from _werkzeug_probe import skip_ohne_werkzeug
    if os.name == "nt":
        pfad = Path(os.environ.get("KS_OTELCOL_EXE", "").strip()
                    or Path.home() / "tools/otelcol/otelcol-contrib.exe")  # benutzerpfad-ok: lazy Helfer nur fuer nur_lokal-Test
    else:
        pfad = Path(oc._exe())
    skip_ohne_werkzeug(pfad)
    return pfad


def test_gl21_beispiel9_rechner_kennung_kommt_an(collector_exe, tmp_path):
    """Beispiel 9: Gegeben E1b gelandet und das Programm vorhanden, wenn der
    Test-Sammler mit der Konfigurations-Kopie eine Probe-Spur an den
    Attrappen-Empfaenger sendet, dann steht `host.name` mit dem Namen des
    Rechners in der empfangenen Nutzlast der ueber den Sammler laufenden Spur."""
    import json
    import gzip
    import urllib.request
    from opentelemetry.proto.collector.trace.v1.trace_service_pb2 import (
        ExportTraceServiceRequest,
    )

    reserviert = [socket.socket() for _ in range(3)]
    try:
        for sock in reserviert:
            sock.bind(("127.0.0.1", 0))
        grpc, http, ziel = [s.getsockname()[1] for s in reserviert]
    finally:
        for sock in reserviert:
            sock.close()

    # Kopie der echten Konfiguration; nur Ports, Puffer-Ordner und Ziel umgebogen,
    # die Prozessor-Strecke bleibt unveraendert.
    doc = yaml.safe_load(CONFIG.read_text(encoding="utf-8"))
    doc["extensions"]["file_storage/spur_puffer"]["directory"] = str(tmp_path / "puffer")
    proto = doc["receivers"]["otlp"]["protocols"]
    proto["grpc"]["endpoint"] = "127.0.0.1:%d" % grpc
    proto["http"]["endpoint"] = "127.0.0.1:%d" % http
    doc["service"]["telemetry"]["metrics"] = {"level": "none"}
    doc["exporters"]["otlphttp/langfuse"]["endpoint"] = "http://127.0.0.1:%d/api/public/otel" % ziel
    config = tmp_path / "collector.yaml"
    config.write_text(yaml.safe_dump(doc), encoding="utf-8")
    env = os.environ.copy()
    env["LF_BASIC"] = "ATTRAPPE"
    log = tmp_path / "collector.log"
    ressourcen = []

    class Empfaenger(BaseHTTPRequestHandler):
        def do_POST(self):
            data = self.rfile.read(int(self.headers["Content-Length"]))
            if self.headers.get("Content-Encoding") == "gzip":
                data = gzip.decompress(data)
            request = ExportTraceServiceRequest.FromString(data)
            for resource in request.resource_spans:
                ressourcen.append({a.key: a.value.string_value
                                   for a in resource.resource.attributes})
            self.send_response(200)
            self.end_headers()

        def log_message(self, *_args):
            pass

    def warte(predicate, meldung, prozess):
        ende = time.monotonic() + 60
        while time.monotonic() < ende:
            if predicate():
                return
            if prozess.poll() is not None:
                break
            time.sleep(0.1)
        pytest.fail(meldung + "\n" + log.read_text(encoding="utf-8", errors="replace"))

    server = ThreadingHTTPServer(("127.0.0.1", ziel), Empfaenger)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    prozess = None
    with log.open("w", encoding="utf-8") as ausgabe:
        try:
            prozess = subprocess.Popen([str(collector_exe), "--config", str(config)],
                                       stdin=subprocess.DEVNULL, stdout=ausgabe,
                                       stderr=subprocess.STDOUT, env=env,
                                       **verborgen_kwargs())
            warte(lambda: oc.erreichbar("127.0.0.1", http, timeout=0.1),
                  "Sammler startete nicht", prozess)
            body = {"resourceSpans": [{"scopeSpans": [{"spans": [{
                "traceId": "%032x" % 1, "spanId": "%016x" % 1,
                "name": "probe-host", "startTimeUnixNano": "1700000000000000000",
                "endTimeUnixNano": "1700000000000000001"}]}]}]}
            req = urllib.request.Request("http://127.0.0.1:%d/v1/traces" % http,
                json.dumps(body).encode(), {"Content-Type": "application/json"})
            with urllib.request.urlopen(req, timeout=5) as response:
                assert response.status == 200
            warte(lambda: bool(ressourcen),
                  "Keine Nutzlast am Attrappen-Empfaenger angekommen", prozess)
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=10)
            if prozess is not None and prozess.poll() is None:
                prozess.kill()
                prozess.wait(timeout=10)

    namen = {r.get("host.name", "").lower() for r in ressourcen}
    erwartet = socket.gethostname().lower()
    assert erwartet in namen, (
        "host.name fehlt oder weicht ab: erwartet %r, empfangene Ressourcen %r"
        % (erwartet, ressourcen))

# -*- coding: utf-8 -*-
"""SYS-WORKER-01 W5-E1 (#1900): Tests fuer scripts/worker_pakete.py - ohne Netz, ohne Modell, ohne Kindprozess.

Alle Aussen-Aufrufe (git show, pip-audit, npm, PyPI) sind durch Funktionen ersetzt, die aufgezeichnete Antworten
aus tests/fixtures/worker_pakete/ liefern. Beispiele 1 bis 17 des Plans; Beispiel 18 ist ein Probelauf von Hand.
"""
import copy
import datetime
import importlib.util
import io
import json
import subprocess
import sys
import urllib.error
from pathlib import Path

import pytest

_REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(_REPO))
sys.path.insert(0, str(_REPO / "scripts"))

import worker_pakete as wp  # noqa: E402
import worker_start as ws  # noqa: E402


# Naechster: test_auftrag_bekommt_werte_oder_bricht_ab prueft Ersetzung, nicht Ortswahl.
# Plan U6, Testliste | „je übriger Leser ein Fall in seiner vorhandenen Testdatei“.
def test_text_ort_auftrag_aus_werkzeug(tmp_path, monkeypatch):
    from test_worker_werte import text_orte
    w = text_orte(tmp_path, monkeypatch)
    monkeypatch.setattr(wp, '_REPO', w.werkstatt)
    for root, text in ((w.werkstatt, 'alt'), (w.werkzeug, 'neu')):
        (root / wp.AUFTRAG_REL).write_text(text, encoding='utf-8')
    aussen = wp.Aussen(root=w.werkzeug)
    assert aussen.lesen(wp.AUFTRAG_REL, True) == 'neu'
    assert aussen.auftrag_root == w.werkzeug

from _ort_hilfe import wurzeln as _ort_wurzeln  # noqa: E402

_ARCHIV = _ort_wurzeln.ARCHIV_ORDNER

FIX = Path(__file__).resolve().parent / "fixtures" / "worker_pakete"
HEUTE = datetime.date(2026, 11, 14)
CI, STACK, LOCK, ADAPTER, WORKER, EINGABE = wp.LISTEN
AUFTRAG = "---\nroutine: pakete\nskript: scripts/worker_pakete.py\nmodell: ja\nworker_ticket: 1963\n{npm}---\nProsa.\n"


def fix(name):
    return json.loads((FIX / name).read_text(encoding="utf-8"))


def auftrag(npm="ja"):
    return AUFTRAG.format(npm="" if npm is None else "npm: %s\n" % npm)


def text_aus_audit(daten):
    return "# aufgezeichnet\n" + "\n".join("%s==%s" % (d["name"], d["version"]) for d in daten["dependencies"]) + "\n"


def audit(*deps):
    return {"dependencies": [dict(d) for d in deps], "fixes": []}


def dep(name, version, *ids, fix_ab=("1.0",)):
    return {"name": name, "version": version,
            "vulns": [{"id": i, "fix_versions": list(fix_ab), "aliases": [], "description": "x"} for i in ids]}


def pypi_antwort(version, links=None):
    return {"info": {"version": version, "project_urls": links}}


def info(version, links=None):
    """Der `info`-Teil einer PyPI-Antwort, so wie `auswerten(...)` ihn bekommt."""
    return pypi_antwort(version, links)["info"]


def inv(direkt=None, npm_direkt=None, module=None, importe=None):
    """Inventar der Stufen-Sortierung; `importe` als Treffer (datei, zeile, text) wie `git grep` sie liefert."""
    return {"direkt": direkt or {}, "npm_direkt": npm_direkt or {}, "module": module or {},
            "importe": wp.import_inventar(importe or [])}


def alles_direkt(audits, npm):
    """Inventar, in dem jedes Fund-Paket direkt gepinnt ist (Stufe 1): Tests vor #2590 bleiben im Ausschnitt melden."""
    py = {wp.norm(d["name"]): ["test"] for a in audits.values() for d in (a.get("dependencies") or [])
          if isinstance(d, dict) and isinstance(d.get("name"), str)}
    js = {n: [wp.NPM_PAKET] for n in (npm or {}).get("audit", {}).get("vulnerabilities", {})}
    return inv(direkt=py, npm_direkt=js, module={p: [p] for p in py})


def auswerten(pins, audits, pypi, npm=None, **kw):
    kw.setdefault("inventar", alles_direkt(audits, npm))
    return wp.auswerten(pins, audits, pypi, npm, **kw)


class Fake(wp.Aussen):
    """Aussen-Huelle ohne Netz und Prozess; schreibt mit, was gerufen wurde."""

    def __init__(self, *, audits=None, texte=None, baum=None, pypi=None, npm=True, npm_audit=None,
                 npm_out=None, sperre=None, auftrag_text=None, extra=None, paket_json=None, karte=None,
                 importe=None):
        super().__init__(_REPO)
        self.extra = extra if extra is not None else {WORKER: "", EINGABE: ""}
        self.paket_json = paket_json if paket_json is not None else {"dependencies": {}}
        self.karte = karte if karte is not None else {}
        self.importe = importe if importe is not None else []
        self.grep_aufrufe = []
        self.audits = audits if audits is not None else {n: audit() for n in wp.LISTEN}
        self.texte = texte if texte is not None else {n: text_aus_audit(a) for n, a in self.audits.items()}
        self.baum = baum if baum is not None else self.texte
        self.pypi = pypi or {}
        self.npm = npm
        self.npm_audit = npm_audit if npm_audit is not None else {"vulnerabilities": {}}
        self.npm_out = npm_out if npm_out is not None else {}
        self.sperre = sperre if sperre is not None else json.dumps({"packages": {}})
        self.auftrag_text = auftrag_text if auftrag_text is not None else auftrag("ja" if npm else "nein")
        self.gelesen, self.audit_aufrufe, self.npm_aufrufe, self.pypi_aufrufe, self.temp_pfade = [], [], [], [], []
        self.version = wp.PIP_AUDIT_VERSION

    def lesen(self, rel, aus_arbeitsbaum):
        self.gelesen.append((rel, aus_arbeitsbaum))
        if rel == wp.AUFTRAG_REL:
            return self.auftrag_text
        if rel == wp.NPM_SPERRE:
            return self.sperre
        if rel == wp.NPM_PAKET:
            return json.dumps(self.paket_json)
        if rel in self.extra:
            return self.extra[rel]
        quelle = self.baum if aus_arbeitsbaum else self.texte
        if rel not in quelle:
            raise wp.Abbruch("Datei %s fehlt in origin/main (git show Exit 128)" % rel)
        return quelle[rel]

    def pip_audit_version(self):
        return self.version

    def audit_python(self, liste):
        pfad = Path(liste)
        assert pfad.is_file(), "die Kopie muss beim Aufruf existieren"
        self.temp_pfade.append(pfad)
        self.audit_aufrufe.append((pfad.name[3:], pfad.read_text(encoding="utf-8")))
        return self.audits[pfad.name[3:]]

    def npm_pfad(self):
        return "npm" if self.npm else None

    def audit_npm(self, ordner):
        assert (Path(ordner) / wp.NPM_SPERRE).is_file() and (Path(ordner) / wp.NPM_PAKET).is_file()
        self.temp_pfade.append(Path(ordner))
        self.npm_aufrufe.append("audit")
        return self.npm_audit

    def npm_outdated(self, ordner):
        self.npm_aufrufe.append("outdated")
        return self.npm_out

    def import_fundstellen(self, aus_arbeitsbaum):
        self.grep_aufrufe.append(aus_arbeitsbaum)
        return list(self.importe)

    def paket_module(self):
        return self.karte

    def pypi_json(self, name):
        self.pypi_aufrufe.append(name)
        antwort = self.pypi.get(wp.norm(name))
        if isinstance(antwort, Exception):
            raise antwort
        if antwort is None:        # unbekannt = gleiche Version wie der Pin (kein Update)
            for text in self.texte.values():
                for n, v in wp.pins_lesen("x", text):
                    if wp.norm(n) == wp.norm(name):
                        return pypi_antwort(v)
        return antwort


def starten(fake, *argv, heute=HEUTE):
    out, err = io.StringIO(), io.StringIO()
    rc = wp.main(list(argv), aussen=fake, heute=heute, out=out, err=err)
    return rc, out.getvalue(), err.getvalue()


def daten_von(fake, *argv):
    rc, out, err = starten(fake, "--json", *argv)
    assert rc == 0, err
    return json.loads(out)


def pillow_audit(*ids):
    return audit(dep("pillow", "12.2.0", *ids, fix_ab=("13.0.0",)))


def letzter_bericht_stub(faelle):
    """Echte Wegwerf-Ablage mit einem Bericht samt unverändertem Merkmal."""
    body = ("pakete · Lauf 2026-11-07 · vorheriger Lauf keiner · Modell x/m1 · geräumt 0 · übersprungen 0 · "
            "melden %d · Warnungen 0 · Skriptstand a (origin/main a)\n\nText\n\n"
            "<!-- worker-faelle: pakete %s -->" % (len(faelle), json.dumps(faelle)))

    aussen = ws.Aussen(_REPO)
    aussen.bericht_ablegen("pakete", "bericht", body, [], False)
    return aussen


# --------------------------------------------------------------------------- #
# Beispiele 1 bis 4: Funde und Schluessel
# --------------------------------------------------------------------------- #
def test_b1_neue_luecke_wird_gemeldet():
    audits = {CI: pillow_audit("PYSEC-2026-2253", "PYSEC-2026-2254"), STACK: audit(), LOCK: audit(), ADAPTER: audit()}
    daten = auswerten({CI: [("pillow", "12.2.0")]}, {CI: audits[CI]}, {"pillow": info("12.2.0")}, heute=HEUTE)
    erwartet = [{"nr": 0, "grund": "sicherheit", "detail": "pillow==12.2.0:%s" % i, "paket": "pillow",
                 "version": "12.2.0", "id": i, "behoben_ab": ["13.0.0"], "listen": [CI], "quelle": "pip-audit"}
                for i in ("PYSEC-2026-2253", "PYSEC-2026-2254")]
    neu_felder = ("stufe", "belege", "zuordnung", "fix_hauptsprung")               # #2590: Stufen-Sortierung, eigene Tests unten
    assert [{k: v for k, v in m.items() if k not in neu_felder} for m in daten["melden"]] == erwartet
    assert all(m["stufe"] == "1" for m in daten["melden"]) and daten["mit_abhaengigkeit"] == []
    ws.pruefe_ergebnis(daten)                                   # Starter-Vertrag erfuellt
    neue = ws.neue_faelle(daten["melden"], set())
    assert len(neue) == 2 and bool(neue)                        # Marke WUERDE gesetzt (marke = bool(neue))
    assert daten["geraeumt"] == [] and daten["uebersprungen"] == []


def test_b2_doppelte_zeilen_zaehlen_einmal():
    anyio = dep("anyio", "4.14.1", "PYSEC-2026-4025", "PYSEC-2026-4025", "PYSEC-2026-4023")
    daten = auswerten({CI: [("anyio", "4.14.1")]}, {CI: audit(anyio)}, {"anyio": info("4.14.1")}, heute=HEUTE)
    ids = [m["id"] for m in daten["melden"] if m["paket"] == "anyio"]
    assert sorted(ids) == ["PYSEC-2026-4023", "PYSEC-2026-4025"]
    assert daten["zaehlung"]["sicherheit_funde"] == 2 and daten["zaehlung"]["sicherheit_pakete"] == 1
    # aufgezeichneter Fall: certifi traegt PYSEC-2026-4320 in der Rohausgabe zweimal
    ci = fix("pip_audit_ci_ausschnitt.json")
    roh = sum(len(d["vulns"]) for d in ci["dependencies"])
    eindeutig = {(d["name"], d["version"], v["id"]) for d in ci["dependencies"] for v in d["vulns"]}
    pins = {CI: [(d["name"], d["version"]) for d in ci["dependencies"]]}
    echt = auswerten(pins, {CI: ci}, {wp.norm(n): info(v) for n, v in pins[CI]}, heute=HEUTE)
    assert roh > len(eindeutig) and echt["zaehlung"]["sicherheit_funde"] == len(eindeutig)


def test_b3_bekannte_luecke_wird_nicht_erneut_gemeldet():
    merkmal = ('<!-- worker-faelle: pakete [[0,"sicherheit","pillow==12.2.0:PYSEC-2026-2253"],'
               '[0,"sicherheit","pillow==12.2.0:PYSEC-2026-2254"]] -->')
    treffer = ws.FAELLE_MERKMAL.findall(merkmal)
    assert treffer and treffer[0][0] == "pakete"
    faelle = [list(e) for e in json.loads(treffer[0][1])]
    vorher, bekannte = ws.letzter_bericht(letzter_bericht_stub(faelle), "pakete")
    daten = auswerten({CI: [("pillow", "12.2.0")]}, {CI: pillow_audit("PYSEC-2026-2253", "PYSEC-2026-2254")},
                         {"pillow": info("12.2.0")}, heute=HEUTE)
    neue = ws.neue_faelle(daten["melden"], bekannte)
    assert neue == []
    kopf = ws.kopfzeile("pakete", HEUTE, vorher, "x/m1", daten, neue, "a (origin/main a)", False)
    assert "melden 0" in kopf and not bool(neue)               # keine Marke


def test_b4_gleiches_paket_in_zwei_versionen_sind_zwei_faelle():
    audits = {CI: audit(dep("certifi", "2026.6.17", "PYSEC-2026-4320")),
              LOCK: audit(dep("certifi", "2026.7.22", "PYSEC-2026-4320"))}
    pins = {CI: [("certifi", "2026.6.17")], LOCK: [("certifi", "2026.7.22")]}
    daten = auswerten(pins, audits, {"certifi": info("2026.10.23")}, heute=HEUTE)
    zeilen = [(m["version"], m["listen"]) for m in daten["melden"]]
    assert zeilen == [("2026.6.17", [CI]), ("2026.7.22", [LOCK])]
    assert len({ws._fall_schluessel(m) for m in daten["melden"]}) == 2


def test_dieselbe_kennung_in_zwei_listen_wird_zusammengefuehrt():
    audits = {CI: audit(dep("certifi", "2026.7.22", "PYSEC-2026-4320")),
              LOCK: audit(dep("certifi", "2026.7.22", "PYSEC-2026-4320"))}
    pins = {CI: [("certifi", "2026.7.22")], LOCK: [("certifi", "2026.7.22")]}
    daten = auswerten(pins, audits, {"certifi": info("2026.7.22")}, heute=HEUTE)
    assert len(daten["melden"]) == 1 and daten["melden"][0]["listen"] == [CI, LOCK]


# --------------------------------------------------------------------------- #
# Beispiele 5 bis 7: Updates
# --------------------------------------------------------------------------- #
def test_b5_reine_updates_loesen_nie_eine_marke_aus():
    namen = ["p%d" % i for i in range(10)]
    texte = {CI: "".join("%s==1.0.0\n" % n for n in namen), STACK: "", LOCK: "", ADAPTER: ""}
    pypi = {n: pypi_antwort("2.0.0" if i < 2 else "1.1.0") for i, n in enumerate(namen)}
    fake = Fake(texte=texte, audits={n: audit() for n in wp.LISTEN}, pypi=pypi, npm=False)
    daten = daten_von(fake)
    assert daten["melden"] == [] and len(daten["updates"]) == 10
    assert [u["hauptversion_hoeher"] for u in daten["updates"]].count(True) == 2
    assert ws.neue_faelle(daten["melden"], set()) == []
    ws.pruefe_ergebnis(daten)


def test_b6_pin_neuer_als_pypi_oder_unlesbar_ist_warnung():
    pins = {CI: [("alt", "5.0"), ("kaputt", "1.x.y"), ("gut", "1.0")]}
    pypi = {"alt": info("4.9"), "kaputt": info("2.0"), "gut": info("1.1")}
    daten = auswerten(pins, {CI: audit()}, pypi, heute=HEUTE)
    assert [u["name"] for u in daten["updates"]] == ["gut"]
    warn = {w["paket"]: w for w in daten["warnungen"] if "paket" in w}
    assert set(warn) == {"alt", "kaputt"}
    assert (warn["alt"]["pin"], warn["alt"]["pypi"]) == ("5.0", "4.9")
    assert (warn["kaputt"]["pin"], warn["kaputt"]["pypi"]) == ("1.x.y", "2.0")


def test_b7_paket_nicht_bei_pypi_ist_der_einzige_gefangene_fall():
    st = fix("pypi_404.json")
    fehler = urllib.error.HTTPError("https://pypi.org/pypi/privat/json", st["status"], st["reason"], {}, None)
    texte = {CI: "privat==1.0\nanyio==4.14.1\n", STACK: "", LOCK: "", ADAPTER: ""}
    fake = Fake(texte=texte, audits={n: audit() for n in wp.LISTEN}, pypi={"privat": fehler}, npm=False)
    daten = daten_von(fake)
    assert any("nicht bei PyPI gefunden" in w["text"] and w["paket"] == "privat" for w in daten["warnungen"])
    assert daten["updates"] == []


def test_aenderungs_link_nur_aus_passendem_schluessel():
    mit, ohne = fix("pypi_mit_link.json"), fix("pypi_ohne_link.json")
    assert wp.aenderungs_link(mit["info"]) == mit["info"]["project_urls"]["Changelog"]
    assert wp.aenderungs_link(ohne["info"]) is None
    assert wp.aenderungs_link({"project_urls": None}) is None


# --------------------------------------------------------------------------- #
# Beispiel 8: npm
# --------------------------------------------------------------------------- #
def npm_ergebnis(npm_out=None):
    npm = {"audit": fix("npm_audit_voll.json"), "sperre": json.dumps(fix("npm_lock_ausschnitt.json")),
           "outdated": npm_out if npm_out is not None else fix("npm_outdated.json")}
    return auswerten({CI: []}, {CI: audit()}, {}, npm, heute=HEUTE)


def test_b8_npm_funde_werden_wie_python_funde_gemeldet():
    daten = npm_ergebnis()
    z = daten["zaehlung"]
    assert (z["npm_betroffen"], z["npm_eigen"], z["npm_folge"], z["npm_funde"]) == (21, 5, 16, 9)
    pakete = {m["paket"] for m in daten["melden"]}
    assert pakete == {"@grpc/grpc-js", "@opentelemetry/core", "effect", "toml", "zod"}
    grpc = [m for m in daten["melden"] if m["paket"] == "@grpc/grpc-js"]
    assert {m["detail"] for m in grpc} == {"npm:@grpc/grpc-js@1.14.4:GHSA-m9gg-hp2v-232j",
                                           "npm:@grpc/grpc-js@1.14.4:GHSA-f596-whhp-79r4"}
    hoch = next(m for m in grpc if m["id"] == "GHSA-m9gg-hp2v-232j")
    assert (hoch["nr"], hoch["grund"], hoch["schwere"], hoch["quelle"]) == (0, "sicherheit", "high", "npm audit")
    assert all(m["listen"] == [wp.NPM_SPERRE] for m in daten["melden"])
    ws.pruefe_ergebnis(daten)


def test_npm_outdated_nur_wurzelpaket_mit_hauptsprung():
    daten = npm_ergebnis()
    assert daten["updates"] == [{"name": "@devtheops/opencode-plugin-otel", "pin": "1.5.1", "neu": "2.1.0",
                                 "liste": wp.NPM_SPERRE, "hauptversion_hoeher": True, "aenderungs_link": None}]
    assert daten["zaehlung"]["npm_veraltet"] == 1


# --------------------------------------------------------------------------- #
# Beispiele 9 bis 12: laute Fehlschlaege
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize("fehler", [
    urllib.error.HTTPError("https://pypi.org/pypi/anyio/json", 503, "Service Unavailable", {}, None),
    TimeoutError("timed out"),
    urllib.error.URLError("Verbindung abgelehnt"),
])
def test_b9_netzfehler_ist_ein_lauter_fehlschlag(fehler):
    texte = {CI: "anyio==4.14.1\n", STACK: "", LOCK: "", ADAPTER: ""}
    fake = Fake(texte=texte, audits={n: audit() for n in wp.LISTEN}, pypi={"anyio": fehler}, npm=False)
    rc, out, err = starten(fake, "--json")
    assert rc == 1 and out == "" and err.startswith("ABBRUCH: ") and "anyio" in err
    assert fake.pypi_aufrufe == ["anyio"]                       # kein zweiter Versuch
    kommentar = ws.fehler_kommentar("pakete", HEUTE, err.strip())
    assert kommentar.startswith("pakete · Lauf 2026-11-14 · FEHLER · ABBRUCH")


def test_b10_pip_audit_fehlt(monkeypatch, tmp_path):
    monkeypatch.setenv("KS_PIPAUDIT_PYTHON", str(tmp_path / "gibt-es-nicht" / "python.exe"))
    with pytest.raises(wp.Abbruch) as exc:
        wp.Aussen(_REPO).pip_audit_version()
    assert "pip install pip-audit==" + wp.PIP_AUDIT_VERSION in str(exc.value) and "venv" in str(exc.value)


def test_b10_pip_audit_exit_1_ohne_json_ist_ein_fehler_mit_json_der_normalfall():
    stderr = (FIX / "pip_audit_netzfehler.stderr.txt").read_text(encoding="utf-8")
    with pytest.raises(wp.Abbruch) as exc:
        wp.json_objekt(1, "", stderr, "pip-audit x.txt", "dependencies")
    assert "Exit 1" in str(exc.value) and "ProxyError" in str(exc.value)
    funde = fix("pip_audit_lock.json")
    assert wp.json_objekt(1, json.dumps(funde), "Found 3 known vulnerabilities", "pip-audit", "dependencies") == funde


def test_b10_laufabbruch_nennt_den_einrichtungsbefehl():
    class OhneAudit(Fake):
        def pip_audit_version(self):
            raise wp.Abbruch("pip-audit fehlt; einmalig einrichten:\n" + wp.EINRICHTUNG)
    rc, out, err = starten(OhneAudit(), "--json")
    assert rc == 1 and out == "" and "pip install pip-audit==2.10.1" in err


def test_abweichende_pip_audit_version_ist_nur_eine_warnung():
    fake = Fake()
    fake.version = "2.11.0"
    daten = daten_von(fake)
    assert any("2.11.0" in w["text"] for w in daten["warnungen"])


def test_b11_npm_fehlt_ist_ein_laut_abbruch():
    rc, out, err = starten(Fake(npm=None, auftrag_text=auftrag("ja")), "--json")
    assert rc == 1 and out == "" and err.startswith("ABBRUCH: npm fehlt")


@pytest.mark.parametrize("zeile", ["foo>=1.0", "-r andere.txt"])
def test_b12_listenzeile_ohne_pin_ist_ein_fehler(zeile):
    texte = {CI: "anyio==4.14.1\n%s\n" % zeile, STACK: "", LOCK: "", ADAPTER: ""}
    rc, out, err = starten(Fake(texte=texte, npm=False), "--json")
    assert rc == 1 and out == "" and CI in err and zeile in err and "Zeile 2" in err


def test_w16_pins_lesen_echte_listen():
    # Auftrag Punkt 1: synthetische Kommentarprobe erkennt kaputte Repo-Pins nicht.
    for name in wp.LISTEN:
        text = (_REPO / name).read_text(encoding='utf-8')
        pins = wp.pins_lesen(name, text)
        echte_zeilen = [z for z in text.splitlines() if z.strip() and not z.lstrip().startswith('#')]
        assert len(pins) == len(echte_zeilen) > 0, name


def test_pins_lesen_ignoriert_kommentare_und_leerzeilen():
    assert wp.pins_lesen("l", "# k\n\nanyio==4.14.1\nPyJWT==2.13.0a3\n") == [("anyio", "4.14.1"), ("PyJWT", "2.13.0a3")]


# --------------------------------------------------------------------------- #
# Beispiel 13 und 16: nur lesen, Listen aus origin/main in Temp-Ordner
# --------------------------------------------------------------------------- #
def test_b13_nur_pruefen_aendert_nichts_und_ist_sonst_gleich():
    fake_a, fake_b = Fake(npm=False), Fake(npm=False)
    a, b = daten_von(fake_a), daten_von(fake_b, "--nur-pruefen")
    assert a["nur_pruefen"] is False and b["nur_pruefen"] is True
    assert {k: v for k, v in a.items() if k != "nur_pruefen"} == {k: v for k, v in b.items() if k != "nur_pruefen"}
    for pfad in fake_b.temp_pfade:                              # gearbeitet wird nur im Temp-Ordner
        assert _REPO not in pfad.parents


def test_w16_eingabe_liste_audit_und_direktpin():
    # Fund 13; Nachbar: test_worker_liste_steht_an_fuenfter_stelle (nur Worker-Liste).
    name = 'requirements-eingabe.txt'
    assert name in wp.LISTEN and name in wp.DIREKT_LISTEN
    texte = {n: '' for n in wp.LISTEN}
    texte[name] = 'beispielpaket==1.0\n'
    audits = {n: audit() for n in wp.LISTEN}
    audits[name] = audit(dep('beispielpaket', '1.0', 'TEST-1'))
    fake = Fake(texte=texte, audits=audits, npm=False, extra={},
                pypi={'beispielpaket': pypi_antwort('1.0')})
    daten = daten_von(fake)
    assert (name, 'beispielpaket==1.0\n') in fake.audit_aufrufe
    fund = next(m for m in daten['melden'] if m['paket'] == 'beispielpaket')
    assert fund['stufe'] == '1'
    assert fund['belege']['direkt'] == [name]


def test_worker_liste_steht_an_fuenfter_stelle():
    # W16: Eingabe-Umgebung ist eine eigene sechste Audit-Liste; Worker bleibt fuenfte.
    assert len(wp.LISTEN) == 6
    assert wp.LISTEN[4] == "requirements-worker.txt"
    texte = {name: "" for name in wp.LISTEN}
    texte[WORKER] = "filelock==4.3.0\n"
    fake = Fake(texte=texte, npm=False, extra={})
    daten_von(fake)
    assert (WORKER, False) in fake.gelesen
    assert len(fake.audit_aufrufe) == 6
    assert any(name == WORKER and "filelock==4.3.0" in text for name, text in fake.audit_aufrufe)


def test_b16_listen_kommen_aus_origin_main_in_einen_temp_ordner():
    main_text = {CI: "anyio==4.14.1\n", STACK: "", LOCK: "", ADAPTER: ""}
    baum_text = dict(main_text, **{CI: "anyio==4.99.9\n"})
    fake = Fake(texte=main_text, baum=baum_text, audits={n: audit() for n in wp.LISTEN}, npm=True,
                npm_audit={"vulnerabilities": {}})
    daten_von(fake)
    assert (CI, "anyio==4.14.1\n") in [(n, t.split("\n", 1)[0] + "\n") for n, t in fake.audit_aufrufe]
    assert all(aus_baum is False for rel, aus_baum in fake.gelesen)
    assert wp.NPM_PAKET in [r for r, _ in fake.gelesen] and wp.NPM_SPERRE in [r for r, _ in fake.gelesen]
    assert fake.temp_pfade and all(_REPO not in p.parents and not p.exists() for p in fake.temp_pfade)
    assert len({p.parent for p in fake.temp_pfade if p.suffix}) == 1   # alle Kopien in einem Ordner
    # Probelauf: Listen und Auftrag aus dem Arbeitsbaum
    fake2 = Fake(texte=main_text, baum=baum_text, audits={n: audit() for n in wp.LISTEN}, npm=False)
    daten_von(fake2, "--nur-pruefen")
    assert all(aus_baum is True for rel, aus_baum in fake2.gelesen)
    assert any("4.99.9" in t for n, t in fake2.audit_aufrufe)


def test_b16_fehlende_datei_in_origin_main_nennt_die_datei():
    texte = {CI: "anyio==4.14.1\n", STACK: "", LOCK: ""}          # ADAPTER fehlt
    rc, out, err = starten(Fake(texte=texte, baum=texte, npm=False), "--json")
    assert rc == 1 and out == "" and wp.LISTEN[3] in err


def _wegwerf_repo(ort, dateien):
    """Git-Repo mit den Dateien in `origin/main` (nur der Ref, ohne Gegenstelle)."""
    for rel, text in dateien.items():
        pfad = ort / rel
        pfad.parent.mkdir(parents=True, exist_ok=True)
        pfad.write_text(text, encoding="utf-8")
    for argv in (["init", "-q"], ["add", "-A"],
                 ["-c", "user.name=t", "-c", "user.email=t@example.invalid", "-c", "commit.gpgsign=false",
                  "commit", "-q", "-m", "t"],
                 ["update-ref", "refs/remotes/origin/main", "HEAD"]):
        subprocess.run(["git", *argv], cwd=ort, check=True, capture_output=True, stdin=subprocess.DEVNULL, timeout=60)


def test_listen_kommen_aus_dem_repo_des_skripts(monkeypatch, tmp_path):
    werkzeug, auftrags_ort = tmp_path / "werkzeug", tmp_path / "auftrag"
    skript = werkzeug / "scripts" / "worker_pakete.py"
    _wegwerf_repo(werkzeug, {"scripts/worker_pakete.py": Path(wp.__file__).read_text(encoding="utf-8"),
                             EINGABE: "anyio==4.14.1\n", wp.AUFTRAG_REL: "Werkzeug\n"})
    _wegwerf_repo(auftrags_ort, {wp.AUFTRAG_REL: "Auftrag\n", "nur-auftrag.txt": "x==1\n"})
    monkeypatch.setenv("KS_AUFTRAG_ORT", str(auftrags_ort))
    monkeypatch.setattr(sys, "path", list(sys.path))              # das Skript traegt seinen Ordner ein
    spec = importlib.util.spec_from_file_location("_wp_aus_werkzeug", skript)
    modul = importlib.util.module_from_spec(spec)
    monkeypatch.setitem(sys.modules, spec.name, modul)
    spec.loader.exec_module(modul)
    aussen = modul.Aussen()
    for aus_baum in (False, True):
        assert aussen.lesen(EINGABE, aus_baum) == "anyio==4.14.1\n"
        assert aussen.lesen(wp.AUFTRAG_REL, aus_baum) == "Auftrag\n"
        with pytest.raises(modul.Abbruch, match="nur-auftrag.txt"):     # kein Rueckfall auf den Auftrags-Ort
            aussen.lesen("nur-auftrag.txt", aus_baum)


# Naechster: test_listen_kommen_aus_dem_repo_des_skripts prueft Orte, keine Werte.
# U1 Beispiel 2 | „es entsteht kein halbfertiger Text“.
@pytest.mark.parametrize('aus_baum', [False, True])
def test_auftrag_bekommt_werte_oder_bricht_ab(monkeypatch, tmp_path, aus_baum):
    import worker_werte as ww

    monkeypatch.setenv('KS_ABLAGE_ORDNER', str(tmp_path / 'ablage_zustand'))
    vorgabe = tmp_path / 'namen.json'
    vorgabe.write_text(json.dumps({'version': 1, 'werte': {
        'PROBE': {'zweck': 'Kunstwert', 'vorgabe': None}}}), encoding='utf-8')
    monkeypatch.setattr(ww, 'VORGABE', vorgabe)
    repo = tmp_path / 'repo'
    _wegwerf_repo(repo, {wp.AUFTRAG_REL: 'Auftrag @@{PROBE}\n',
                        'liste.txt': '@@{PROBE}\n', 'ohne.txt': 'Unveraendert\n'})
    aussen = wp.Aussen(repo)
    aussen.auftrag_root = repo
    assert aussen.lesen('liste.txt', aus_baum) == '@@{PROBE}\n'
    assert aussen.lesen('ohne.txt', aus_baum) == 'Unveraendert\n'
    with pytest.raises(wp.Abbruch) as fehler:
        aussen.lesen(wp.AUFTRAG_REL, aus_baum)
    assert all(t in str(fehler.value) for t in ('PROBE', wp.AUFTRAG_REL, 'worker_werte_rechner.json'))
    ablage = tmp_path / 'ablage_zustand'
    ablage.mkdir(exist_ok=True)
    (ablage / 'worker_werte_rechner.json').write_text(
        json.dumps({'version': 1, 'werte': {'PROBE': 'Kunsttext'}}), encoding='utf-8')
    assert aussen.lesen(wp.AUFTRAG_REL, aus_baum) == 'Auftrag Kunsttext\n'
    # Platzhalter-freie Auftraege oeffnen selbst eine kaputte Namensliste nicht.
    monkeypatch.setattr(wp, 'AUFTRAG_REL', 'ohne.txt')
    vorgabe.write_text('{kaputt', encoding='utf-8')
    assert aussen.lesen('ohne.txt', aus_baum) == 'Unveraendert\n'


def test_lesen_ohne_datei_im_arbeitsbaum_nennt_die_datei(tmp_path):
    with pytest.raises(wp.Abbruch) as exc:
        wp.Aussen(tmp_path).lesen("requirements-x.txt", True)
    assert "requirements-x.txt" in str(exc.value)


def test_temp_ordner_wird_auch_bei_fehler_geraeumt():
    class Kaputt(Fake):
        def audit_python(self, liste):
            super().audit_python(liste)
            raise wp.Abbruch("pip-audit kaputt (Test)")
    fake = Kaputt(npm=False)
    rc, out, err = starten(fake, "--json")
    assert rc == 1 and "kaputt" in err and fake.temp_pfade and not fake.temp_pfade[0].exists()


# --------------------------------------------------------------------------- #
# Beispiel 17: npm-Teil per Kopf
# --------------------------------------------------------------------------- #
def test_b17_npm_nein_ruft_npm_nicht():
    fake = Fake(npm=True, auftrag_text=auftrag("nein"))
    daten = daten_von(fake)
    assert fake.npm_aufrufe == []
    assert not any(k.startswith("npm_") for k in daten["zaehlung"])
    assert any("npm-Teil abgeschaltet" in w["text"] for w in daten["warnungen"])
    assert wp.NPM_SPERRE not in [r for r, _ in fake.gelesen]


def test_b17_npm_ja_laeuft_den_teil():
    fake = Fake(npm=True, npm_audit=fix("npm_audit_voll.json"), sperre=json.dumps(fix("npm_lock_ausschnitt.json")),
                npm_out=fix("npm_outdated.json"))
    daten = daten_von(fake)
    assert fake.npm_aufrufe == ["audit", "outdated"] and daten["zaehlung"]["npm_funde"] == 9


@pytest.mark.parametrize("wert", ["vielleicht", None])
def test_b17_npm_ungueltig_oder_fehlend_ist_ein_fehler(wert):
    rc, out, err = starten(Fake(auftrag_text=auftrag(wert)), "--json")
    assert rc == 1 and out == "" and "npm" in err


# --------------------------------------------------------------------------- #
# Beispiele 14 und 15: Wiederholungsschluessel je Kennung
# --------------------------------------------------------------------------- #
def lauf_mit_ids(*ids):
    return auswerten({CI: [("pillow", "12.2.0")]}, {CI: pillow_audit(*ids)}, {"pillow": info("12.2.0")},
                        heute=HEUTE)


def merkmal_faelle(daten):
    """Merkmal des Berichts, wie der Starter es schreibt, und zurueck gelesen wie er es liest."""
    text = ws.faelle_merkmal("pakete", daten["melden"])
    name, liste = ws.FAELLE_MERKMAL.findall(text)[-1]
    assert name == "pakete"
    return text, ws.letzter_bericht(letzter_bericht_stub(json.loads(liste)), "pakete")[1]


def test_b14_wegfallende_kennung_loest_keine_marke_aus():
    _, bekannte = merkmal_faelle(lauf_mit_ids("A", "B"))
    neu = lauf_mit_ids("A")
    assert ws.neue_faelle(neu["melden"], bekannte) == []        # melden 0, keine Marke
    text, _ = merkmal_faelle(neu)
    assert "pillow==12.2.0:A" in text and "pillow==12.2.0:B" not in text


def test_b15_hinzukommende_kennung_loest_die_marke_aus_nur_sie_ist_neu():
    _, bekannte = merkmal_faelle(lauf_mit_ids("A"))
    neu = lauf_mit_ids("A", "C")
    neue = ws.neue_faelle(neu["melden"], bekannte)
    assert [m["id"] for m in neue] == ["C"] and bool(neue)
    assert len(neu["melden"]) - len(neue) == 1                  # A bleibt offen


# --------------------------------------------------------------------------- #
# Starter-Naht und Ausgabe
# --------------------------------------------------------------------------- #
def test_starter_naht_ganzer_lauf_erfuellt_den_vertrag():
    fake = Fake(audits={CI: fix("pip_audit_ci_ausschnitt.json"), STACK: audit(), LOCK: fix("pip_audit_lock.json"),
                        ADAPTER: fix("pip_audit_leer.json"), WORKER: audit(), EINGABE: audit()},
                pypi={"pillow": fix("pypi_mit_link.json"), "anyio": fix("pypi_anyio.json"),
                      "certifi": fix("pypi_certifi.json")}, npm=False)
    daten = daten_von(fake)
    ws.pruefe_ergebnis(daten)
    neue = ws.neue_faelle(daten["melden"], set())
    assert neue and all(ws._fall_schluessel(f)[:2] == ("0", "sicherheit") for f in neue)
    assert all(isinstance(u["hauptversion_hoeher"], bool) for u in daten["updates"])
    pillow = next(u for u in daten["updates"] if u["name"] == "pillow")
    assert pillow["hauptversion_hoeher"] is True and pillow["aenderungs_link"]
    certifi = [u for u in daten["updates"] if u["name"] == "certifi"]
    assert {u["liste"] for u in certifi} == {CI, LOCK} and all(u["aenderungs_link"] is None for u in certifi)
    z = daten["zaehlung"]
    # W16: sechs gepruefte Listen einschliesslich Eingabe-Umgebung.
    assert z["listen"] == 6 and z["pins"] == sum(e["pins"] for e in z["je_liste"].values())


def test_text_ausgabe_ohne_json():
    rc, out, err = starten(Fake(npm=False))
    assert rc == 0 and err == "" and out.startswith("pakete · Stand 2026-11-14")


def test_abbruch_unerwartete_ausnahme_endet_laut():
    class Bruch(Fake):
        def audit_python(self, liste):
            raise KeyError("x")
    rc, out, err = starten(Bruch(npm=False), "--json")
    assert rc == 1 and out == "" and "ABBRUCH: unerwartet: KeyError" in err


def test_fixtures_sind_lesbar_und_gekuerzt():
    for f in FIX.glob("*.json"):
        json.loads(f.read_text(encoding="utf-8"))
        assert f.stat().st_size < 25_000, f.name


def test_kein_fixture_traegt_beschreibungstexte_ueber_80_zeichen():
    for name in ("pip_audit_ci_ausschnitt.json", "pip_audit_lock.json"):
        for d in fix(name)["dependencies"]:
            for v in d["vulns"]:
                assert len(v["description"]) <= 83


def test_deepcopy_der_eingaben_bleibt_unveraendert():
    ci = fix("pip_audit_ci_ausschnitt.json")
    vorher = copy.deepcopy(ci)
    auswerten({CI: []}, {CI: ci}, {}, heute=HEUTE)
    assert ci == vorher


# --------------------------------------------------------------------------- #
# Audit R1
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize("kaputt", [
    {"dependencies": None},
    {"dependencies": [{"name": "anyio", "version": "4.14.1"}]},                     # ohne vulns
    {"dependencies": [{"name": "anyio", "version": "4.14.1", "vulns": None}]},
    {"dependencies": [{"name": "anyio", "version": "4.14.1", "vulns": [{"fix_versions": []}]}]},   # ohne id
])
def test_r1_unvollstaendiges_pip_audit_format_ist_ein_abbruch(kaputt):
    audits = {n: audit() for n in wp.LISTEN}
    audits[CI] = kaputt
    texte = {CI: "anyio==4.14.1\n", STACK: "", LOCK: "", ADAPTER: ""}
    rc, out, err = starten(Fake(audits=audits, texte=texte, npm=False), "--json")
    assert rc == 1 and out == "" and err.startswith("ABBRUCH: pip-audit")


def npm_audit_mit(via=None, nodes=("node_modules/x", "node_modules/a/node_modules/x"), mit_via=True):
    e = {"severity": "high", "nodes": list(nodes), "fixAvailable": True}
    if mit_via:
        e["via"] = via if via is not None else [{"url": "https://github.com/advisories/GHSA-aaaa",
                                                 "severity": "high", "title": "t", "range": "<1.5.0"}]
    return {"vulnerabilities": {"x": e}}


MEHR_SPERRE = json.dumps({"packages": {"node_modules/x": {"version": "2.0.0"},
                                       "node_modules/a/node_modules/x": {"version": "1.0.0"}}})


def test_r3_npm_mehrere_versionen_enden_laut():
    with pytest.raises(wp.Abbruch) as exc:
        wp.npm_funde(npm_audit_mit(), MEHR_SPERRE)
    m = str(exc.value)
    assert "x" in m and "1.0.0, 2.0.0" in m and "Zuordnung Kennung->Version nicht eindeutig" in m
    assert "SemVer-Auswertung nicht gebaut (W5-Audit R3)" in m


def test_r3_npm_befund_ohne_kennung_endet_laut():
    via = [{"title": "a", "severity": "high"}, {"title": "b", "severity": "low"}]
    with pytest.raises(wp.Abbruch) as exc:
        wp.npm_funde(npm_audit_mit(via, nodes=["node_modules/x"]), MEHR_SPERRE)
    assert "ohne auswertbare Kennung" in str(exc.value)


def test_r3_npm_kennung_aus_source_wenn_url_fehlt():
    melden, *_ = wp.npm_funde(npm_audit_mit([{"source": 42, "title": "a"}], nodes=["node_modules/x"]), MEHR_SPERRE)
    assert melden[0]["detail"] == "npm:x@2.0.0:npm-42"


def test_r3_pip_audit_skip_nur_bei_nicht_bei_pypi_eine_warnung():
    gut = {"name": "privat", "skip_reason": "Dependency not found on PyPI and could not be audited: privat (1.0)"}
    daten = auswerten({CI: [("privat", "1.0")]}, {CI: audit(gut)}, {"privat": info("1.0")}, heute=HEUTE)
    assert any("nicht geprueft" in w["text"] for w in daten["warnungen"])
    schlecht = {"name": "x", "skip_reason": "requirement marked as editable"}
    with pytest.raises(wp.Abbruch) as exc:
        auswerten({CI: [("x", "1.0")]}, {CI: audit(schlecht)}, {"x": info("1.0")}, heute=HEUTE)
    assert "unerwartetem Grund" in str(exc.value)


def test_r3_temp_ordner_im_repo_endet_vor_dem_kopieren(monkeypatch, tmp_path):
    repo = tmp_path / "repo"
    (repo / "tmp").mkdir(parents=True)
    monkeypatch.setattr(wp.tempfile, "mkdtemp", lambda prefix="": str(repo / "tmp" / "worker_x"))
    (repo / "tmp" / "worker_x").mkdir()
    fake = Fake(npm=False)
    fake.root = repo
    rc, out, err = starten(fake, "--json")
    assert rc == 1 and out == "" and "liegt im Repo" in err and fake.audit_aufrufe == []


# Nachbesserung 1: der bisherige Temp-Test prueft nur aussen.root, nicht die Werkstatt.
def test_text_ort_temp_in_werkstatt_bricht_ab(tmp_path, monkeypatch):
    from test_worker_werte import text_orte
    w = text_orte(tmp_path, monkeypatch)
    monkeypatch.setattr(wp, '_REPO', w.werkstatt)
    fake = Fake(npm=False)
    fake.root = w.werkzeug
    assert fake.auftrag_root == w.werkzeug
    temp = w.werkstatt / 'tmp/worker_x'
    temp.mkdir(parents=True)
    monkeypatch.setattr(wp.tempfile, 'mkdtemp', lambda prefix='': str(temp))
    rc, out, err = starten(fake, '--json')
    assert rc == 1 and out == '' and 'liegt im Repo' in err
    assert fake.audit_aufrufe == []


def test_r2_npm_eine_version_bleibt_wie_gemessen():
    melden, *_ = wp.npm_funde(npm_audit_mit(nodes=["node_modules/x"]), MEHR_SPERRE)
    assert [m["detail"] for m in melden] == ["npm:x@2.0.0:GHSA-aaaa"]


def test_r2_npm_node_fehlt_in_der_sperrdatei_ist_ein_abbruch():
    with pytest.raises(wp.Abbruch) as exc:
        wp.npm_funde(npm_audit_mit(nodes=["node_modules/x", "node_modules/weg"]), MEHR_SPERRE)
    assert "node_modules/weg" in str(exc.value) and wp.NPM_SPERRE in str(exc.value)


@pytest.mark.parametrize("via", [None, [], "text", [3]])
def test_r2_npm_eintrag_ohne_lesbares_via_ist_ein_abbruch(via):
    audit_npm = npm_audit_mit(mit_via=False) if via is None else npm_audit_mit(via=via)
    with pytest.raises(wp.Abbruch) as exc:
        wp.npm_funde(audit_npm, MEHR_SPERRE)
    assert "via" in str(exc.value)


def test_r2_npm_nur_textliche_via_ist_ein_folge_paket():
    melden, betroffen, eigen, folge = wp.npm_funde(npm_audit_mit(via=["y", "z"]), MEHR_SPERRE)
    assert melden == [] and (betroffen, eigen, folge) == (1, 0, 1)


def test_r1_temp_ordner_nicht_geraeumt_wird_zur_warnung(monkeypatch):
    def kaputt(pfad, *a, **k):
        raise OSError("Handle offen (Test)")
    monkeypatch.setattr(wp.shutil, "rmtree", kaputt)
    fake = Fake(npm=False)
    daten = daten_von(fake)
    w = [x["text"] for x in daten["warnungen"] if "nicht geraeumt" in x["text"]]
    assert len(w) == 1 and str(fake.temp_pfade[0].parent) in w[0] and "Handle offen" in w[0]
    shutil_rest = fake.temp_pfade[0].parent
    monkeypatch.undo()
    wp.shutil.rmtree(shutil_rest, ignore_errors=True)     # Test-Aufraeumen


def test_r1_temp_ordner_nicht_geraeumt_im_fehlerpfad_steht_auf_stderr(monkeypatch, capsys):
    monkeypatch.setattr(wp.shutil, "rmtree", lambda p, *a, **k: (_ for _ in ()).throw(OSError("gesperrt")))

    class Kaputt(Fake):
        def audit_python(self, liste):
            super().audit_python(liste)
            raise wp.Abbruch("pip-audit kaputt (Test)")
    fake = Kaputt(npm=False)
    rc, out, err = starten(fake, "--json")
    assert rc == 1 and "ABBRUCH" in err
    assert "WARNUNG: Temp-Ordner nicht geraeumt" in capsys.readouterr().err
    monkeypatch.undo()
    wp.shutil.rmtree(fake.temp_pfade[0].parent, ignore_errors=True)


def test_r1_packaging_fehlt_endet_laut_mit_abbruch(monkeypatch):
    monkeypatch.setattr(wp, "PACKAGING_FEHLT", "No module named 'packaging'")
    rc, out, err = starten(Fake(npm=False), "--json")
    assert rc == 1 and out == "" and err.startswith("ABBRUCH: ") and "pip install packaging" in err


# --------------------------------------------------------------------------- #
# #2590: Drei-Stufen-Sortierung (Direkt-Pin · Import im Betriebs-Code · nur Mit-Abhaengigkeit)
# --------------------------------------------------------------------------- #
OTEL_KARTE = {"opentelemetry": ["opentelemetry-api", "opentelemetry-sdk"], "PIL": ["Pillow"],
              "filelock": ["filelock"], "jwt": ["PyJWT"]}
OTEL_IMPORTE = [("scripts/cli_adapter.py", 713, "        from opentelemetry.propagate import inject"),
                ("scripts/cli_adapter.py", 808, "    from opentelemetry import trace"),
                ("tests/_im_prozess.py", 385, "import filelock"),
                (f"scripts/{_ARCHIV}/alt/bild.py", 3, "from PIL import Image")]


def stufen_fake(**kw):
    """Ganzer Lauf mit Funden in fuenf Paketen: pillow (nur Archiv-Import), filelock (nur Tests),
    opentelemetry-api (Betrieb), pyjwt (kein Import), foo-bar (nicht in der Modul-Karte)."""
    ci = audit(dep("pillow", "12.2.0", "P-1", "P-2"), dep("filelock", "3.20.0", "F-1"),
               dep("opentelemetry-api", "1.38.0", "O-1"), dep("PyJWT", "2.10.1", "J-1"), dep("foo-bar", "1.0", "X-1"))
    audits = {n: audit() for n in wp.LISTEN}
    audits[CI] = ci
    kw.setdefault("karte", OTEL_KARTE)
    kw.setdefault("importe", OTEL_IMPORTE)
    return Fake(audits=audits, npm=False, **kw)


def nach_paket(eintraege):
    return {m["paket"]: m for m in eintraege}


def test_2590_jede_stufe_im_ganzen_lauf():
    # V7: Die fuenfte Audit-Liste braucht Pins; Bereiche prueft weiterhin
    # test_2590_direkt_namen_tolerant_und_laut, alle Stufen-Assertions bleiben erhalten.
    fake = stufen_fake(extra={WORKER: "# k\nvulture==2.16\npyjwt==2.10.1\n"},
                       pypi={"vulture": pypi_antwort("2.16")})
    fake.texte[STACK] = "# Kopf\njsonschema==4.26.0\n"
    daten = daten_von(fake)
    melden, mit = nach_paket(daten["melden"]), nach_paket(daten["mit_abhaengigkeit"])
    assert set(melden) == {"pyjwt", "opentelemetry-api", "foo-bar"}
    assert set(mit) == {"pillow", "filelock"}
    assert melden["pyjwt"]["stufe"] == "1" and melden["pyjwt"]["belege"]["direkt"] == ["requirements-worker.txt"]
    otel = melden["opentelemetry-api"]
    assert otel["stufe"] == "2" and otel["zuordnung"] == "metadaten"
    assert otel["belege"]["betrieb"] == ["scripts/cli_adapter.py:713", "scripts/cli_adapter.py:808"]
    assert otel["belege"]["module"] == ["opentelemetry"] and otel["belege"]["anzahl"]["betrieb"] == 2
    assert melden["foo-bar"]["stufe"] == "ungeklaert" and melden["foo-bar"]["zuordnung"] == "geraten"
    assert any(w.get("paket") == "foo-bar" and "geraten (foo_bar)" in w["text"] for w in daten["warnungen"])
    assert daten["zaehlung"]["stufen"] == {"1": 1, "2": 1, "ungeklaert": 1, "3": 3}
    assert fake.grep_aufrufe == [False]                          # Normal-Lauf: Inventar gegen origin/main


def test_2590_nur_test_import_bleibt_stufe_3_mit_tests_beleg():
    fl = nach_paket(daten_von(stufen_fake())["mit_abhaengigkeit"])["filelock"]
    assert fl["stufe"] == "3" and fl["belege"]["betrieb"] == []
    assert fl["belege"]["tests"] == ["tests/_im_prozess.py:385"]


def test_2590_archiv_import_zaehlt_nicht():
    pillow = [m for m in daten_von(stufen_fake())["mit_abhaengigkeit"] if m["paket"] == "pillow"]
    assert len(pillow) == 2 and all(m["stufe"] == "3" for m in pillow)
    assert pillow[0]["belege"]["betrieb"] == [] and pillow[0]["belege"]["tests"] == []
    assert "PIL" not in wp.import_inventar(OTEL_IMPORTE)


def test_2590_geratene_zuordnung_mit_betriebs_import_ist_stufe_2():
    fake = stufen_fake(importe=OTEL_IMPORTE + [("scripts/x.py", 1, "import foo_bar")])
    fb = nach_paket(daten_von(fake)["melden"])["foo-bar"]
    assert fb["stufe"] == "2" and fb["zuordnung"] == "geraten" and fb["belege"]["betrieb"] == ["scripts/x.py:1"]


def test_2590_kein_fund_verschwindet_und_summe_stimmt():
    daten = daten_von(stufen_fake())
    gemeldet = {m["detail"] for m in daten["melden"]}
    mit = {m["detail"] for m in daten["mit_abhaengigkeit"]}
    assert gemeldet | mit == {"pillow==12.2.0:P-1", "pillow==12.2.0:P-2", "filelock==3.20.0:F-1",
                              "opentelemetry-api==1.38.0:O-1", "pyjwt==2.10.1:J-1", "foo-bar==1.0:X-1"}
    assert not gemeldet & mit
    z = daten["zaehlung"]
    assert sum(z["stufen"].values()) == z["sicherheit_funde"] == len(gemeldet) + len(mit) == 6


def test_2590_npm_direkt_gegen_transitiv():
    fake = Fake(npm=True, npm_audit=fix("npm_audit_voll.json"), sperre=json.dumps(fix("npm_lock_ausschnitt.json")),
                npm_out=fix("npm_outdated.json"),
                paket_json={"dependencies": {"zod": "^3"}, "devDependencies": {"toml": "^3"}})
    daten = daten_von(fake)
    assert {m["paket"] for m in daten["melden"]} == {"zod", "toml"}
    assert all(m["stufe"] == "1" and m["belege"]["direkt"] == [wp.NPM_PAKET] for m in daten["melden"])
    mit = daten["mit_abhaengigkeit"]
    assert {m["paket"] for m in mit} == {"@grpc/grpc-js", "@opentelemetry/core", "effect"}
    assert all(m["stufe"] == "3" and m["belege"]["hinweis"] == wp.NPM_HINWEIS for m in mit)
    z = daten["zaehlung"]
    assert sum(z["stufen"].values()) == z["sicherheit_funde"] + z["npm_funde"] == 9


def test_2590_belege_auf_fuenf_gekappt_mit_gesamtzahl():
    importe = [("scripts/m%d.py" % i, 1, "import filelock") for i in range(7)]
    fl = nach_paket(daten_von(stufen_fake(importe=importe))["melden"])["filelock"]
    assert fl["stufe"] == "2" and len(fl["belege"]["betrieb"]) == wp.BELEG_KAPPE == 5
    assert fl["belege"]["anzahl"]["betrieb"] == 7


@pytest.mark.parametrize("text, erwartet", [
    ("import a.b as c, d", ["a", "d"]),
    ("from a.b import (x,", ["a"]),
    ("from . import x", []),
    ("from .y import x", []),
    ("    import os  # Kommentar, mit Komma", ["os"]),
    ("from __future__ import annotations", ["__future__"]),
])
def test_2590_import_zeilen_lesen(text, erwartet):
    assert wp.import_module(text) == erwartet


def test_2590_fundstellen_art():
    assert [wp.fundstellen_art(p) for p in ("scripts/a.py", "tests/x/b.py", "scripts/test_c.py", "conftest.py",
                                            f"{_ARCHIV}/d.py", f"scripts/{_ARCHIV}/e.py")] == \
        ["betrieb", "tests", "tests", "tests", "archiv", "archiv"]


def test_2590_direkt_namen_tolerant_und_laut():
    text = "# k\nvulture==2.16\nfoo>=1.0\nbar[x]==2; python_version>'3'\nBaz_Q\nqux==1  # inline\n"
    assert wp.direkt_namen_lesen("l", text) == {"vulture", "foo", "bar", "baz-q", "qux"}
    for kaputt in ("-r andere.txt", "-e .", "foo bar"):
        with pytest.raises(wp.Abbruch) as exc:
            wp.direkt_namen_lesen("liste.txt", "ok==1\n%s\n" % kaputt)
        assert "liste.txt Zeile 2" in str(exc.value)


def test_2590_echte_worker_liste_ist_lesbar():
    text = (_REPO / "requirements-worker.txt").read_text(encoding="utf-8")
    assert {"vulture", "dead", "radon", "cronsim", "tzdata"} <= wp.direkt_namen_lesen("requirements-worker.txt", text)


def test_2590_direkt_liste_unlesbar_bricht_den_lauf_ab():
    rc, out, err = starten(stufen_fake(extra={"requirements-worker.txt": "-r x.txt\n"}), "--json")
    assert rc == 1 and out == "" and "requirements-worker.txt Zeile 1" in err


def test_2590_freeze_listen_sind_kein_direkt_pin():
    assert CI not in wp.DIREKT_LISTEN and LOCK not in wp.DIREKT_LISTEN
    pillow = [m for m in daten_von(stufen_fake())["mit_abhaengigkeit"] if m["paket"] == "pillow"]
    assert pillow and all(m["belege"]["direkt"] == [] for m in pillow)     # pillow steht nur in der CI-Liste


def test_2590_probelauf_greppt_im_arbeitsbaum():
    fake = stufen_fake()
    daten_von(fake, "--nur-pruefen")
    assert fake.grep_aufrufe == [True]


def test_2590_runner_python_fehlt_endet_laut(monkeypatch, tmp_path):
    weg = tmp_path / "kein" / "python.exe"
    monkeypatch.setenv("KS_RUNNER_PYTHON", str(weg))
    with pytest.raises(wp.Abbruch) as exc:
        wp.Aussen(_REPO).paket_module()
    assert str(weg) in str(exc.value) and "KS_RUNNER_PYTHON" in str(exc.value)


class _Antwort:
    def __init__(self, rc, out="", err=""):
        self.returncode, self.stdout, self.stderr = rc, out, err


def test_2590_git_grep_aufruf_und_lesen(monkeypatch):
    aufrufe = []

    def lauf(argv, cwd=None):
        aufrufe.append(argv)
        return _Antwort(0, "origin/main:scripts/a.py:12:import x\norigin/main:tests/b.py:3:from y import z: q\n")
    monkeypatch.setattr(wp, "_lauf", lauf)
    assert wp.Aussen(_REPO).import_fundstellen(False) == [("scripts/a.py", 12, "import x"),
                                                          ("tests/b.py", 3, "from y import z: q")]
    argv = aufrufe[0]
    assert "origin/main" in argv and argv[-len(wp.IMPORT_PFADE):] == list(wp.IMPORT_PFADE)
    assert ":(exclude)_archive" in argv and f":(exclude)**/{_ARCHIV}/**" in argv
    monkeypatch.setattr(wp, "_lauf", lambda argv, cwd=None: _Antwort(0, "scripts/a.py:x:import y\n"))
    with pytest.raises(wp.Abbruch):
        wp.Aussen(_REPO).import_fundstellen(True)


def test_2590_git_grep_ohne_treffer_und_fehler(monkeypatch):
    monkeypatch.setattr(wp, "_lauf", lambda argv, cwd=None: _Antwort(1))
    assert wp.Aussen(_REPO).import_fundstellen(True) == []
    monkeypatch.setattr(wp, "_lauf", lambda argv, cwd=None: _Antwort(128, "", "fatal: bad revision"))
    with pytest.raises(wp.Abbruch) as exc:
        wp.Aussen(_REPO).import_fundstellen(False)
    assert "Exit 128" in str(exc.value) and "bad revision" in str(exc.value)


def test_2590_runner_python_modul_karte(monkeypatch, tmp_path):
    py = tmp_path / "python.exe"
    py.write_text("", encoding="utf-8")
    monkeypatch.setenv("KS_RUNNER_PYTHON", str(py))
    monkeypatch.setattr(wp, "_lauf", lambda argv, cwd=None: _Antwort(0, json.dumps({"PIL": ["Pillow"]})))
    assert wp.module_je_paket(wp.Aussen(_REPO).paket_module()) == {"pillow": ["PIL"]}
    monkeypatch.setattr(wp, "_lauf", lambda argv, cwd=None: _Antwort(1, "", "Traceback x"))
    with pytest.raises(wp.Abbruch) as exc:
        wp.Aussen(_REPO).paket_module()
    assert "Exit 1" in str(exc.value)


def test_2590_text_ausgabe_zeigt_stufen():
    rc, out, err = starten(stufen_fake())
    assert rc == 0
    assert "Stufen: 1 direkt gepinnt 0 · 2 im Betriebs-Code 1 · ungeklaert 1 · 3 nur Mit-Abhaengigkeit 4" in out
    assert "[2] opentelemetry-api==1.38.0:O-1 · Betrieb scripts/cli_adapter.py:713" in out
    assert "  [3] pillow: 2 Kennungen" in out and "P-1" not in out


# -- Starter-Durchlauf: HANDLUNGSBEDARF nur mit der Zahl aus Stufe 1/2/ungeklaert -------------------------- #
from _worker_ablage import AblageAussen  # noqa: E402

STARTER_AUFTRAG = ("---\nroutine: pakete\nskript: scripts/worker_pakete.py\nmodell: nein\nworker_ticket: 1963\n"
                   "npm: nein\n---\nProsa.\n")


class StarterFake(AblageAussen):
    def __init__(self, root, daten):
        super().__init__(root)
        self.daten = daten

    def git(self, *args):
        if args[:1] == ("rev-parse",):
            return "a" * 40
        raise AssertionError(args)

    def berichte(self, routine):
        return self.vorberichte(routine, [])

    def festes_skript(self, skript_pfad, nur_pruefen, **kw):
        return self.daten


def starter_lauf(tmp_path, daten):
    ort = tmp_path / "Bau_System"
    (ort / ".git").mkdir(parents=True)
    (ort / "scripts").mkdir()
    (ort / "scripts" / "worker_pakete.py").write_text("# x", encoding="utf-8")
    (ort / "docs" / "worker").mkdir(parents=True)
    (ort / "docs" / "worker" / "pakete.md").write_text(STARTER_AUFTRAG, encoding="utf-8")
    ausgabe = []
    rc = ws.starten("pakete", True, root=ort, main_root=ort, aussen=StarterFake(ort, daten), heute=HEUTE,
                    ausgabe=ausgabe.append)
    return rc, "\n".join(ausgabe)


def test_2590_starter_handlungsbedarf_nur_mit_stufe_1_2_ungeklaert(tmp_path):
    daten = daten_von(stufen_fake(), "--nur-pruefen")
    assert len(daten["melden"]) == 2 and len(daten["mit_abhaengigkeit"]) == 4
    rc, text = starter_lauf(tmp_path, daten)
    assert rc == 0 and text.startswith("HANDLUNGSBEDARF: 2 neue Fälle")
    assert "[trocken] keine Ablage; Handlungsbedarf: True" in text
    merkmal = ws.faelle_merkmal("pakete", daten["melden"])
    assert "pillow" not in merkmal and "opentelemetry-api" in merkmal


def test_2590_starter_nur_mit_abhaengigkeit_ohne_handlungsbedarf(tmp_path):
    audits = {n: audit() for n in wp.LISTEN}
    audits[CI] = audit(dep("pillow", "12.2.0", "P-1"))
    daten = daten_von(Fake(audits=audits, npm=False, karte=OTEL_KARTE), "--nur-pruefen")
    assert daten["melden"] == [] and len(daten["mit_abhaengigkeit"]) == 1
    rc, text = starter_lauf(tmp_path, daten)
    assert rc == 0 and not text.startswith("HANDLUNGSBEDARF")
    assert "[trocken] keine Ablage; Handlungsbedarf: False" in text


def test_w13_pin_abweichungen_nur_verschiedene_pins_und_hauptsprung():
    pins = {"a": [("Foo_Bar", "1.0"), ("solo", "1")], "b": [("foo-bar", "2.0"), ("gleich", "1")], "c": [("gleich", "1")]}
    assert wp.pin_abweichungen(pins) == [{"paket": "foo-bar", "versionen": {"a": "1.0", "b": "2.0"}, "hauptsprung": True}]


def test_w13_pin_abweichungen_nicht_vergleichbar_warnt():
    warnungen = []
    block = wp.pin_abweichungen({"a": [("foo", "kaputt")], "b": [("foo", "2.0")]}, warnungen)
    assert block == [{"paket": "foo", "versionen": {"a": "kaputt", "b": "2.0"}, "hauptsprung": False}]
    assert len(warnungen) == 1 and "InvalidVersion" in warnungen[0]["text"] and warnungen[0]["paket"] == "foo"
    assert "kaputt" in warnungen[0]["text"] and "2.0" in warnungen[0]["text"]


def test_w13_runde4_hauptsprung_prueft_alle_behoben_ab_eintraege():
    warnungen = []
    assert wp._fix_hauptsprung("foo", "1.0", ["1.1", "kaputt"], warnungen) is False
    assert len(warnungen) == 1 and "kaputt" in warnungen[0]["text"]              # je unlesbarem Eintrag eine Warnung
    warnungen = []
    assert wp._fix_hauptsprung("foo", "1.0", ["kaputt", "2.0", "auch kaputt"], warnungen) is False
    assert len(warnungen) == 2
    warnungen = []
    assert wp._fix_hauptsprung("foo", "1.0", ["2.0"], warnungen) is True and warnungen == []


def test_ort_archiv_name_aus_wurzeln(monkeypatch):
    """Faengt: die Archiv-Einordnung behaelt ein eigenes Ordner-Literal neben `wurzeln.ARCHIV_ORDNER`."""
    monkeypatch.setattr(wp.wurzeln, "ARCHIV_ORDNER", "_probe_archiv")
    assert wp.fundstellen_art("_probe_archiv/scripts/x.py") == "archiv"

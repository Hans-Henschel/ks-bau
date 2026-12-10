"""E1/E10–E14: feste Konfiguration und optional echte Glance-/Browser-Verträge.

Runtime: KS_COCKPIT_GLANCE_EXE und KS_COCKPIT_BROWSER auf eigene Programme setzen.
Keine Downloads im Test, keine echte Ablage; alle Dateien/Browserprofile in tmp_path.
"""
from contextlib import contextmanager
from collections import Counter
from datetime import datetime, timezone
from html.parser import HTMLParser
import ast
import json
import os
from pathlib import Path
import re
import shutil
import socket
import subprocess
import threading
import time
import urllib.error
import urllib.request

import pytest
import yaml

import cockpit_erzeuger as ce
from start_hilfe import verborgen_kwargs
from _ort_hilfe import wurzeln as _ort_wurzeln  # noqa: E402

_REL_VORHABEN = _ort_wurzeln.REL_VORHABEN

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="Startet Glance und Edge sowie den Node-CDP-Leser für den echten Seiten-Test; Attrappen prüfen weder Glance-Rendering noch Browser-Verhalten.",
    zustaendig="Ticket #2818 / SYS-COCKPIT-01",
)

ROOT = Path(__file__).resolve().parents[1]
# Papier-Basis (Bestands-Tests): KS_PAPIER_ROOT bzw. Arbeitsbaum, nicht der Code-Ort.
PAPIER = Path(_ort_wurzeln.papier_basis())
VORLAGE = ROOT / "tools/cockpit"
CONFIG = VORLAGE / "glance.yml"
JS = VORLAGE / "assets/cockpit.js"
# V2: großzügiges Test-/Prozessbudget wie Quellgrenze, kein Produkt-Limit.
BUDGET = ce.ZEITGRENZE_S
# V2: 120 s auch für lokale Inhalts-Abrufe unter Testlast. Die 10 s von
# P-Bindung gelten ausschließlich der separaten LAN-Probe, nicht diesem Test.
HTTP_ZEIT = BUDGET
# E18 (Hans' Wort 2026-12-01, Übergabe #3119) und E20 (Mini #2799, Hans-Wort 2026-12-04): Teile nach dem abgenommenen Entwurf; der Entwurf (55 Teile,
# ENTWURF_W1_runde5_b.html) ist ein festes Papier und bleibt unverändert.
NACH_ENTWURF = ("ro_herz", "te_mut")
IDS = (
    "w_kpi h_kpi wv_kpi hp_kpi w_tab hg_tab hz_halt hz_alter hz_prot wv_tab wv_art",
    "ht_tafel", "ro_tab ro_faelle ro_meld ro_herz", "mo_kenn mo_matrix mo_prog mo_konto mo_kz",
    "gl_tab gl_zahlen gl_aus", "te_quar te_ci te_mut", "to_summe to_tag to_archiv to_top to_nl",
    "sy_tacho sy_top5 sy_kenn sy_dienste", "ho_kenn ho_tab ho_ev sk_tab",
    "ti_zahlen ti_zuletzt ti_marken ti_notw", "vg_liste vg_ideen",
    "le_tacho le_kenn le_dienste le_tor lf0 lf1 lf2 lf3 lf4 lf5 lf_weg",
)


def config_lesen():
    return yaml.safe_load(CONFIG.read_text(encoding="utf-8").replace("@@PORT@@", "8081"))


def teile(config):
    return config["pages"][0]["columns"][0]["widgets"]


def entwurf_teile():
    """Abgenommene Kennungen/Titel/Typen unmittelbar aus dem HTML, keine Kopie."""
    text = (PAPIER / (_REL_VORHABEN + "/bau-system/2799-sys-cockpit-01/ENTWURF_W1_runde5_b.html")).read_text(encoding="utf-8")
    result = {}
    for html in re.findall(r'<(?:section|div)\b[^>]*\bdata-id="[^"]+".*?(?=<(?:section|div)\b[^>]*\bdata-id=|<div id="modale">)', text, re.S):
        ident = re.search(r'data-id="([^"]+)"', html)[1]
        titel = re.search(r'<h2[^>]*>(.*?)</h2>', html, re.S)
        if titel is None:
            titel = re.search(r'<div class="lab">(.*?)</div>', html, re.S)
        assert titel, ident
        result[ident] = {"titel": re.sub(r'<[^>]+>', '', titel[1]), "html": html}
    assert len(result) == 55
    return result


def test_konfiguration_12_bereiche_55_teile_und_zweite_seite():
    cfg = config_lesen()
    assert [p["slug"] for p in cfg["pages"]] == ["uebersicht", "mein-dashboard"]
    widgets = teile(cfg)
    assert len(widgets) == 57
    assert len({w["options"]["teil"] for w in widgets}) == 57
    for nr, erwartete in enumerate(IDS, 1):
        assert [w["options"]["teil"] for w in widgets if w["options"]["bereich"] == nr] == erwartete.split()
    assert cfg["pages"][1]["columns"][0]["widgets"] == widgets
    assert cfg["server"]["host"] == "127.0.0.1"
    assert "auth" not in cfg
    assert cfg["document"]["head"] == '<script src="/assets/cockpit.js" defer></script>\n'
    assert cfg["theme"]["custom-css-file"] == "/assets/cockpit.css"
    assert cfg["theme"]["disable-picker"] is True


# Unabhängiger Feldvertrag einschließlich additiver Entwurf-Größen.
# Abgeleitete Auswertungen und ausdrückliche Quellenlücken folgen darunter.
ERWARTETE_FELDER = {
    "w_kpi": "daten.anzahl daten.aelteste_tage",
    "h_kpi": "daten.handgriffe.#",
    "wv_kpi": "daten.faellig daten.laengste_ueberfaelligkeit_tage daten.stichtag daten.gesamt daten.messweg_fehlt",
    "hp_kpi": "daten.protokolle.#",
    "w_tab": "nr titel frage stand_notiz marken alter_tage",
    "hg_tab": "nr text warum_nur_hans alter_tage befehl",
    "hz_halt": "daten.protokolle halt",
    "hz_alter": "[daten.protokolle,daten.handgriffe]|@flatten alter_tage",
    "hz_prot": "nr halt stellung alter_tage frage wahl rueckholweg",
    "wv_tab": "id review tage_ueber ausloeser quelle datei zeile daten.gesamt daten.parks_nach_quelle daten.quellen_gelesen",
    "wv_art": "daten.nach_quelle.bauplan daten.nach_quelle.ticket daten.nach_quelle.register daten.messweg_fehlt daten.nach_art daten.gesamt",
    "ht_tafel": "",
    "ro_tab": "routine status letzter_lauf eingeschraenkt art exit",
    "ro_faelle": "daten.faelle routine",
    "ro_meld": "daten.gesamt_ampel daten.handlungsbedarf daten.ausgeblieben daten.verspaetet daten.laeuft daten.offen_chats daten.faelle",
    "ro_herz": "",
    "te_mut": "",
    "mo_kenn": "daten.basismodelle daten.abrufnamen daten.mit_freigabe daten.bauer_kandidaten daten.pruefer_kandidaten",
    "mo_matrix": "modell hersteller staerke rollen",
    "mo_prog": "daten.je_programm daten.abrufnamen", "mo_konto": "daten.je_zugang", "mo_kz": "",
    "gl_tab": "welle ticket stand juengster_start text quittungen",
    "gl_zahlen": "daten.worktrees daten.quittungen",
    "gl_aus": "daten.laeufe stand",
    "te_quar": "daten.datei_zeilen daten.test_zeilen daten.liste_geaendert",
    "te_ci": "daten.zaehlung daten.letzter_aussagekraeftiger daten.laeufe",
    "to_summe": "", "to_tag": "", "to_archiv": "", "to_top": "", "to_nl": "",
    "sy_tacho": "daten.cpu_prozent daten.speicher_commit_prozent daten.cpu_ohne_zuordnung_prozent daten.ruhe_cpu_24h_prozent",
    "sy_top5": "daten.top_cpu daten.top_ram",
    "sy_kenn": "daten.zeit_ueber_90_24h_prozent daten.ruhe_cpu_24h_prozent daten.zeit_ueber_90_7t_prozent daten.freier_ram_gb daten.wartende_starts daten.laufwerke",
    "sy_dienste": "name lage info daten.prometheus_serien daten.prometheus_jobs",
    "ho_kenn": "daten.hook_eintraege daten.huellen",
    "ho_tab": "ereignis ausloeser huelle zweck",
    "ho_ev": "daten.hooks ereignis",
    "sk_tab": "name zweck daten.skripte_gesamt daten.python_dateien daten.eintraege_gesamt daten.hook_dateien",
    "ti_zahlen": "daten.offen daten.wartend daten.laeuft daten.geparkt",
    "ti_zuletzt": "daten.zuletzt nr titel marken zuletzt_aktiv url text kommentare id zeit autor",
    "ti_marken": "daten.marken_zaehlung",
    "ti_notw": "daten.marken_zaehlung",
    "vg_liste": "daten.worker_vorschlaege daten.faellige_wiedervorlagen daten.geparkte_tickets daten.aufraeum_faelle daten.alte_handgriffe daten.hinweise",
    "vg_ideen": "daten.ideen_offen daten.hinweise daten.ideen daten.aelteste_idee_tage",
    "le_tacho": "daten.cpu_prozent daten.zeit_ueber_90_24h_prozent",
    "le_kenn": "daten.freier_ram_gb daten.wartende_starts daten.aeltester_wartender_s daten.stelle daten.testlaeufe_aktiv",
    "le_dienste": "dienst oben", "le_tor": "",
    "lf0": "", "lf1": "", "lf2": "", "lf3": "", "lf4": "", "lf5": "", "lf_weg": "",
}


@pytest.mark.parametrize("kennung", [i for gruppe in IDS for i in gruppe.split()])
def test_feldvertrag_je_kennung(kennung):
    assert set(ERWARTETE_FELDER) == {i for gruppe in IDS for i in gruppe.split()}
    w = next(w for w in teile(config_lesen()) if w["options"]["teil"] == kennung)
    o = w["options"]
    felder = {f["pfad"] for f in o["felder"]}
    felder.update(f["pfad"] for f in o["zusatz"])
    if "details" in o:
        felder.update(f["pfad"] for f in o["details"])
    if o["art"] == "gruppen":
        felder.update((o["reihe"], o["gruppe"]))
    elif o["art"] == "quarantaene":
        felder.update(g["pfad"] for g in o["gruppen"])
        felder.add("daten.liste_geaendert")
        assert '.JSON.String "daten.liste_geaendert"' in w["template"]
    elif o["art"] == "tickets":
        felder.update(ERWARTETE_FELDER[kennung].split())
        for feld in felder:
            assert f'"{feld}"' in w["template"], (kennung, feld)
    elif o["art"] == "einordnung":
        felder.add("daten.marken_zaehlung")
        assert 'daten.marken_zaehlung|@values' in w["template"]
    if kennung == "sk_tab":
        felder.add("daten.skripte_gesamt")
        assert '.JSON.Int "daten.skripte_gesamt"' in w["template"]
    assert felder == set(ERWARTETE_FELDER[kennung].split()), kennung


def test_z5_nur_get_und_kein_browser_schreibweg():
    for pfad in VORLAGE.rglob("*"):
        # §8 P-Z5(a): Browser-/Konfiguration, nicht Python-Messskripte.
        if pfad.is_file() and pfad.suffix in ('.js', '.css', '.yml', '.yaml', '.html'):
            text = pfad.read_text(encoding="utf-8")
            assert not re.search(r"fetch\s*\(|XMLHttpRequest|sendBeacon|<form\b|\bmethod\s*:", text, re.I), pfad
    for w in teile(config_lesen()):
        assert w["type"] == "custom-api"
        assert w["cache"] == "1s"  # V8
        assert not {"method", "body", "subrequests"}.intersection(w)
        if w["options"]["art"] != "hinweis":
            assert re.fullmatch(r"http://127\.0\.0\.1:8081/assets/daten/[a-z_]+\.json", w["url"])
        elif w["options"]["teil"] == "ht_tafel":
            assert w["url"] == "http://127.0.0.1:8081/assets/daten/halte.json"
        else:
            assert "url" not in w


def test_halte_grundstellung_gegen_bestandskonstanten(monkeypatch):
    """Konstanten lesen ohne Import-/Netz-Nebenwirkungen des Bestandsskripts."""
    baum = ast.parse((ROOT / "scripts/halte_tafel.py").read_text(encoding="utf-8"))
    namen = {"SCHLUESSEL", "FESTE_SCHLUESSEL", "GRUND_STELLUNG"}
    konstanten = {node.targets[0].id: ast.literal_eval(node.value)
                 for node in baum.body if isinstance(node, ast.Assign)
                 and isinstance(node.targets[0], ast.Name) and node.targets[0].id in namen}
    import cockpit_quellen as cq
    monkeypatch.setattr(cq, "aufruf", lambda args: "Offen in der Abhak-Ansicht: 0\n")
    assert cq.halte()["grundstellung"] == {
        "schalter": list(konstanten["SCHLUESSEL"]),
        "fest_an": list(konstanten["FESTE_SCHLUESSEL"]),
        "stellung": konstanten["GRUND_STELLUNG"],
    }
    template = teile(config_lesen())[0]["template"]
    assert '.JSON.Array "daten.grundstellung.fest_an"' in template
    assert "kontowechsel" not in template


def test_z5_python_ohne_system_schreibaufrufe():
    """P-Z5(b): Aufrufmuster separat vom Browser prüfen, keine Wortverbote."""
    muster = (
        r"\bgh[\s\"',]+issue[\s\"',]+(?:comment|edit|close|create|label)\b",
        r"\bgh[\s\"',]+api[^\n]*(?:-X|--method)[\s\"',]+(?:POST|PUT|PATCH|DELETE)\b",
        r"(?:urlopen|Request|requests\.(?:post|put|patch|delete))\([^\n]*(?:data\s*=|method\s*=\s*['\"](?:POST|PUT|PATCH|DELETE))",
    )
    for name in ("cockpit_erzeuger.py", "cockpit_quellen.py"):
        text = (ROOT / "scripts" / name).read_text(encoding="utf-8")
        for pattern in muster:
            assert not re.search(pattern, text, re.I), (name, pattern)


def test_probe_kopiert_echte_seite_port_und_assets_isoliert(tmp_path):
    ce.vorlagen_kopieren(tmp_path, VORLAGE, 8081)
    text = (tmp_path / "glance/glance.yml").read_text(encoding="utf-8")
    assert "@@" not in text and "8080" not in text
    cfg = yaml.safe_load(text)
    assert cfg["server"]["port"] == 8081
    assert cfg["server"]["assets-path"] == (tmp_path / "assets").resolve().as_posix()
    for name in ("cockpit.js", "cockpit.css"):
        assert (tmp_path / "assets" / name).read_bytes() == (VORLAGE / "assets" / name).read_bytes()


def test_alle_13_quellen_und_hinweise_sind_abgedeckt():
    widgets = teile(config_lesen())
    quellen = {Path(w["url"]).stem for w in widgets if "url" in w}
    assert quellen == set(ce.QUELLEN)
    hints = {w["options"]["teil"] for w in widgets if w["options"]["art"] == "hinweis"}
    assert hints == set("ht_tafel mo_kz to_summe to_tag to_archiv to_top to_nl le_tor lf0 lf1 lf2 lf3 lf4 lf5 lf_weg".split())
    template = widgets[0]["template"]
    assert 'data-erzeugt="{{ $zeit }}"' in template
    assert 'eq $zeit ""' in template and "noch keine Daten" in template
    assert 'data-kid="{{ .String "id" }}"' in template
    assert 'data-zeit="{{ .String "zeit" }}"' in template
    assert 'sortByTime "zeit" "RFC3339" "desc"' in template
    assert "kommentare_eingeschraenkt" in template and "kommentare_hinweis" in template
    assert "daten.nicht_lesbar" in template


def test_wiedervorlagen_herkunft_hat_quelle_und_alle_schemafelder():
    """Audit Runde 1: wv_art muss echte Herkunftszahlen statt Hinweis rendern.

    Abhängigkeiten: glance.yml -> YAML-Merges -> custom-api-Template -> §4
    wiedervorlagen.nach_quelle/messweg_fehlt. Produktdateien bleiben unverändert.
    """
    for page in config_lesen()["pages"]:
        widget = next(w for w in page["columns"][0]["widgets"]
                      if w["options"]["teil"] == "wv_art")
        assert widget["url"] == "http://127.0.0.1:8081/assets/daten/wiedervorlagen.json"
        assert widget["options"]["art"] == "werte"
        assert [f["pfad"] for f in widget["options"]["felder"]] == [
            "daten.nach_quelle.bauplan", "daten.nach_quelle.ticket",
            "daten.nach_quelle.register", "daten.messweg_fehlt",
        ]


def test_seitenstruktur_ist_auch_ohne_quelltemplates_vollstaendig():
    """§5-Strukturvertrag ist kein Erfolgszähler der externen Glance-Abrufe."""
    js = JS.read_text(encoding="utf-8")
    katalog = re.search(r"const TEILE = \[(.*?)\];", js, re.S)
    assert katalog
    assert re.findall(r"'([^']+)'", katalog[1]) == list(IDS)
    # allgemein: kein fester Vergleich der Teile-Zahl im Skript, bei jeder Teile-Zahl
    assert not re.search(r"widgets\.length\s*[!=]==?\s*\d", js)


class Seite(HTMLParser):
    def __init__(self, text):
        super().__init__()
        self.teile, self.fenster, self.kommentare = [], [], []
        self.feed(text)

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "section" and "data-id" in a:
            self.teile.append(a)
        if "mdl" in a.get("class", "").split():
            self.fenster.append(a["id"])
        if "data-kid" in a:
            self.kommentare.append((a["data-kid"], a["data-zeit"]))


def schema_probe(schema):
    """Gültige Attrappen aus dem bereits vorhandenen §4-Schema, keine Fach-Defaults."""
    if isinstance(schema, tuple):
        return schema_probe(schema[0])
    if isinstance(schema, dict):
        return {} if str in schema else {k: schema_probe(v) for k, v in schema.items()}
    if isinstance(schema, list):
        return [schema_probe(schema[0])]
    if schema == ce.ISO:
        return "2026-11-29T12:00:00+01:00"
    if schema == ce.TAG:
        return "2026-11-29"
    if schema is int:
        return 1
    if schema is float:
        return 1.0
    if schema is bool:
        return False
    if schema is str:
        return "Probe <script>alert('kein HTML')</script> & Zeichen"
    return schema


def probedaten():
    daten = {q: schema_probe(ce.SCHEMATA[q]) for q in ce.QUELLEN}
    daten["halte"]["offen_gesamt"] = 2
    daten["halte"]["nicht_lesbar"] = []
    daten["wiedervorlagen"]["nach_quelle"] = {"bauplan": 1, "ticket": 0, "register": 0}
    daten["wiedervorlagen"]["nach_art"] = {"review_faellig": 1, "messweg_fehlt": 1,
        "review_fehlt": 0, "review_unlesbar": 0, "ausloeser_fehlt": 0,
        "messweg_unlesbar": 0, "messweg_ungemessen": 0}
    daten["tests_ci"]["zaehlung"] = {"success": 1, "failure": 0, "skipped": 0, "sonstige": 0}
    daten["routinen"]["gesamt_ampel"] = "rot"
    daten["mutation_trend"]["ziele"][0]["aelter"] = 0  # E20: Zeilenzahlen müssen zueinander passen
    daten["modelle"]["je_programm"] = {"opencode": 12, "claude": 3}
    daten["modelle"]["je_zugang"] = {"Konto A": 4, "Konto B": 7}
    daten["tickets"]["marken_zaehlung"] = {"notwendigkeit:muss": 9, "notwendigkeit:soll": 4,
        "dringlichkeit:d1": 2, "dringlichkeit:d2": 6, "laeuft": 99}
    daten["routinen"]["faelle"] *= 2
    for fall in daten["routinen"]["faelle"]:
        fall["text"] = "Vollständiger Falltext <script>kein HTML</script> · konkrete Handlung"
        fall["seit"] = "2026-11-20T12:00:00+00:00"
    daten["vergessen"]["ideen"] = [{"nr": 7, "titel": "Idee Probe", "angelegt": "2026-11-19T12:00:00+00:00",
        "alter_tage": 10, "url": "https://github.com/Hans-Henschel/kalter-stern/issues/7"}]
    daten["hooks_skripte"]["hooks"] *= 2
    daten["graph"]["laeufe"] *= 2
    daten["system"]["cpu_prozent"] = None
    daten["system"]["speicher_commit_prozent"] = 25.891403802137713
    daten["system"]["top_cpu"] = [{"gruppe": f"CPU-{i}", "kerne": 7 - i + 0.7493490046306583}
                                  for i in range(7)]
    daten["system"]["top_ram"] = [{"gruppe": f"RAM-{i}", "gb": 7 - i + 0.7493490046306583}
                                  for i in range(7)]
    daten["system"]["dienste"] = [{"name": "Grafana", "lage": "oben", "info": "Probe"}]
    daten["leistung"]["ziele"] = [{"dienst": "Prometheus", "oben": True}]
    # E18: gesunde Herzschlag-Probe (schema_probe liefert 1 für jede Zahl, das wäre „wartend seit 12 h“ = rot).
    daten["herzschlag"]["wartende"] = {"anzahl": 0, "gekuerzt": False, "aeltester_s": None, "ab_hinweis": 0}
    t = daten["tickets"]["zuletzt"][0]
    t["nr"] = 2818
    t["url"] = "https://github.com/Hans-Henschel/kalter-stern/issues/2818"
    for row in (daten["wartende"]["eintraege"][0], daten["halte"]["handgriffe"][0], daten["halte"]["protokolle"][0]):
        row["nr"], row["url"] = t["nr"], t["url"]
    daten["halte"]["handgriffe"][0]["alter_tage"] = 9
    daten["halte"]["protokolle"][0]["alter_tage"] = 3
    t["kommentare"] = [{"id": "K" + str(i), "zeit": f"2026-11-29T12:0{i}:00+01:00",
                        "autor": "Probe", "text": "Kommentar " + str(i)} for i in (1, 3, 2)]
    for q, obj in daten.items():
        ce.schema_pruefen(q, obj)
    return daten


def fensterzahl(daten):
    # P-145: Datenzeilen plus sechs feste Langfuse-Fenster, keine feste 145er-Kappe.
    listen = [("routinen", "routinen"), ("graph", "laeufe"),
        ("tests_quarantaene", "datei_zeilen"), ("tests_quarantaene", "test_zeilen"),
        ("wiedervorlagen", "eintraege"), ("modelle", "matrix"),
        ("hooks_skripte", "hooks"), ("halte", "handgriffe"), ("halte", "protokolle"),
        ("tickets", "zuletzt")]
    return 6 + sum(len(daten[q][feld]) for q, feld in listen)


def warte_auf(fn, meldung):
    ende = time.monotonic() + BUDGET
    zuletzt = None
    while time.monotonic() < ende:
        try:
            wert = fn()
            if wert:
                return wert
        except (OSError, urllib.error.URLError, json.JSONDecodeError) as exc:
            zuletzt = str(exc)
        threading.Event().wait(0.05)  # H2: Zustands-Polling, keine Synchronisationswartezeit.
    pytest.fail(f"{meldung}: {zuletzt}")


def http(url):
    with urllib.request.urlopen(url, timeout=HTTP_ZEIT) as antwort:
        assert antwort.status == 200
        return antwort.read().decode("utf-8")


@contextmanager
def glance_starten(ziel, mit_daten, *, port=None):
    exe = os.environ.get("KS_COCKPIT_GLANCE_EXE")
    if not exe:
        pytest.skip("bewusst: Echter Glance-Lauf nur mit ausdrücklich benanntem KS_COCKPIT_GLANCE_EXE (Prüfrechner ohne Glance)")
    # V7/V9: automatischer Test erhält freien Loopback-Port; Hand-Probe benutzt 8081.
    if port is None:
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            port = s.getsockname()[1]
    ce.vorlagen_kopieren(ziel, VORLAGE, port)
    if mit_daten:
        daten = probedaten()
        zeit = datetime.now(timezone.utc).isoformat()
        for q, obj in daten.items():
            ce.json_schreiben(ziel / "assets/daten" / (q + ".json"), {"schema": 1, "quelle": q,
                "erzeugt_um": zeit, "versuch_um": zeit, "zustand": "ok", "fehler": None,
                "dauer_s": 0.1, "daten": obj})
        ce.json_schreiben(ziel / "assets/daten/index.json", {"schema": 1,
            "sammler_lauf_um": zeit, "quellen": list(daten), "dauer_s": 1.0})
    with (ziel / "glance.log").open("w", encoding="utf-8") as log:
        p = subprocess.Popen([exe, "--config", str(ziel / "glance/glance.yml")],
            stdin=subprocess.DEVNULL, stdout=log, stderr=log, cwd=ziel, **verborgen_kwargs())
        try:
            url = f"http://127.0.0.1:{port}"
            def bereit():
                if p.poll() is not None:
                    pytest.fail((ziel / "glance.log").read_text(encoding="utf-8"))
                return http(url + "/")
            warte_auf(bereit, "Glance startet nicht")
            yield url, ziel
        finally:
            if p.poll() is None:
                p.terminate()
            p.wait(timeout=BUDGET)


@pytest.fixture(scope="module")
def glance(tmp_path_factory):
    with glance_starten(tmp_path_factory.mktemp("cockpit-seite"), True) as instanz:
        yield instanz


def test_echte_glance_templates_escape_kommentare_und_fenster(glance):
    url, _ = glance
    content = http(url + "/api/pages/uebersicht/content/")
    seite = Seite(content)
    assert len(seite.teile) == 57
    assert "alert('kein HTML')" not in content  # HTML-Entitäten, nie ein ausführbares Script.
    assert "&lt;script&gt;" in content
    assert "Quelle liefert dazu nichts" in content
    assert "error parsing" not in content.lower() and "template:" not in content.lower()
    assert len(seite.fenster) == fensterzahl(probedaten())
    assert len(set(seite.fenster)) == fensterzahl(probedaten())
    assert [k for k, _ in seite.kommentare] == ["K3", "K2", "K1"]
    assert "m-t2818" in seite.fenster
    for t in seite.teile:
        if t["data-quelle"]:
            assert "data-erzeugt" in t
        else:
            assert "data-erzeugt" not in t


def kachel_html(content, ident):
    return next(t for t in re.findall(r"<section\b.*?</section>", content, re.S)
                 if f'data-id="{ident}"' in t)


def test_audit_fest_an_exakt_und_quarantaene_hinweis_gerendert(glance, monkeypatch):
    """Echter Konsument: keine Teilzeichenketten-Zusicherung für Fest an."""
    from html import unescape
    import cockpit_quellen as cq
    url, ziel = glance
    pfade = [ziel / "assets/daten/halte.json", ziel / "assets/daten/tests_quarantaene.json"]
    originale = {p: p.read_text(encoding="utf-8") for p in pfade}
    monkeypatch.setattr(cq, "aufruf", lambda args: "Offen in der Abhak-Ansicht: 0\n")
    daten = cq.halte()
    erwartet = "Fest an: " + ", ".join(daten["grundstellung"]["fest_an"])
    try:
        halte = json.loads(originale[pfade[0]])
        halte["daten"].update(daten)
        ce.json_schreiben(pfade[0], halte)
        quar = json.loads(originale[pfade[1]])
        quar.update(defekte_anzahl=2, defekte_zeilen=[3, 7],
                    hinweise=["Quarantäne Zeile 3: kaputt", "Quarantäne Zeile 7: doppelt"])
        ce.json_schreiben(pfade[1], quar)

        def aktuell():
            content = http(url + "/api/pages/uebersicht/content/")
            fest = re.search(r'<span class="ks-fest-an">(.*?)</span>', kachel_html(content, "ht_tafel"), re.S)
            q = kachel_html(content, "te_quar")
            return (fest is not None and unescape(fest[1]) == erwartet
                    and "2 defekte Zeilen" in q and all(h in q for h in quar["hinweise"]))

        from _warten import warte_bis
        # V2/V8: bis zum großzügigen Quellbudget auf den 1-s-Cache warten.
        warte_bis(aktuell, deckel_s=BUDGET, meldung="Halte-Liste oder Quarantäne-Hinweise nicht übernommen")
        assert aktuell()
    finally:
        for p, text in originale.items():
            ce.atomar(p, text)


@pytest.mark.parametrize("listenstand", ["2026-10-22T12:00:00+00:00", None])
def test_audit_messgroesse_listenstand_und_links_echt(glance, tmp_path, listenstand):
    """Unterscheidbare Werte: der falsche Speicher-Tacho kann nicht grün werden.

    V8: 1 s Widget-Cache, Quelle W2-Messung; zustandsabhängig bis V2=120 s
    pollen, damit alle betroffenen Kacheln frisch sind, nie starr schlafen.
    """
    from html import unescape
    url, ziel = glance
    originale = {}
    try:
        for quelle in ("system", "tests_quarantaene", "hooks_skripte"):
            pfad = ziel / "assets/daten" / (quelle + ".json")
            originale[pfad] = pfad.read_text(encoding="utf-8")
            huelle = json.loads(originale[pfad])
            if quelle == "system":
                huelle["daten"].update(cpu_prozent=12.34,
                    speicher_commit_prozent=98.76, zeit_ueber_90_24h_prozent=6.78)
            elif quelle == "tests_quarantaene":
                huelle["daten"]["liste_geaendert"] = listenstand
            else:
                huelle["daten"]["skripte_gesamt"] = 432
            ce.json_schreiben(pfad, huelle)

        def uebernommen():
            text = http(url + "/api/pages/uebersicht/content/")
            le = kachel_html(text, "le_tacho")
            sy = kachel_html(text, "sy_tacho")
            quar = kachel_html(text, "te_quar")
            stand_ok = ('datetime="' + listenstand + '"' in unescape(quar)
                        if listenstand is not None else
                        'Stand der Liste: Quelle liefert dazu nichts' in quar)
            return text if all((">6.78</b>" in le, ">12.34</b>" in le,
                ">98.76</b>" in sy, 'class="ks-skripte-gesamt">432<' in text,
                stand_ok)) else None
        content = warte_auf(uebernommen, "Audit-Feldprobe nicht vollständig übernommen (V8)")
        for slug in ("uebersicht", "mein-dashboard"):
            html = http(url + f"/api/pages/{slug}/content/")
            le = kachel_html(html, "le_tacho")
            assert ">6.78</b>" in le and ">98.76</b>" not in le
            assert "Zeit über 90 % CPU, Anteil in 24 h" in unescape(le)
            quar = kachel_html(html, "te_quar")
            assert ('data-listenstand=' in quar) is (listenstand is not None)
            assert ('class="ks-listenalter"' in quar) is (listenstand is not None)
            assert 'class="ks-alter"' in quar  # Sammler-Alter weiterhin separat.
            for uid in ("ks-last-tor", "ks-langfuse-laeufe"):
                assert f'href="http://localhost:3000/d/{uid}"' in kachel_html(html, "sy_dienste")
            for ziel_link in ("http://localhost:3000", "http://localhost:3100",
                "https://github.com/Hans-Henschel/kalter-stern/actions/workflows/ks-tests-pc.yml",
                "https://github.com/Hans-Henschel/kalter-stern/issues/2618"):
                assert f'href="{ziel_link}"' in kachel_html(html, "sy_dienste")
            assert 'actions/workflows/ks-tests-pc.yml' in kachel_html(html, "te_ci")
            assert 'issues/2618' in kachel_html(html, "vg_ideen")
            for uid in ("ks-last-tor", "ks-langfuse-laeufe"):
                assert f'href="http://localhost:3000/d/{uid}"' in kachel_html(html, "lf_weg")
        assert "Dateien in Quarantäne: 1 · Einzeltests: 1" in content
        probe = CDP_PROBE.split("await send('Page.navigate'", 1)[0] + r"""
for(const slug of ['uebersicht','mein-dashboard']){
  await send('Page.navigate',{url:url+'/'+slug});
  await wait(`document.querySelectorAll('${slug==='uebersicht'?'.ber':'.chip'}').length===${slug==='uebersicht'?12:57}`);
  if(slug==='mein-dashboard')await ev(`document.querySelector('.chip[data-id="te_quar"]').click()`);
  const sel=slug==='uebersicht'?'#p-te_quar':'#dgrid [data-id="te_quar"]';
  if(__HAT_STAND__){
    assert.equal(await ev(`(()=>{const n=document.querySelector('${sel}');const stand=n.querySelector('[data-listenstand]');return n.querySelector('.ks-listenalter').textContent==='Alter '+Math.floor(Math.max(0,__clock-Date.parse(stand.dataset.listenstand))/86400000)+' Tage';})()`),true);
    // V15: Liste altert weiter, auch während ein Fenster offen ist.
    await ev(`document.querySelectorAll('.ber').forEach(n=>n.open=true);document.querySelector('a[href="#m-q-datei-0"]').click();__clock+=86400000;__timers[60000]();`);
    assert.equal(await ev(`(()=>{const n=document.querySelector('${sel}');return n.querySelector('.ks-listenalter').textContent==='Alter '+Math.floor(Math.max(0,__clock-Date.parse(n.querySelector('[data-listenstand]').dataset.listenstand))/86400000)+' Tage';})()`),true);
  }else{
    assert.equal(await ev(`document.querySelector('${sel} [data-listenstand],${sel} .ks-listenalter')===null`),true);
    assert.equal(await ev(`document.querySelector('${sel}').textContent.includes('Stand der Liste: Quelle liefert dazu nichts')`),true);
  }
}
assert.deepEqual(errors,[]);
console.log(JSON.stringify({listenstand:__HAT_STAND__,seiten:2,fehler:errors}));
await cmd('Target.closeTarget',{targetId});await cmd('Browser.close');ws.close();
"""
        browser_pruefen(glance, tmp_path, probe.replace("__HAT_STAND__", json.dumps(listenstand is not None)))
    finally:
        for pfad, original in originale.items():
            ce.atomar(pfad, original)
        warte_auf(lambda: all(
            ">98.76</b>" not in kachel_html(http(url + "/api/pages/uebersicht/content/"), ident)
            and ">6.78</b>" not in kachel_html(http(url + "/api/pages/uebersicht/content/"), ident)
            for ident in ("sy_tacho", "le_tacho")), "Audit-Messquelle nicht wiederhergestellt")


@pytest.mark.parametrize("laufzeit", ["2026-10-22T12:00:00+00:00", None])
def test_ci_laufalter_vorlage_und_browser_wachsen_ohne_netz(glance, tmp_path, laufzeit):
    """E80/V12: Laufalter ist nicht das frische Sammler-Alter (V19)."""
    from html import unescape
    url, ziel = glance
    pfad = ziel / "assets/daten/tests_ci.json"
    original = pfad.read_text(encoding="utf-8")
    huelle = json.loads(original)
    lauf = {"zeit": laufzeit, "titel": "Alter-Probe", "ergebnis": "success",
            "url": "https://example.test/run/alter"}
    huelle["daten"]["letzter_aussagekraeftiger"] = lauf if laufzeit else None
    try:
        ce.json_schreiben(pfad, huelle)
        def uebernommen():
            html = unescape(kachel_html(http(url + "/api/pages/uebersicht/content/"), "te_ci"))
            return ('data-laufzeit="' + laufzeit + '"' in html if laufzeit else
                    'Noch kein aussagekräftiger Lauf' in html)
        warte_auf(uebernommen, "CI-Laufzeit nicht übernommen")
        for slug in ("uebersicht", "mein-dashboard"):
            html = unescape(kachel_html(http(url + f"/api/pages/{slug}/content/"), "te_ci"))
            assert ('data-laufzeit=' in html) is (laufzeit is not None)
            assert 'class="ks-alter"' in html  # V19 weiterhin nur Sammler-Alter.
        probe = CDP_PROBE.split("await send('Page.navigate'", 1)[0] + r"""
for(const slug of ['uebersicht','mein-dashboard']){
  await send('Page.navigate',{url:url+'/'+slug});
  await wait(`document.querySelectorAll('${slug==='uebersicht'?'.ber':'.chip'}').length===${slug==='uebersicht'?12:57}`);
  if(slug==='mein-dashboard')await ev(`document.querySelector('.chip[data-id="te_ci"]').click()`);
  const sel=slug==='uebersicht'?'#p-te_ci':'#dgrid [data-id="te_ci"]';
  if(__HAT_LAUF__){
    // V19: ganze Minuten, Stunden ab 60 min; gezielte Uhr statt Echtzeit-Warten.
    await ev(`__clock=Date.parse(__LAUFZEIT__)+59*60000;__timers[60000]();`);
    assert.equal(await ev(`document.querySelector('${sel} .ks-laufalter').textContent`),'vor 59 min');
    assert.equal(await ev(`document.querySelector('${sel} .ks-alter').textContent`),'vor 0 min');
    // V15: derselbe Uhr-Takt während eines offenen Fensters, kein Reload.
    const origin=await ev('performance.timeOrigin');
    await ev(`document.querySelectorAll('.ber').forEach(n=>n.open=true);document.querySelector('a[href="#m-t2818"]').click();__clock+=2*60000;__timers[60000]();`);
    assert.equal(await ev(`document.querySelector('${sel} .ks-laufalter').textContent`),'vor 1 h 1 min');
    assert.equal(await ev('performance.timeOrigin'),origin);
  }else{
    assert.equal(await ev(`document.querySelector('${sel} [data-laufzeit]')===null`),true);
    assert.equal(await ev(`document.querySelector('${sel}').textContent.includes('Noch kein aussagekräftiger Lauf')`),true);
  }
}
assert.deepEqual(errors,[]);
console.log(JSON.stringify({laufalter:__HAT_LAUF__,seiten:2,fehler:errors}));
await cmd('Target.closeTarget',{targetId});await cmd('Browser.close');ws.close();
"""
        browser_pruefen(glance, tmp_path, probe.replace("__HAT_LAUF__", json.dumps(laufzeit is not None)).replace(
            "__LAUFZEIT__", json.dumps(laufzeit)))
    finally:
        ce.atomar(pfad, original)
        warte_auf(lambda: "Alter-Probe" not in kachel_html(http(
            url + "/api/pages/uebersicht/content/"), "te_ci"), "CI-Lauf nicht wiederhergestellt")


def test_echte_auswertungen_listen_und_ticket_links(glance):
    """Keine Wiederholung des Template-Ausdrucks: unabhängige Fachzählung."""
    url, _ = glance
    daten = probedaten()
    content = http(url + "/api/pages/uebersicht/content/")
    for ident, zeilen, feld in (
        ("hz_halt", daten["halte"]["protokolle"], "halt"),
        ("hz_alter", daten["halte"]["protokolle"] + daten["halte"]["handgriffe"], "alter_tage"),
        ("ro_faelle", daten["routinen"]["faelle"], "routine"),
        ("gl_aus", daten["graph"]["laeufe"], "stand"),
        ("ho_ev", daten["hooks_skripte"]["hooks"], "ereignis"),
    ):
        html = kachel_html(content, ident)
        erwartet = Counter(str(z[feld]) for z in zeilen)
        if ident == "hz_halt":
            erwartet["Handgriffe"] = len(daten["halte"]["handgriffe"])
        from html import unescape
        erhalten = {unescape(k): int(v) for k, v in re.findall(r'<tr><td>(.*?)</td><td class="num">(\d+)</td></tr>', html)}
        assert erhalten == erwartet, ident
    for ident in ("w_tab", "hg_tab", "hz_prot", "ti_zuletzt"):
        html = kachel_html(content, ident)
        assert 'href="#m-t2818"' in html, ident
        assert 'href="https://github.com/Hans-Henschel/kalter-stern/issues/2818"' in html, ident
    for ident in ("te_ci", "ro_meld", "sy_top5", "mo_prog", "mo_konto", "ti_marken", "vg_liste", "mo_matrix", "ti_zuletzt"):
        html = kachel_html(content, ident)
        text = re.sub(r'<[^>]+>', '', html)
        assert not re.search(r'\{\s*["&]|\[\s*["&{]', text), (ident, text)
    assert '<a href=' in kachel_html(content, "te_ci")
    notw = kachel_html(content, "ti_notw")
    assert "notwendigkeit:muss" in notw and "dringlichkeit:d2" in notw
    assert "laeuft" not in notw and '>99<' not in notw
    assert 'data-quelle="modelle"' in kachel_html(content, "mo_konto")
    assert "Quelle fehlt" in kachel_html(content, "mo_kz")
    # Audit-Randbefunde: lesbare Zahlen, Top-5 je Liste und älteste Gruppe zuerst.
    assert '>25.89</b>' in kachel_html(content, "sy_tacho")
    top = kachel_html(content, "sy_top5")
    assert len(re.findall(r'<li>', top)) == 10
    assert "CPU-4: 3.75 Kerne" in top and "RAM-4: 3.75 GB" in top
    assert "CPU-5" not in top and "RAM-5" not in top
    assert '25.891403802137713' not in kachel_html(content, "sy_tacho").split('<meter')[0]
    alter = kachel_html(content, "hz_alter")
    assert alter.index('<td>9</td>') < alter.index('<td>3</td>')
    assert 'Alter in Tagen' in kachel_html(content, "hz_prot")
    for ident, titel in (("wv_tab", "Quelle"), ("gl_tab", "Quittungen"),
                         ("ro_tab", "Exit-Code")):
        assert f'<h4>{titel}</h4>' in kachel_html(content, ident)
    # Modelle/Hooks: alle im §4-Schema vorhandenen Zeilenfelder stehen bereits
    # im Fenster; keine erfundene Vertiefung ohne zusätzliche Quelle.
    for ident, keys in (("mo_matrix", ce.SCHEMATA["modelle"]["matrix"][0]),
                        ("ho_tab", ce.SCHEMATA["hooks_skripte"]["hooks"][0])):
        widget = next(w for w in teile(config_lesen()) if w["options"]["teil"] == ident)
        assert {f["pfad"] for f in widget["options"]["felder"]} == set(keys)


def test_echte_glance_wiedervorlagen_herkunft_zeigt_quellzahlen(glance):
    """Echter Glance-Aufruf belegt Auflösung und Darstellung, nicht nur YAML."""
    url, ziel = glance
    huelle = json.loads((ziel / "assets/daten/wiedervorlagen.json").read_text(encoding="utf-8"))
    daten = huelle["daten"]
    erwartet = [daten["nach_quelle"][k] for k in ("bauplan", "ticket", "register")]
    erwartet.append(daten["messweg_fehlt"])
    for slug in ("uebersicht", "mein-dashboard"):
        content = http(url + f"/api/pages/{slug}/content/")
        kachel = next(t for t in re.findall(r"<section\b.*?</section>", content, re.S)
                      if 'data-id="wv_art"' in t)
        assert 'data-quelle="wiedervorlagen"' in kachel
        assert Seite(kachel).teile[0]["data-erzeugt"] == huelle["erzeugt_um"]
        assert 'class="ks-alter"' in kachel
        assert [int(n) for n in re.findall(r'<b class="num">(\d+)</b>', kachel)] == erwartet
        assert "noch keine Daten" not in kachel
        assert "Quelle fehlt" not in kachel


@pytest.fixture
def glance_herz(glance):
    """Die gemeinsame Glance-Instanz; herzschlag.json wird nach jedem Fall wieder gesund hergestellt."""
    pfad = glance[1] / "assets/daten/herzschlag.json"
    original = pfad.read_text(encoding="utf-8")
    yield glance
    pfad.write_text(original, encoding="utf-8")
    # Glance hält Widgets 1 s im Zwischenspeicher: erst weiterlaufen, wenn die gesunde Hülle ausgeliefert wird
    # (sonst hängt das Ergebnis des Folgetests von der Reihenfolge ab).
    marke = 'data-erzeugt="%s"' % json.loads(original)["erzeugt_um"].replace("+", "&#43;")
    warte_auf(lambda: marke in kachel_html(http(glance[0] + "/api/pages/uebersicht/content/"), "ro_herz"),
              "Glance liefert die gesunde herzschlag.json nach dem Fall nicht wieder aus")


def herz_daten(**aenderungen):
    """Gesunde Herzschlag-Daten in der Form des Schemas `herzschlag` (Plan E18, Abschnitt 4)."""
    jetzt = datetime.now(timezone.utc)
    daten = {
        "runner": [{"name": "ks-herzschlag", "status": "online", "busy": False}],
        "wartende": {"anzahl": 0, "gekuerzt": False, "aeltester_s": None, "ab_hinweis": 0},
        "empfang": {"geprueft": 5, "angekommen": 5, "gelesen": 5, "nicht_zugestellt_im_postfach": [],
            "offen_jung": 0, "ungelesen": 0, "nicht_im_postfach": 0, "an_lauf_adressiert": 0,
            "nicht_pruefbar": {"anzahl": 0, "grund": None},
            "nicht_zugestellt": {"anzahl": 0, "arten": {}, "juengstes_ticket": None},
            "vormerkung_gescheitert_3h": 0, "ohne_sitzung_3h": 0},
        "protokoll": {"vorhanden": True, "pfad": "C:/Probe/herzschlag.jsonl", "zeilen": 120, "unlesbar": 0,
            "endzeile_unvollstaendig_seit_s": None, "letzter_eintrag": jetzt.isoformat(),
            "letzte_zustellung": {"zeit": jetzt.isoformat(), "ticket": "2818", "verzug_s": 12.3},
            "zaehlung_24h": {"gesendet": 10, "eigen": 4, "gefiltert": 3, "keine_sitzung": 2,
                "unzugestellt": 0, "fehler": 0, "sonstige": 0}, "verspaetet_24h": 1},
    }
    for pfad, wert in aenderungen.items():
        ziel = daten
        *kopf, letzt = pfad.split("__")
        for k in kopf:
            ziel = ziel[k]
        ziel[letzt] = wert
    ce.schema_pruefen("herzschlag", daten)
    return daten


def herz_kachel(glance, daten, *, zustand="ok", fehler=None, alter_min=0):
    """Schreibt eine echte Hülle `herzschlag.json`, wartet auf die Übernahme durch Glance, liefert die Kachel."""
    url, ziel = glance
    zeit = datetime.fromtimestamp(datetime.now(timezone.utc).timestamp() - alter_min * 60, timezone.utc).isoformat()
    ce.json_schreiben(ziel / "assets/daten/herzschlag.json", {"schema": 1, "quelle": "herzschlag",
        "erzeugt_um": zeit, "versuch_um": zeit, "zustand": zustand, "fehler": fehler, "dauer_s": 0.1, "daten": daten})
    def uebernommen():
        content = http(url + "/api/pages/uebersicht/content/")
        kachel = kachel_html(content, "ro_herz")
        return kachel if f'data-erzeugt="{zeit.replace("+", "&#43;")}"' in kachel else None  # Glance schreibt + als &#43;
    return warte_auf(uebernommen, "Glance übernimmt herzschlag.json nicht")


def herz_text(kachel):
    from html import unescape
    return " ".join(unescape(re.sub(r"<[^>]+>", " ", kachel)).split())


def herz_rot_zeilen(kachel):
    """Texte aller Zeilen in der Ausfall-Farbe (Klasse ks-fehler)."""
    from html import unescape
    return [" ".join(unescape(re.sub(r"<[^>]+>", " ", m)).split())
            for m in re.findall(r'<(?:p|li)\b[^>]*class="ks-fehler"[^>]*>(.*?)</(?:p|li)>', kachel, re.S)]


def test_ro_herz_kachel_stand_in_bereich_3_mit_eigener_quelle():
    widgets = {w["options"]["teil"]: w for w in teile(config_lesen())}
    w = widgets["ro_herz"]
    assert w["url"] == "http://127.0.0.1:8081/assets/daten/herzschlag.json"
    assert w["options"]["bereich"] == 3 and w["options"]["titel"] == "Herzschlag"
    assert w["options"]["art"] == "werte"
    assert "herzschlag" in ce.QUELLEN and "herzschlag" in ce.SCHEMATA
    template = w["template"]
    # Rot über dasselbe Attribut wie sy_dienste/le_dienste (glance.yml data-dienst-ausfall).
    assert '(eq $id "ro_herz")' in template and "data-dienst-ausfall" in template
    for pfad in ("daten.runner", "daten.wartende.gekuerzt", "daten.wartende.ab_hinweis",
                 "daten.protokoll.vorhanden", "daten.protokoll.unlesbar",
                 "daten.protokoll.endzeile_unvollstaendig_seit_s", "daten.empfang.geprueft",
                 "daten.empfang.nicht_zugestellt.anzahl"):
        assert f'"{pfad}' in template, pfad


def test_ro_herz_schema_nimmt_gesunde_und_protokoll_fehlt_form_an_und_weist_fehlformen_ab():
    herz_daten()
    herz_daten(protokoll__vorhanden=False, protokoll__zeilen=None, protokoll__unlesbar=None,
               protokoll__letzter_eintrag=None, protokoll__letzte_zustellung=None,
               protokoll__zaehlung_24h=None, protokoll__verspaetet_24h=None, empfang=None)
    with pytest.raises(ValueError):
        herz_daten(runner=[{"name": "x", "status": "kaputt", "busy": False}])
    with pytest.raises(ValueError):
        herz_daten(wartende__gekuerzt="ja")
    with pytest.raises(ValueError):
        herz_daten(protokoll__unlesbar="1")


def test_ro_herz_gesund_zeigt_alle_bloecke_und_ist_nicht_rot(glance_herz):
    kachel = herz_kachel(glance_herz, herz_daten())
    text = herz_text(kachel)
    assert 'data-dienst-ausfall="false"' in kachel and 'data-quelle="herzschlag"' in kachel
    for erwartet in ("ks-herzschlag: online, frei", "keine wartenden", "Zeilen: 120", "letzter Eintrag:",
                     "letzter Versand:", "Ticket #2818", "Verzug 12.3 s", "10 versendet", "4 eigen",
                     "3 gefiltert", "2 ohne Sitzung", "davon verspätet: 1", "angekommen 5 von 5 · gelesen 5"):
        assert erwartet in text, (erwartet, text)
    assert herz_rot_zeilen(kachel) == []
    assert kachel.count('class="ks-laufalter"') == 2
    assert 'href="https://github.com/Hans-Henschel/kalter-stern/actions/workflows/ks-herzschlag.yml"' in kachel


@pytest.mark.parametrize("name,aenderung,rot,erwartet", [
    ("kein_runner", {"runner": []}, True, "Runner ks-herzschlag nicht registriert"),
    ("offline", {"runner": [{"name": "r1", "status": "offline", "busy": False}]}, True, "r1: offline"),
    ("unbekannt", {"runner": [{"name": "r1", "status": "unbekannt", "busy": False}]}, True, "r1: unbekannt"),
    ("gemischt", {"runner": [{"name": "r1", "status": "online", "busy": True},
                             {"name": "r2", "status": "offline", "busy": False}]}, True, "r2: offline"),
    ("gekuerzt_junger_aeltester", {"wartende": {"anzahl": 100, "gekuerzt": True, "aeltester_s": 60.0, "ab_hinweis": 0}},
     True, "mindestens 100 wartend, gekürzt · ältester gelesener: 0.0 h"),
    ("gekuerzt_alter_aeltester", {"wartende": {"anzahl": 100, "gekuerzt": True, "aeltester_s": 13 * 3600.0, "ab_hinweis": 1}},
     True, "ältester gelesener: 13.0 h"),
    ("ab_12_h", {"wartende": {"anzahl": 2, "gekuerzt": False, "aeltester_s": 12 * 3600 + 60.0, "ab_hinweis": 1}},
     True, "1 wartend seit 12 h oder länger"),
    ("elf_h_neunundfuenfzig", {"wartende": {"anzahl": 2, "gekuerzt": False, "aeltester_s": 11 * 3600 + 3540.0, "ab_hinweis": 0}},
     False, "2 wartend · ältester 12.0 h"),
    ("neunundneunzig_junge", {"wartende": {"anzahl": 99, "gekuerzt": False, "aeltester_s": 60.0, "ab_hinweis": 0}},
     False, "99 wartend · ältester 0.0 h"),
])
def test_ro_herz_kachel_farbe_nach_runner_und_warteschlange(glance_herz, name, aenderung, rot, erwartet):
    kachel = herz_kachel(glance_herz, herz_daten(**aenderung))
    assert f'data-dienst-ausfall="{str(rot).lower()}"' in kachel, name
    assert erwartet in herz_text(kachel), (name, herz_text(kachel))


def test_ro_herz_alter_des_letzten_eintrags_ohne_schwelle(glance_herz):
    """Ein Eintrag von 30 h bei online-Runner färbt nichts (Plan E18 (c), Färbung)."""
    alt = (datetime.now(timezone.utc).timestamp() - 30 * 3600)
    iso = datetime.fromtimestamp(alt, timezone.utc).isoformat()
    kachel = herz_kachel(glance_herz, herz_daten(protokoll__letzter_eintrag=iso,
                                            protokoll__letzte_zustellung={"zeit": iso, "ticket": "9", "verzug_s": None}))
    assert 'data-dienst-ausfall="false"' in kachel and herz_rot_zeilen(kachel) == []
    assert f'data-laufzeit="{iso.replace("+", "&#43;")}"' in kachel and "Verzug" not in herz_text(kachel)


def test_ro_herz_protokoll_fehlt_zeigt_runner_weiter_und_laesst_protokollwerte_weg(glance_herz):
    kachel = herz_kachel(glance_herz, herz_daten(
        protokoll__vorhanden=False, protokoll__zeilen=None, protokoll__unlesbar=None,
        protokoll__letzter_eintrag=None, protokoll__letzte_zustellung=None, protokoll__zaehlung_24h=None,
        protokoll__verspaetet_24h=None, empfang=None))
    text = herz_text(kachel)
    assert herz_rot_zeilen(kachel) == ["Protokoll fehlt (C:/Probe/herzschlag.jsonl)"]
    assert "ks-herzschlag: online" in text and "keine wartenden" in text
    for weg in ("Zeilen:", "letzter Versand", "versendet", "noch keine Zeilen", "Empfang", "unlesbar"):
        assert weg not in text, weg
    assert 'data-zustand="ok"' in kachel and "Quelle ausgefallen" not in text


def test_ro_herz_vorhandene_leere_datei_sagt_noch_keine_zeilen_nicht_fehlt(glance_herz):
    kachel = herz_kachel(glance_herz, herz_daten(
        protokoll__zeilen=0, protokoll__letzter_eintrag=None, protokoll__letzte_zustellung=None,
        protokoll__zaehlung_24h={"gesendet": 0, "eigen": 0, "gefiltert": 0, "keine_sitzung": 0,
                                 "unzugestellt": 0, "fehler": 0, "sonstige": 0}, protokoll__verspaetet_24h=0,
        empfang__geprueft=0, empfang__angekommen=0, empfang__gelesen=0))
    text = herz_text(kachel)
    assert "noch keine Zeilen" in text and "Protokoll fehlt" not in text
    assert herz_rot_zeilen(kachel) == []
    assert "keine Zustellung in 24 h – Empfang nicht geprüft" in text


def test_ro_herz_unlesbare_zeilen_und_liegengebliebene_endzeile_sind_rot_beim_namen(glance_herz):
    kachel = herz_kachel(glance_herz, herz_daten(protokoll__unlesbar=2, protokoll__endzeile_unvollstaendig_seit_s=300.0))
    assert herz_rot_zeilen(kachel) == ["unlesbare Protokollzeilen: 2",
                                       "letzte Protokollzeile unvollständig seit 5.0 min – nicht prüfbar"]
    # Die übrigen Zahlen bleiben gültig und sichtbar.
    assert "Zeilen: 120" in herz_text(kachel) and "angekommen 5 von 5" in herz_text(kachel)
    assert 'data-dienst-ausfall="false"' in kachel and 'data-zustand="ok"' in kachel


@pytest.mark.parametrize("name,aenderung,rot_zeilen,grau_oder_neutral", [
    ("angekommen", {}, [], "angekommen 5 von 5"),
    ("nicht_im_postfach", {"empfang__geprueft": 5, "empfang__angekommen": 4, "empfang__gelesen": 4,
                           "empfang__nicht_im_postfach": 1}, [], "nicht prüfbar (nicht im Postfach): 1"),
    ("an_lauf_adressiert", {"empfang__angekommen": 4, "empfang__gelesen": 4, "empfang__an_lauf_adressiert": 1},
     [], "nicht prüfbar (an Lauf adressiert): 1"),
    ("ungelesen", {"empfang__gelesen": 4, "empfang__ungelesen": 1}, [], "zugestellt, ungelesen: 1"),
    ("noch_offen", {"empfang__angekommen": 4, "empfang__gelesen": 4, "empfang__offen_jung": 1}, [], "noch offen: 1"),
    ("im_postfach_nicht_zugestellt", {"empfang__angekommen": 4, "empfang__gelesen": 4,
        "empfang__nicht_zugestellt_im_postfach": [{"ticket": "77", "kommentar_id": "555"}]},
     ["im Postfach, nicht zugestellt: #77 (Kommentar 555)"], "angekommen 4 von 5"),
    ("keine_zustellung", {"empfang__geprueft": 0, "empfang__angekommen": 0, "empfang__gelesen": 0}, [],
     "keine Zustellung in 24 h – Empfang nicht geprüft"),
    ("orca_fehlt", {"empfang__geprueft": 0, "empfang__angekommen": 0, "empfang__gelesen": 0,
                    "empfang__nicht_pruefbar": {"anzahl": 5, "grund": "orca scheitert: FileNotFoundError"}}, [],
     "Empfang nicht prüfbar: orca scheitert: FileNotFoundError"),
    ("nicht_zugestellt_unzugestellt", {"empfang__nicht_zugestellt": {"anzahl": 1, "arten": {"unzugestellt": 1},
        "juengstes_ticket": "123"}}, ["nicht zugestellt: 1 (unzugestellt) · jüngstes Ticket #123"], "angekommen 5 von 5"),
    ("nicht_zugestellt_fehler", {"empfang__nicht_zugestellt": {"anzahl": 1, "arten": {"fehler": 1},
        "juengstes_ticket": "124"}}, ["nicht zugestellt: 1 (fehler) · jüngstes Ticket #124"], "angekommen 5 von 5"),
    ("ohne_sitzung_neutral", {"empfang__ohne_sitzung_3h": 1}, [], "ohne Sitzung: 1 (3 h)"),
    ("vormerkung_neutral", {"empfang__vormerkung_gescheitert_3h": 1}, [], "Vormerkung gescheitert: 1 (3 h)"),
])
def test_ro_herz_empfang_faelle_rot_nur_bei_belegter_nichtzustellung(glance_herz, name, aenderung, rot_zeilen, grau_oder_neutral):
    kachel = herz_kachel(glance_herz, herz_daten(**aenderung))
    assert herz_rot_zeilen(kachel) == rot_zeilen, (name, herz_rot_zeilen(kachel))
    assert grau_oder_neutral in herz_text(kachel), (name, herz_text(kachel))


def test_ro_herz_protokoll_nur_aus_beschaedigten_zeilen_ist_rot_mit_zaehler_nicht_nur_noch_keine_zeilen(glance_herz):
    kachel = herz_kachel(glance_herz, herz_daten(
        protokoll__zeilen=0, protokoll__unlesbar=3, protokoll__letzter_eintrag=None, protokoll__letzte_zustellung=None,
        protokoll__zaehlung_24h={"gesendet": 0, "eigen": 0, "gefiltert": 0, "keine_sitzung": 0,
                                 "unzugestellt": 0, "fehler": 0, "sonstige": 0}, protokoll__verspaetet_24h=0,
        empfang__geprueft=0, empfang__angekommen=0, empfang__gelesen=0))
    assert herz_rot_zeilen(kachel) == ["unlesbare Protokollzeilen: 3"]
    assert "keine lesbaren Zeilen" in herz_text(kachel) and "noch keine Zeilen" not in herz_text(kachel)


def test_ro_herz_protokoll_nur_mit_alter_unvollstaendiger_endzeile_ist_rot_sichtbar(glance_herz):
    kachel = herz_kachel(glance_herz, herz_daten(
        protokoll__zeilen=0, protokoll__unlesbar=0, protokoll__endzeile_unvollstaendig_seit_s=600.0,
        protokoll__letzter_eintrag=None, protokoll__letzte_zustellung=None,
        protokoll__zaehlung_24h={"gesendet": 0, "eigen": 0, "gefiltert": 0, "keine_sitzung": 0,
                                 "unzugestellt": 0, "fehler": 0, "sonstige": 0}, protokoll__verspaetet_24h=0,
        empfang__geprueft=0, empfang__angekommen=0, empfang__gelesen=0))
    assert herz_rot_zeilen(kachel) == ["letzte Protokollzeile unvollständig seit 10.0 min – nicht prüfbar"]
    assert "noch keine Zeilen" in herz_text(kachel)


def test_ro_herz_ausgefallene_quelle_zeigt_art_text_und_letzte_gute_zahl(glance_herz):
    kachel = herz_kachel(glance_herz, herz_daten(), zustand="ausgefallen",
        fehler={"art": "exit", "text": "Exit 1: FEHLER: gh run list ohne Antwort nach 30 s", "seit": datetime.now(timezone.utc).isoformat()})
    text = herz_text(kachel)
    assert "Quelle ausgefallen: exit · Exit 1: FEHLER: gh run list ohne Antwort nach 30 s" in text
    assert "ks-herzschlag: online" in text and 'data-zustand="ausgefallen"' in kachel


def test_ro_herz_quelle_ohne_guten_lauf_zeigt_noch_keine_daten(glance_herz):
    url, ziel = glance_herz
    pfad = ziel / "assets/daten/herzschlag.json"
    zeit = datetime.now(timezone.utc).isoformat()
    ce.json_schreiben(pfad, {"schema": 1, "quelle": "herzschlag", "erzeugt_um": None, "versuch_um": zeit,
        "zustand": "ausgefallen", "fehler": {"art": "exit", "text": "Exit 1: kein gh", "seit": zeit},
        "dauer_s": 0.1, "daten": None})
    kachel = warte_auf(lambda: (k if "noch keine Daten" in (k := kachel_html(
        http(url + "/api/pages/uebersicht/content/"), "ro_herz")) else None), "Glance übernimmt den Erstausfall nicht")
    assert "Quelle ausgefallen: exit · Exit 1: kein gh" in herz_text(kachel)
    assert "ks-herzschlag" not in herz_text(kachel) and "data-erzeugt" not in kachel


# ---------------------------------------------------------------- E20: Kachel `te_mut`
# Gefangener Fehler: die Kachel fehlt oder zeigt für Nicht-ok-Zeilen Nullen/Farben, ein Verlaufsfehler wird zur Zahl.

def mut_eintrag(datum="2026-12-01T00:00:00Z", status="ok", quote_text="50.00 %", delta_text="–", dauer=60.0, commit="aaaaaaaaaa"):
    ok = status == "ok"
    return {"datum": datum, "commit": commit, "status": status, "mutanten": 100 if ok else None,
            "getoetet": 50 if ok else None, "ueberlebt": 50 if ok else None, "zeitueberschreitung": 0 if ok else None,
            "fehler": 0 if ok else None, "quote_text": quote_text if ok else "–", "delta_text": delta_text, "dauer_s": dauer}


def mut_daten(ziele=None, **aenderungen):
    ziele = ziele if ziele is not None else [("z1", [mut_eintrag(), mut_eintrag("2026-12-08T00:00:00Z", quote_text="55.00 %", delta_text="+5.00 pp")], 0)]
    daten = {"artefakt": {"lauf": 47633136908, "id": 15984807794, "erstellt": "2026-12-06T11:25:57Z",
                          "laeuft_ab": "2027-03-06T09:26:36Z"},
             "zeilen_gesamt": sum(len(e) + a for _, e, a in ziele),
             "juengste_zeile": max((x["datum"] for _, e, _ in ziele for x in e), default=None),
             "ziele": [{"ziel": z, "im_fenster": len(e), "aelter": a, "eintraege": e} for z, e, a in ziele]}
    daten.update(aenderungen)
    ce.schema_pruefen("mutation_trend", daten)
    return daten


@pytest.fixture
def glance_mut(glance):
    pfad = glance[1] / "assets/daten/mutation_trend.json"
    original = pfad.read_text(encoding="utf-8")
    yield glance
    pfad.write_text(original, encoding="utf-8")
    marke = 'data-erzeugt="%s"' % json.loads(original)["erzeugt_um"].replace("+", "&#43;")
    warte_auf(lambda: marke in kachel_html(http(glance[0] + "/api/pages/uebersicht/content/"), "te_mut"),
              "Glance liefert die gesunde mutation_trend.json nach dem Fall nicht wieder aus")


def mut_kachel(glance, daten, *, zustand="ok", fehler=None, alter_min=0, seite="uebersicht"):
    url, ziel = glance
    zeit = datetime.fromtimestamp(datetime.now(timezone.utc).timestamp() - alter_min * 60, timezone.utc).isoformat()
    ce.json_schreiben(ziel / "assets/daten/mutation_trend.json", {"schema": 1, "quelle": "mutation_trend",
        "erzeugt_um": zeit, "versuch_um": zeit, "zustand": zustand, "fehler": fehler, "dauer_s": 0.1, "daten": daten})

    def uebernommen():
        kachel = kachel_html(http(url + "/api/pages/%s/content/" % seite), "te_mut")
        return kachel if f'data-erzeugt="{zeit.replace("+", "&#43;")}"' in kachel else None
    return warte_auf(uebernommen, "Glance übernimmt mutation_trend.json nicht")


def mut_tabellen(kachel):
    """{ziel: ([Zeilen als Zelltexte], [Zeilen-Klassen])} aus dem HTML der Kachel."""
    from html import unescape
    erg = {}
    for ziel, tabelle in re.findall(r"<h3>(.*?)</h3>\s*<table.*?<tbody>(.*?)</tbody>", kachel, re.S):
        zeilen = re.findall(r"<tr([^>]*)>(.*?)</tr>", tabelle, re.S)
        erg[unescape(ziel)] = ([[" ".join(unescape(re.sub(r"<[^>]+>", " ", c)).split()) for c in re.findall(r"<td[^>]*>(.*?)</td>", z, re.S)] for _, z in zeilen],
                               [a for a, _ in zeilen])
    return erg


def test_te_mut_kachel_stand_in_bereich_6_hinter_te_ci_mit_eigener_quelle():
    widgets = teile(config_lesen())
    w = {x["options"]["teil"]: x for x in widgets}["te_mut"]
    assert w["url"] == "http://127.0.0.1:8081/assets/daten/mutation_trend.json"
    assert w["options"]["bereich"] == 6 and w["options"]["titel"] == "Mutations-Trend" and w["options"]["art"] == "werte"
    ids6 = [x["options"]["teil"] for x in widgets if x["options"]["bereich"] == 6]
    assert ids6.index("te_mut") == ids6.index("te_ci") + 1
    assert "mutation_trend" in ce.QUELLEN and "mutation_trend" in ce.SCHEMATA
    assert 'eq $id "te_mut"' in w["template"]


def test_te_mut_schema_nimmt_gesunde_und_leere_form_an_und_weist_fehlformen_ab():
    mut_daten()
    mut_daten(ziele=[], zeilen_gesamt=0, juengste_zeile=None)
    with pytest.raises(ValueError):
        mut_daten(zeilen_gesamt=7)
    with pytest.raises(ValueError):
        mut_daten(ziele=[("z", [mut_eintrag(status="neu")], 0)])
    with pytest.raises(ValueError):
        mut_daten(ziele=[("z", [mut_eintrag(datum="gestern")], 0)])
    nicht_ok = mut_eintrag(status="kein_bericht")
    nicht_ok["mutanten"] = 0
    with pytest.raises(ValueError):
        mut_daten(ziele=[("z", [nicht_ok], 0)])


def test_te_mut_gesund_zeigt_kopf_tabelle_je_ziel_text_fuer_text_und_ist_nicht_rot(glance_mut):
    kachel = mut_kachel(glance_mut, mut_daten(ziele=[
        ("a_ziel", [mut_eintrag(), mut_eintrag("2026-12-08T00:00:00Z", quote_text="55.00 %", delta_text="+5.00 pp", dauer=3968.4)], 3),
        ("b_ziel", [mut_eintrag("2026-12-03T00:00:00Z", dauer=None)], 0)]))
    text = herz_text(kachel)
    assert 'data-quelle="mutation_trend"' in kachel and 'data-zustand="ok"' in kachel and "ks-fehler" not in kachel
    assert "Artefakt vom 2026-12-06T11:25:57Z, läuft ab am 2027-03-06T09:26:36Z" in text
    assert "Jüngste Verlaufszeile 2026-12-08T00:00:00Z" in text
    assert 'data-listenstand="2026-12-08T00:00:00Z"' in kachel and 'class="ks-listenalter"' in kachel
    for kopf in ("Datum", "Commit", "Status", "Mutanten", "getötet", "überlebt", "Zeitüberschreitung", "Fehler", "Quote",
                 "Δ Quote zum Vorlauf", "Dauer (s)"):
        assert kopf in text, kopf
    t = mut_tabellen(kachel)
    assert list(t) == ["a_ziel", "b_ziel"]
    assert t["a_ziel"][0] == [["2026-12-01T00:00:00Z", "aaaaaaaaaa", "ok", "100", "50", "50", "0", "0", "50.00 %", "–", "60"],
                              ["2026-12-08T00:00:00Z", "aaaaaaaaaa", "ok", "100", "50", "50", "0", "0", "55.00 %", "+5.00 pp", "3968"]]
    assert t["b_ziel"][0][0][-1] == "–"  # Dauer null
    assert "3 ältere Einträge im Verlauf, hier nicht gezeigt." in text
    assert "Kein Tor, kein Zielwert" in text
    assert 'href="https://github.com/Hans-Henschel/kalter-stern/actions/workflows/ks-mutation-trend.yml"' in kachel
    assert 'data-dienst-ausfall="true"' not in kachel


def test_te_mut_nicht_ok_zeilen_sind_grau_mit_strich_nie_null_zweites_ziel_unberuehrt(glance_mut):
    status = ("kein_bericht", "unlesbar", "budget_gesperrt", "job_ausgefallen")
    zeilen = [mut_eintrag("2026-11-0%dT00:00:00Z" % (i + 1), s, dauer=None) for i, s in enumerate(status)]
    kachel = mut_kachel(glance_mut, mut_daten(ziele=[("a", [mut_eintrag("2026-10-01T00:00:00Z")] + zeilen, 0),
                                                   ("b", [mut_eintrag("2026-11-09T00:00:00Z")], 0)]))
    t = mut_tabellen(kachel)
    for s, zeile, klasse in zip(status, t["a"][0][1:], t["a"][1][1:]):
        assert zeile[2] == s and zeile[3:10] == ["–"] * 7 and zeile[10] == "–", zeile
        assert klasse.strip() == 'class="nolese-zeile"'
    assert not re.search(r"(?<![\d.])0(\.00)? %", herz_text(kachel))
    assert "nolese" not in t["a"][1][0] and "nolese" not in t["b"][1][0] and t["b"][0][0][8] == "50.00 %"
    assert herz_rot_zeilen(kachel) == [] and 'class="ks-rot' not in kachel


def test_te_mut_leerer_verlauf_ist_grau_ohne_ausfall_und_kopf_sagt_noch_keine_verlaufszeile(glance_mut):
    kachel = mut_kachel(glance_mut, mut_daten(ziele=[], zeilen_gesamt=0, juengste_zeile=None))
    text = herz_text(kachel)
    assert "Verlauf leer" in text and "noch keine Verlaufszeile" in text and "Quelle ausgefallen" not in text
    assert "data-listenstand" not in kachel and "Alter" not in text and herz_rot_zeilen(kachel) == []
    assert 'class="nolese"' in kachel


def test_te_mut_ausgefallene_quelle_zeigt_art_text_und_letzte_gute_zahl_nur_eigene_kachel(glance_mut):
    kachel = mut_kachel(glance_mut, mut_daten(), zustand="ausgefallen",
        fehler={"art": "exit", "text": "Exit 1: FEHLER: Liste unvollständig: total_count 5, geliefert 2", "seit": datetime.now(timezone.utc).isoformat()})
    text = herz_text(kachel)
    assert "Quelle ausgefallen: exit · Exit 1: FEHLER: Liste unvollständig: total_count 5, geliefert 2" in text
    assert "55.00 %" in text and 'data-zustand="ausgefallen"' in kachel
    url = glance_mut[0]
    assert 'data-zustand="ok"' in kachel_html(http(url + "/api/pages/uebersicht/content/"), "te_ci")


def test_te_mut_quelle_ohne_guten_lauf_zeigt_noch_keine_daten_ohne_zahl(glance_mut):
    url, ziel = glance_mut
    zeit = datetime.now(timezone.utc).isoformat()
    ce.json_schreiben(ziel / "assets/daten/mutation_trend.json", {"schema": 1, "quelle": "mutation_trend", "erzeugt_um": None,
        "versuch_um": zeit, "zustand": "ausgefallen", "fehler": {"art": "exit", "text": "Exit 1: kein Artefakt mutation-trend vorhanden", "seit": zeit},
        "dauer_s": 0.1, "daten": None})
    kachel = warte_auf(lambda: (k if "noch keine Daten" in (k := kachel_html(
        http(url + "/api/pages/uebersicht/content/"), "te_mut")) else None), "Glance übernimmt den Erstausfall nicht")
    assert "Quelle ausgefallen: exit · Exit 1: kein Artefakt mutation-trend vorhanden" in herz_text(kachel)
    assert "%" not in herz_text(kachel) and "data-erzeugt" not in kachel


def test_te_mut_hat_keine_schwelle_und_keine_faerbung_nach_quote_oder_alter_im_baustein():
    w = {x["options"]["teil"]: x for x in teile(config_lesen())}["te_mut"]
    t = w["template"]
    baustein = t[t.index('eq $id "te_mut"', t.index("te_ci")):] if t.count('eq $id "te_mut"') else ""
    baustein = baustein.split('{{/* E18')[0]
    assert baustein and "ks-fehler" not in baustein and "ks-rot" not in baustein and "ks-alt" not in baustein
    assert not re.search(r"\b(gt|lt|ge|le)\b[^}]*(quote|alter|delta|tage)", baustein, re.I)
    assert not re.search(r"\(\s*(gt|lt|ge|le)\s+\(\.JSON\.(Int|Float)", baustein)


def test_te_mut_graue_zeile_hat_eine_eigene_klasse_ohne_flex_und_bleibt_im_tabellenraster_im_browser(glance_mut, tmp_path):
    """Audit R3: `nolese` setzt display:flex (cockpit.css) und bricht ein <tr>; die graue Tabellenzeile trägt nur eine Farbe."""
    css = (VORLAGE / "assets/cockpit.css").read_text(encoding="utf-8")
    regel = re.search(r"\.nolese-zeile\s*\{([^}]*)\}", css)
    assert regel and "display" not in regel[1] and "color" in regel[1]
    mut_kachel(glance_mut, mut_daten(ziele=[("z", [mut_eintrag("2026-12-01T00:00:00Z"), mut_eintrag("2026-12-02T00:00:00Z", "kein_bericht", dauer=None),
                                                  mut_eintrag("2026-12-03T00:00:00Z", "job_ausgefallen", dauer=None)], 0)]))
    probe = CDP_PROBE.split("await send('Page.navigate'", 1)[0] + r"""
await send('Page.navigate',{url:url+'/uebersicht'});
await wait(`document.querySelectorAll('.ber').length===12`);
await wait(`document.querySelectorAll('#p-te_mut tbody tr').length===3`);
const zeilen=await ev(`[...document.querySelectorAll('#p-te_mut tbody tr')].map(r=>({klasse:r.className,anzeige:getComputedStyle(r).display,zellen:r.children.length,
  zellAnzeige:getComputedStyle(r.children[0]).display,breite:Math.round(r.getBoundingClientRect().width)}))`);
const kopf=await ev(`getComputedStyle(document.querySelector('#p-te_mut thead tr')).display`);
assert.equal(kopf,'table-row');
for(const z of zeilen){assert.equal(z.anzeige,'table-row');assert.equal(z.zellen,11);assert.equal(z.zellAnzeige,'table-cell');}
assert.deepEqual(zeilen.map(z=>z.klasse),['','nolese-zeile','nolese-zeile']);
assert.equal(new Set(zeilen.map(z=>z.breite)).size,1);
assert.deepEqual(errors,[]);
console.log(JSON.stringify({zeilen,fehler:errors}));
await cmd('Target.closeTarget',{targetId});await cmd('Browser.close');ws.close();
"""
    browser_pruefen(glance_mut, tmp_path, probe)


@pytest.mark.parametrize("name,stunden,tage", [("vor_23h50", 23 + 50 / 60, 0), ("vor_24h10", 24 + 10 / 60, 1), ("vor_72h", 72, 3)])
def test_te_mut_alter_volle_tage_an_der_tagesgrenze_im_browser(glance_mut, tmp_path, name, stunden, tage):
    """Alter N Tage = ⌊(jetzt − jüngstes datum) ÷ 1 Tag⌋ (V19); echte Browser-Uhr, nur ein Zeitstempel verschoben."""
    jetzt = datetime.now(timezone.utc)
    datum = datetime.fromtimestamp(jetzt.timestamp() - stunden * 3600, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    mut_kachel(glance_mut, mut_daten(ziele=[("z", [mut_eintrag(datum)], 0)]))
    probe = CDP_PROBE.split("await send('Page.navigate'", 1)[0] + r"""
await send('Page.navigate',{url:url+'/uebersicht'});
await wait(`document.querySelectorAll('.ber').length===12`);
await wait(`document.querySelector('#p-te_mut .ks-listenalter')!==null&&document.querySelector('#p-te_mut .ks-listenalter').textContent!==''`);
const text=await ev(`document.querySelector('#p-te_mut .ks-listenalter').textContent`);
const roh=await ev(`document.querySelector('#p-te_mut [data-listenstand]').dataset.listenstand`);
const erwartet='Alter '+Math.floor(Math.max(0,Date.now()-Date.parse(roh))/86400000)+' Tage';
assert.equal(text,erwartet);
assert.equal(text,'Alter __TAGE__ Tage');  // genau ein Text: 10 min Abstand zur Tagesgrenze, Toleranz 120 s trennt eindeutig
assert.deepEqual(errors,[]);
console.log(JSON.stringify({alter:text,fehler:errors}));
await cmd('Target.closeTarget',{targetId});await cmd('Browser.close');ws.close();
"""
    browser_pruefen(glance_mut, tmp_path, probe.replace("__TAGE__", str(tage)))


@pytest.mark.parametrize("art,guter_lauf", [("fehlt", False), ("ungueltig", False), ("exit", True)])
def test_echter_quellausfall_bleibt_lokal_und_alter_ehrlich(glance, art, guter_lauf):
    url, ziel = glance
    pfad = ziel / "assets/daten/wartende.json"
    original = pfad.read_text(encoding="utf-8")
    vorher = {t["data-id"]: t for t in Seite(http(url + "/api/pages/uebersicht/content/")).teile}
    kaputt = json.loads(original)
    kaputt["zustand"] = "ausgefallen"
    kaputt["fehler"] = {"art": art, "text": "Probe-Ausfall-" + art, "seit": kaputt["versuch_um"]}
    if not guter_lauf:
        kaputt["daten"] = None
        kaputt["erzeugt_um"] = None
    try:
        ce.json_schreiben(pfad, kaputt)
        def neu():
            text = http(url + "/api/pages/uebersicht/content/")
            # V8: jedes Widget cached 1 s unabhängig. Bis BUDGET (V2: 120 s)
            # pollen, nicht 1 s schlafen: erst weiter, wenn ALLE Quellkacheln
            # den neuen Stand tragen; sonst ist ein Mischstand kein Testfehler.
            kacheln = [kachel_html(text, ident) for ident, t in vorher.items()
                       if t["data-quelle"] == "wartende"]
            return text if kacheln and all(
                "Probe-Ausfall-" + art in html
                and Seite(html).teile[0]["data-zustand"] == "ausgefallen"
                and ("data-erzeugt" in Seite(html).teile[0]) is guter_lauf
                for html in kacheln) else None
        content = warte_auf(neu, "Glance übernimmt geänderte Hülle nicht (V8)")
        nachher = Seite(content)
        assert len(nachher.teile) == 57
        for t in nachher.teile:
            if t["data-quelle"] == "wartende":
                assert t["data-zustand"] == "ausgefallen"
                assert ("data-erzeugt" in t) is guter_lauf
            else:
                assert t == vorher[t["data-id"]]
        for html in re.findall(r"<section\b.*?</section>", content, re.S):
            if 'data-quelle="wartende"' in html:
                assert ('class="ks-alter"' in html) is guter_lauf
                assert ("noch keine Daten" in html) is not guter_lauf
    finally:
        ce.atomar(pfad, original)
        warte_auf(lambda: "Probe-Ausfall-" not in http(url + "/api/pages/uebersicht/content/"),
                   "Wiederhergestellte Test-Hülle noch nicht sichtbar")


@pytest.mark.parametrize("inhalt,art", [(None, "fehlt"), ("kein JSON", "ungueltig")])
def test_echte_quell_datei_fehlt_oder_ist_ungueltig(glance, inhalt, art):
    """Echter HTTP-Dateipfad statt vorgefertigter Fehler-Hülle (W2 f1)."""
    url, ziel = glance
    pfad = ziel / "assets/daten/wartende.json"
    original = pfad.read_text(encoding="utf-8")
    vorher = {t["data-id"]: t for t in Seite(http(url + "/api/pages/uebersicht/content/")).teile}
    try:
        if inhalt is None:
            pfad.unlink()  # eigene nie versionierte tmp_path-Datei
        else:
            ce.atomar(pfad, inhalt)
        def neu():
            text = http(url + "/api/pages/uebersicht/content/")
            eigene = [kachel_html(text, i) for i, t in vorher.items() if t["data-quelle"] == "wartende"]
            return text if eigene and all("Quelle ausgefallen: " + art + " · HTTP" in h for h in eigene) else None
        content = warte_auf(neu, "Dateifehler nicht in allen eigenen Kacheln sichtbar (V8)")
        assert len(Seite(content).teile) == 57
        for t in Seite(content).teile:
            if vorher[t["data-id"]]["data-quelle"] == "wartende":
                assert t["data-quelle"] == "wartende"
                assert t["data-zustand"] == "ausgefallen"
                assert "data-erzeugt" not in t
                html = kachel_html(content, t["data-id"])
                assert "noch keine Daten" in html
                assert 'class="ks-alter"' not in html
            else:
                assert t == vorher[t["data-id"]]
    finally:
        ce.atomar(pfad, original)
        warte_auf(lambda: all(t["data-zustand"] == "ok" for t in
            Seite(http(url + "/api/pages/uebersicht/content/")).teile if t["data-quelle"] == "wartende"),
            "Wiederhergestellte Quelle noch nicht sichtbar (V8)")


def test_echter_kopf_ohne_index_bleibt_sichtbar(glance):
    url, ziel = glance
    pfad = ziel / "assets/daten/index.json"
    verschoben = ziel / "index-probe.json"
    pfad.rename(verschoben)
    try:
        def fehlt():
            text = http(url + "/api/pages/uebersicht/content/")
            return text if 'data-sammler=' not in text else None
        content = warte_auf(fehlt, "Fehlender Index noch nicht sichtbar")
        assert '<header class="cmd">' in content
        assert "Sammler nie gelaufen" in content
        assert len(Seite(content).teile) == 57
    finally:
        verschoben.rename(pfad)
        warte_auf(lambda: 'data-sammler=' in http(url + "/api/pages/uebersicht/content/"),
                   "Wiederhergestellter Index noch nicht sichtbar")


# V3-Testnaht: echte Browser-API, nur Uhr und Intervall-Auslösung kontrolliert.
# V1-Abweichung: Fremdprogramm-/DOM-Vertrag ist hier ausdrücklich das Prüfziel.
CDP_PROBE = r"""
const assert = require('node:assert/strict');
const [wsurl, url] = process.argv.slice(1);
const ws = new WebSocket(wsurl);
await new Promise((ok, no) => { ws.onopen=ok; ws.onerror=no; });
let seq=0; const pending=new Map(); const errors=[];
ws.onmessage = e => { const m=JSON.parse(e.data); if(m.id){const p=pending.get(m.id);pending.delete(m.id);m.error?p.no(m.error):p.ok(m.result);}
  if(m.method==='Runtime.exceptionThrown')errors.push(m.params.exceptionDetails); };
function cmd(method,params={},sessionId){return new Promise((ok,no)=>{const id=++seq;pending.set(id,{ok,no});ws.send(JSON.stringify({id,method,params,sessionId}));});}
const {targetId}=await cmd('Target.createTarget',{url:'about:blank'});
const {sessionId}=await cmd('Target.attachToTarget',{targetId,flatten:true});
function send(m,p={}){return cmd(m,p,sessionId);}
async function ev(expression){const r=await send('Runtime.evaluate',{expression,awaitPromise:true,returnByValue:true});if(r.exceptionDetails)throw Error(JSON.stringify(r.exceptionDetails));return r.result.value;}
async function wait(expression){const deadline=Date.now()+120000;while(Date.now()<deadline){try{if(await ev(expression))return;}catch(e){if(!String(e).includes('context'))throw e;}await new Promise(r=>setTimeout(r,25));}throw Error('DOM-Bedingung nicht erreicht: '+expression);}
await send('Runtime.enable');await send('Page.enable');
await send('Page.addScriptToEvaluateOnNewDocument',{source:`window.__clock=performance.timeOrigin; Date.now=()=>window.__clock;
window.__timers={};window.__timerLists={};const realInterval=window.setInterval;window.setInterval=(fn,ms,...args)=>{if(ms===60000||ms===300000){if(!window.__timerLists[ms])window.__timerLists[ms]=[];window.__timerLists[ms].push(()=>fn(...args));window.__timers[ms]=()=>window.__timerLists[ms].forEach(f=>f());return ms;}return realInterval(fn,ms,...args);};`});
await send('Page.navigate',{url:url+'/uebersicht'});
await wait(`document.querySelectorAll('.ber').length===12`);
assert.equal(await ev(`document.querySelectorAll('.teil').length`),57);
// Z5: auch Glances eigene Oberfläche prüfen, nicht nur unsere Quelldateien.
assert.equal(await ev(`document.querySelectorAll('.theme-picker,.theme-preset').length`),0);
assert.deepEqual((await send('Network.getCookies')).cookies,[]);
assert.equal(await ev(`document.querySelectorAll('.mdl').length`),__FENSTER__);
assert.equal(await ev(`document.querySelectorAll('#ks-kopfzahlen .k').length`),4);
assert.equal(await ev(`document.querySelectorAll('a[href="#m-t1"]').length`),0);
assert.match(await ev(`document.querySelector('[data-ticket-fehlt="m-t1"]').textContent`),/Ticket-Inhalt nicht im Schnappschuss/);
assert.match(await ev(`document.querySelector('#ks-ampel').textContent`),/^Gesamt-Ampel: ROT · vor /);
await send('Emulation.setDeviceMetricsOverride',{width:1400,height:700,deviceScaleFactor:1,mobile:false});
const kopfMessung=await ev(`(()=>{document.querySelectorAll('.ber').forEach(n=>n.open=true);window.scrollTo({top:3000,behavior:'instant'});const r=document.querySelector('.cmd').getBoundingClientRect();return {scroll:scrollY,top:r.top,bottom:r.bottom,hoehe:innerHeight};})()`);
assert.ok(kopfMessung.scroll>0&&kopfMessung.top>=0&&kopfMessung.bottom<=kopfMessung.hoehe,JSON.stringify(kopfMessung));
await ev(`window.scrollTo(0,0)`);
assert.equal(await ev(`(()=>{const a=document.querySelector('#ks-ampel');a.dataset.erzeugt=new Date(__clock-65*60000).toISOString();__timers[60000]();return a.classList.contains('ks-rot')&&a.querySelector('.ks-alter').textContent==='vor 1 h 5 min';})()`),true);
await ev(`document.querySelector('#ks-ampel').dataset.erzeugt=new Date(__clock).toISOString();__timers[60000]();`);
// Jedes reale Fenster: Anker-Klick, Fokus im Fenster, Esc, Fokus zurück.
assert.equal(await ev(`(()=>{document.querySelectorAll('.ber').forEach(n=>n.open=true);let count=0;
for(const m of document.querySelectorAll('.mdl')){const a=document.querySelector('a[href="#'+m.id+'"]');if(!a)throw Error('fehlender Anker '+m.id);a.focus();a.click();if(!m.classList.contains('open'))throw Error('nicht offen');if(document.activeElement!==m.querySelector('.mdl-x'))throw Error('Fokus nicht im Fenster');document.dispatchEvent(new KeyboardEvent('keydown',{key:'Escape',bubbles:true}));if(document.querySelector('.mdl.open')||document.activeElement!==a)throw Error('Esc/Fokus');count++;}return count;})()`),__FENSTER__);
assert.equal(await ev(`(()=>{const a=document.querySelector('a[href="#m-t2818"]');a.click();const pause=document.querySelector('.ks-pause').textContent;document.querySelector('#m-t2818 .mdl-bg').click();return pause;})()`),'Anzeige pausiert (Fenster offen)');
// V6/V19: genau die gealterte Kachel; Kopf liest ausschließlich index-Zeit.
assert.deepEqual(await ev(`(()=>{const n=document.querySelector('#p-w_kpi');n.dataset.erzeugt=new Date(__clock-35*60000).toISOString();__timers[60000]();return {gelb:n.classList.contains('ks-alt'),rot:n.classList.contains('ks-rot'),alter:n.querySelector('.ks-alter').textContent,anzahl:document.querySelectorAll('.teil.ks-alt').length,kopf:document.querySelector('.ks-sammler-text').textContent.includes('Daten veraltet')};})()`),{gelb:true,rot:false,alter:'vor 35 min',anzahl:1,kopf:false});
assert.equal(await ev(`(()=>{const n=document.querySelector('#p-w_kpi');n.dataset.erzeugt=new Date(__clock-65*60000).toISOString();__timers[60000]();return n.classList.contains('ks-rot')&&!document.querySelector('.ks-sammler-text').textContent.includes('Daten veraltet');})()`),true);
assert.equal(await ev(`(()=>{const n=document.querySelector('#p-w_kpi');n.dataset.erzeugt=new Date(__clock).toISOString();document.querySelector('.ks-sammler').dataset.sammler=new Date(__clock-65*60000).toISOString();__timers[60000]();return document.querySelectorAll('.teil.ks-rot,.teil.ks-alt').length===0&&document.querySelector('.ks-sammler-text').textContent.includes('Daten veraltet');})()`),true);
assert.equal(await ev(`(()=>{const n=document.querySelector('#p-w_tab');n.dataset.zustand='ausgefallen';n.dataset.erzeugt=new Date(__clock-60000).toISOString();__timers[60000]();return n.classList.contains('ks-rot')&&n.querySelector('.ks-alter').textContent==='vor 1 min'&&document.querySelectorAll('.teil.ks-rot').length===1;})()`),true);
await ev(`document.querySelector('#p-w_tab').dataset.zustand='ok';__timers[60000]();`);
// V5 c2: letzter Load <=5 min, Schließen lädt NICHT; Uhr wächst trotz offenem Fenster.
let origin=await ev('performance.timeOrigin');
await ev(`document.querySelector('a[href="#m-t2818"]').click();window.__clock=performance.timeOrigin+3*60000;__timers[60000]();__timers[300000]();`);
assert.equal(await ev('performance.timeOrigin'),origin);
assert.equal(await ev(`document.querySelectorAll('.mdl.open').length`),1);
assert.equal(await ev(`document.querySelector('#p-w_kpi .ks-alter').textContent`),'vor 3 min');
await ev(`document.querySelector('#m-t2818 .mdl-x').click()`);
assert.equal(await ev('performance.timeOrigin'),origin);
// V5 c1: kurz geöffnet, aber letzter Load >5 min: Schließen lädt sofort.
await ev(`window.__clock=performance.timeOrigin+4*60000;document.querySelector('a[href="#m-t2818"]').click();window.__clock=performance.timeOrigin+5.5*60000;document.querySelector('#m-t2818 .mdl-x').click()`);
await wait('performance.timeOrigin!=='+origin+' && document.querySelectorAll(".ber").length===12');
await send('Page.navigate',{url:url+'/mein-dashboard'});
await wait(`document.querySelectorAll('.chip').length===57`);
assert.equal(await ev(`(()=>{for(const c of document.querySelectorAll('.chip')){c.click();if(c.getAttribute('aria-pressed')!=='true'||!document.querySelector('#dgrid [data-id="'+c.dataset.id+'"]'))throw Error('Chip an');c.click();if(c.getAttribute('aria-pressed')!=='false'||document.querySelector('#dgrid [data-id="'+c.dataset.id+'"]'))throw Error('Chip aus');}return document.querySelectorAll('.chip').length;})()`),57);
await ev(`document.querySelector('.pre').click();document.querySelector('#katalog').open=false;`);
const auswahl=await ev(`localStorage.getItem('ks_w1_r5b_auswahl_v1')`);
assert.equal(await ev(`document.querySelectorAll('#dgrid .teil').length`),6);
await send('Page.reload');
await wait(`document.querySelectorAll('.chip').length===57`);
assert.equal(await ev(`localStorage.getItem('ks_w1_r5b_auswahl_v1')`),auswahl);
assert.equal(await ev(`document.querySelectorAll('#dgrid .teil').length`),6);
assert.equal(await ev(`document.querySelector('#katalog').open`),false);
origin=await ev('performance.timeOrigin');
await ev(`window.__clock=performance.timeOrigin+300001;__timers[300000]();`);
await wait('performance.timeOrigin!=='+origin+' && document.querySelectorAll(".chip").length===57');
assert.equal(await ev(`localStorage.getItem('ks_w1_r5b_auswahl_v1')`),auswahl);
assert.equal(await ev(`document.querySelectorAll('#dgrid .teil').length`),6);
assert.deepEqual(errors,[]);
console.log(JSON.stringify({bereiche:12,teile:57,fenster:__FENSTER__,chips:57,reload:'c1/c2/Intervall',auswahl:'Neuladen und Auto-Erneuern',fehler:errors}));
await cmd('Target.closeTarget',{targetId});await cmd('Browser.close');ws.close();
"""


def browser_pruefen(glance, tmp_path, probe):
    """Echte Browser-Grenze; eigener Prozess/Profil mit garantiertem Rückbau."""
    browser = os.environ.get("KS_COCKPIT_BROWSER")
    if not browser:
        pytest.skip("bewusst: Browser-Probe nur mit ausdrücklich benanntem KS_COCKPIT_BROWSER")
    node = shutil.which("node")
    assert node, "Node mit eingebautem WebSocket für CDP benötigt"
    profil = tmp_path / "browserprofil"
    with (tmp_path / "browser.log").open("w", encoding="utf-8") as log:
        p = subprocess.Popen([browser, "--headless=new", "--disable-gpu", "--no-first-run",
            "--no-default-browser-check", "--remote-debugging-port=0", f"--user-data-dir={profil}",
            "about:blank"], stdin=subprocess.DEVNULL, stdout=log, stderr=log, **verborgen_kwargs())
        try:
            active = profil / "DevToolsActivePort"
            warte_auf(lambda: active.exists() and len(active.read_text().splitlines()) >= 2,
                       "Browser-CDP startet nicht")
            port, pfad = active.read_text().splitlines()[:2]
            run = subprocess.run([node, "--input-type=module", "-e",
                probe.replace("const assert = require('node:assert/strict');", "import assert from 'node:assert/strict';").replace("__FENSTER__", str(fensterzahl(probedaten()))),
                "ws://127.0.0.1:" + port + pfad, glance[0]],
                stdin=subprocess.DEVNULL, capture_output=True, text=True, encoding="utf-8", timeout=BUDGET,
                **verborgen_kwargs())
            assert run.returncode == 0, run.stdout + run.stderr
            print(run.stdout)
        finally:
            if p.poll() is None:
                p.terminate()
            p.wait(timeout=BUDGET)


def test_echter_browser_fenster_chips_uhr_reload(glance, tmp_path):
    browser_pruefen(glance, tmp_path, CDP_PROBE)


@pytest.mark.parametrize('quellname', ['wartende', 'halte', 'wiedervorlagen', 'routinen'])
def test_echter_browser_schreibfehler_aus_index_und_erholung(glance, tmp_path, quellname):
    """V9-R1: alte ok-Hülle darf einen gesperrten Schreibweg nicht verdecken."""
    url, ziel = glance
    pfad = ziel / 'assets/daten/index.json'
    original = pfad.read_text(encoding='utf-8')
    index = json.loads(original)
    quelle = ziel / ('assets/daten/' + quellname + '.json')
    vorher = quelle.read_bytes()
    index['schreibfehler'] = {quellname: {'art': 'exit', 'text': 'Datei gesperrt',
                                         'seit': index['sammler_lauf_um']}}
    try:
        for fehler in (True, False):
            ce.json_schreiben(pfad, index if fehler else json.loads(original))
            # Beide Glance-Seiten haben eigene V8-Caches; erst deren Zustand
            # prüfen, sonst kann die zweite Seite noch den vorigen Index zeigen.
            for slug in ('uebersicht', 'mein-dashboard'):
                warte_auf(lambda: (('data-schreibquelle="' + quellname + '"') in
                    http(url + '/api/pages/' + slug + '/content/')) == fehler,
                    'Glance übernimmt Schreibfehler-Index nicht: ' + slug)
            probe = CDP_PROBE.split("await send('Page.navigate'", 1)[0] + r"""
for(const slug of ['uebersicht','mein-dashboard']){
  await send('Page.navigate',{url:url+'/'+slug});
  await wait(`document.querySelectorAll('${slug==='uebersicht'?'.ber':'.chip'}').length===${slug==='uebersicht'?12:57}`);
  if(slug==='mein-dashboard')await ev(`document.querySelector('.chip[data-id="w_kpi"]').click()`);
  for(let tick=0;tick<2;tick++){
    const zustand=await ev(`(()=>{__timers[60000]();return {
      hinweis:document.querySelector('.cmd').textContent.includes('Schreibfehler: __QUELLE__'),
      eigene:Array.from(document.querySelectorAll('.teil[data-quelle="__QUELLE__"]')).every(n=>n.classList.contains('ks-rot')),
      kopf:Array.from(document.querySelectorAll('.cmd [data-quelle="__QUELLE__"]')).map(n=>n.classList.contains('ks-rot')),
      andere:document.querySelectorAll('.teil.ks-rot:not([data-quelle="__QUELLE__"]),.teil.ks-alt,.cmd .ks-rot[data-quelle]:not([data-quelle="__QUELLE__"])').length};})()`);
    assert.equal(zustand.hinweis,__FEHLER__);
    assert.equal(zustand.eigene,__FEHLER__);
    assert.deepEqual(zustand.kopf,Array(__KOPFZAHL__).fill(__FEHLER__));
    assert.equal(zustand.andere,0);
  }
}
assert.deepEqual(errors,[]);
console.log(JSON.stringify({schreibfehler:__FEHLER__,seiten:2,fehler:errors}));
await cmd('Target.closeTarget',{targetId});await cmd('Browser.close');ws.close();
"""
            # Eigenes Profil je Start: kein DevToolsActivePort des beendeten Browsers.
            lauf = tmp_path / str(fehler)
            lauf.mkdir()
            browser_pruefen(glance, lauf, probe.replace('__FEHLER__', json.dumps(fehler))
                .replace('__QUELLE__', quellname).replace('__KOPFZAHL__', '2' if quellname == 'halte' else '1'))
            assert quelle.read_bytes() == vorher
    finally:
        ce.atomar(pfad, original)


# Unabhängige Soll-Größen aus dem Entwurf, insbesondere die 19 Audit-Lücken.
# Nicht aus den Optionen erzeugt: Entfernen einer Auswertung muss rot werden.
ENTWURF_AUSWERTUNGEN = {
    "w_kpi": ["Älteste Tage", "älteste Tickets", "Markensummen", "Altersverteilung", "#2818"],
    "h_kpi": ["Älteste Tage", "älteste Tickets", "Älter als 5 Tage: 1", "9 Tage: 1", "#2818"],
    "wv_kpi": ["Stichtag", "Park-Einträge gesamt", "Messweg fehlt", "Befunde gesamt: 2", "Sonstige: 0"],
    "hp_kpi": ["Älteste Tage", "Offene Zeilen: 2", "Handgriffe: 1", "Verteilung nach Halt"],
    "hz_halt": ["Offene Zeilen gesamt: 2", "Handgriffe"],
    "hz_alter": ["Offene Zeilen gesamt: 2", "Ältestes Alter: 9 Tage"],
    "wv_tab": ["Datei", "Zeile", "Herkunft aller Einträge", "Quellen gelesen", "Einträge gesamt"],
    "wv_art": ["review fällig", "Messweg fehlt", "Review fehlt", "Auslöser fehlt", "Messweg unlesbar", "Messweg ungemessen", "Park-Einträge gesamt", "Befunde gesamt: 2", "Sonstige: 0"],
    "ro_tab": ["Fälligkeit", "Letzte Meldung", "Fälle: 2"],
    "ro_meld": ["Vollständige Fälle je Routine", "routine", "text", "seit"],
    "mo_prog": ["Abrufnamen gesamt"],
    "gl_zahlen": ["Quelle fehlt: Test-Quittungen"],
    "gl_aus": ["Ohne Ende heißt nicht läuft", "Quelle fehlt: zentrale Lauf-Liste"],
    "sy_tacho": ["CPU ohne Zuordnung", "Ruhe-CPU Mittel 24 h"],
    "sy_kenn": ["24 h", "7 Tage", "Freier RAM", "Wartende Starts", "Freie Laufwerke"],
    "sy_dienste": ["Prometheus Serien im Kopf-Block", "Scrape-Intervall", "Scrape-Dauer", "intervall", "scrape_s"],
    "sk_tab": [".py-Dateien in scripts/", "Einträge gesamt", "Dateien in scripts/hooks/"],
    "ti_zahlen": ["Quelle fehlt: geschlossen seit Stichtag"],
    "ti_notw": ["notwendigkeit gesamt: 13", "dringlichkeit gesamt: 8"],
    "vg_ideen": ["Älteste Idee in Tagen", "Ideen mit Angelegt", "angelegt", "alter_tage", "Quelle fehlt: dokumentierter Sichtungsstand", "#2618"],
}


@pytest.mark.parametrize("kennung", [i for gruppe in IDS for i in gruppe.split()])
def test_entwurf_alle_groessen_je_kennung_echt(glance, kennung):
    """Fährt den echten Renderer, nicht nur eine Sammlung von Pfad-Zeichenketten."""
    from html import unescape
    html = kachel_html(http(glance[0] + "/api/pages/uebersicht/content/"), kennung)
    text = unescape(re.sub(r"<[^>]+>", " ", html))
    widget = next(w for w in teile(config_lesen()) if w["options"]["teil"] == kennung)
    o = widget["options"]
    for feld in o["felder"] + o["zusatz"]:
        assert feld["titel"] in text, (kennung, feld)
    for erwartung in ENTWURF_AUSWERTUNGEN.get(kennung, []):
        assert erwartung in text, (kennung, erwartung, text)
    if o["art"] == "hinweis":
        assert o["hinweis"] in text
        assert 'data-erzeugt=' not in html and 'class="ks-alter"' not in html
    else:
        assert 'data-erzeugt=' in html and 'class="ks-alter"' in html
    if kennung == "ro_meld":
        # Genau die vollständigen Quelltexte und seit-Werte; keine Zusammenfassung.
        for fall in probedaten()["routinen"]["faelle"]:
            assert fall["text"] in text and fall["seit"] in text
    if kennung == "vg_ideen":
        for idee in probedaten()["vergessen"]["ideen"]:
            assert idee["titel"] in text and idee["angelegt"] in text
            assert idee["url"] in unescape(html)


@pytest.mark.parametrize("quelle,kennung,liste", [
    ("wartende", "w_kpi", "eintraege"), ("halte", "h_kpi", "handgriffe"),
    ("halte", "hp_kpi", "protokolle"),
])
def test_alterauswertung_rechnet_alle_zeilen_echt(glance, quelle, kennung, liste):
    """Verschiedene Alter samt unbekannt: Max, Verteilung, Links und >5-Zahl."""
    from copy import deepcopy
    from html import unescape
    url, ziel = glance
    pfad = ziel / "assets/daten" / (quelle + ".json")
    original = pfad.read_text(encoding="utf-8")
    huelle = json.loads(original)
    rows = []
    for nr, tage in enumerate((0, 3, 3, 6, None), 41):
        row = deepcopy(huelle["daten"][liste][0])
        row.update(nr=nr, alter_tage=tage, url=f"https://example.test/{nr}")
        if quelle == "wartende":
            row["marken"] = ["wartet-auf-hans", "grund:ziel"]
        rows.append(row)
    huelle["daten"][liste] = rows
    if quelle == "wartende":
        huelle["daten"].update(anzahl=5, aelteste_tage=6)
    else:
        huelle["daten"]["offen_gesamt"] = len(huelle["daten"]["handgriffe"]) + len(huelle["daten"]["protokolle"])
    ce.schema_pruefen(quelle, huelle["daten"])
    try:
        ce.json_schreiben(pfad, huelle)
        def neu():
            html = kachel_html(http(url + "/api/pages/uebersicht/content/"), kennung)
            return html if "3 Tage: 2" in html else None
        html = warte_auf(neu, "Altersverteilung nicht übernommen (V8)")
        text = unescape(re.sub(r"<[^>]+>", " ", html))
        for erwartung in ("Älteste Tage: 6", "0 Tage: 1", "3 Tage: 2", "6 Tage: 1", "Alter unbekannt: 1"):
            assert erwartung in text
        assert 'href="https://example.test/44">#44</a>' in html
        if kennung == "h_kpi":
            assert "Älter als 5 Tage: 1" in text
        if kennung == "w_kpi":
            assert "wartet-auf-hans: 5" in text and "grund:ziel: 5" in text
    finally:
        ce.atomar(pfad, original)
        warte_auf(lambda: "3 Tage: 2" not in kachel_html(http(url + "/api/pages/uebersicht/content/"), kennung),
                  "Ursprüngliche Altersquelle nicht wiederhergestellt")


@pytest.mark.parametrize("parkzahl,arten,sonstige", [
    (1, ["review_faellig", "messweg_fehlt"], 0),
    (3, ["review_faellig", "messweg_fehlt", "ausloeser_fehlt", "review_fehlt"], 2),
    (2, [], 0),
])
def test_wiedervorlagen_befunde_nicht_von_parks_abziehen_echt(glance, monkeypatch, parkzahl, arten, sonstige):
    """CLI-Grenze ersetzt, Leser/Schema/Glance echt: Überlappung und Parks ohne Befund."""
    import cockpit_quellen as cq
    from html import unescape
    eintrag = {"quelle": "github_ticket", "id": "#7", "review": "2026-11-25",
        "tage_ueber": 4, "ausloeser": None, "datei": "https://example.test/7", "zeile": None}
    roh = {"stichtag": "2026-11-29", "quellen": [{"status": "gelesen"}],
        "parks": [{"quelle": "github_ticket"} for _ in range(parkzahl)],
        "eintraege": [dict(eintrag, art=art) for art in arten]}
    monkeypatch.setattr(cq, "aufruf", lambda args: json.dumps(roh))
    daten = cq.wiedervorlagen()
    ce.schema_pruefen("wiedervorlagen", daten)
    url, ziel = glance
    pfad = ziel / "assets/daten/wiedervorlagen.json"
    original = pfad.read_text(encoding="utf-8")
    huelle = json.loads(original)
    huelle["daten"] = daten
    try:
        ce.json_schreiben(pfad, huelle)
        def neu():
            html = http(url + "/api/pages/uebersicht/content/")
            kacheln = [kachel_html(html, k) for k in ("wv_kpi", "wv_art")]
            tabelle = kachel_html(html, "wv_tab")
            # V8: jedes Widget hat einen eigenen Cache. Gleiche Summen können
            # noch aus der alten Probe stammen; auch den konkreten Eintrag lesen.
            tabelle_neu = ("Quelle fehlt: Auslöser" in tabelle if "review_faellig" in arten
                           else "Keine Einträge im Schnappschuss." in tabelle)
            return html if tabelle_neu and all(f"Befunde gesamt: {len(arten)} · Sonstige: {sonstige}" in k for k in kacheln) else None
        html = warte_auf(neu, "Befund-Zahlen nicht korrekt übernommen (V8)")
        for kennung in ("wv_kpi", "wv_art"):
            kachel = kachel_html(html, kennung)
            if kennung == "wv_kpi":
                assert re.search(r"Park-Einträge gesamt</span>\s*<b[^>]*>" + str(parkzahl), kachel)
            else:
                assert re.search(r"Park-Einträge gesamt</h3>\s*<p>" + str(parkzahl), kachel)
            assert "Sonstige: -" not in kachel
        if "review_faellig" in arten:
            kachel = unescape(kachel_html(html, "wv_tab"))
            assert "Quelle fehlt: Auslöser" in kachel
            assert re.search(r"<h4>Quelle</h4>", kachel)
            assert re.search(r"<dt>Zeile</dt><dd>Quelle liefert dazu nichts</dd>", kachel)
    finally:
        ce.atomar(pfad, original)
        warte_auf(lambda: "Quelle fehlt: Auslöser" not in kachel_html(http(url + "/api/pages/uebersicht/content/"), "wv_tab")
                  and "Befunde gesamt: 2 · Sonstige: 0" in kachel_html(http(url + "/api/pages/uebersicht/content/"), "wv_kpi"),
                  "Wiedervorlagen-Probe nicht wiederhergestellt")


@pytest.mark.parametrize("art,exitcode", [(None, None), ("erfolg", 0)])
def test_routinen_null_als_hinweis_exit_null_nicht_nullnummer(glance, art, exitcode):
    """Nullable Felder in Meldung und Fenster; echte Exit-0 bleibt sichtbar."""
    url, ziel = glance
    pfad = ziel / "assets/daten/routinen.json"
    original = pfad.read_text(encoding="utf-8")
    huelle = json.loads(original)
    huelle["daten"]["routinen"][0].update(art=art, exit=exitcode, letzter_lauf=None)
    ce.schema_pruefen("routinen", huelle["daten"])
    meldung = "Quelle liefert dazu nichts" if art is None else art
    exittext = "Quelle liefert dazu nichts" if exitcode is None else str(exitcode)
    try:
        ce.json_schreiben(pfad, huelle)
        def neu():
            kachel = kachel_html(http(url + "/api/pages/uebersicht/content/"), "ro_tab")
            return kachel if f"Letzte Meldung: {meldung} · Exit {exittext}" in kachel else None
        html = warte_auf(neu, "Nullable Routinen-Felder nicht übernommen (V8)")
        assert f'<h4>Art</h4><p class="txt">{meldung}</p>' in html
        assert f'<h4>Exit-Code</h4><p class="txt">{exittext}</p>' in html
        assert '<dt>Letzter Lauf</dt><dd>Quelle liefert dazu nichts</dd>' in html
    finally:
        ce.atomar(pfad, original)
        warte_auf(lambda: f"Letzte Meldung: {meldung} · Exit {exittext}" not in kachel_html(http(url + "/api/pages/uebersicht/content/"), "ro_tab"),
                  "Routinen-Probe nicht wiederhergestellt")


def test_browser_bereichsspeicher_anker_und_belege_8081(tmp_path):
    """Opt-in Hand-Nachprobe: V9-Port 8081, eigener Ausgabeort, kein Dauerprozess.

    H5: KS_COCKPIT_BELEGE benennt ausschließlich den eigenen Wegwerf-Belegort.
    V1-Abweichung: echter Browser und echte Glance-Templates sind das Prüfziel.
    """
    belege = os.environ.get("KS_COCKPIT_BELEGE")
    if not belege:
        pytest.skip("bewusst: Screenshots nur im ausdrücklich benannten eigenen Belegort")
    probe = CDP_PROBE.split("await send('Page.navigate'", 1)[0] + r"""
import fs from 'node:fs';
const belege=__BELEGE__;
fs.mkdirSync(belege,{recursive:true});
await send('Emulation.setDeviceMetricsOverride',{width:1600,height:1100,deviceScaleFactor:1,mobile:false});
await send('Page.navigate',{url:url+'/uebersicht#g8'});
await wait(`document.querySelectorAll('.ber').length===12&&document.querySelector('#g8').open`);
await ev(`document.querySelectorAll('.ber').forEach(n=>n.open=['g8','g10'].includes(n.id));`);
await wait(`localStorage.getItem('ks_w3_bereiche_v1')==='["g8","g10"]'`);
let origin=await ev('performance.timeOrigin');
await ev(`__clock=performance.timeOrigin+300001;__timers[300000]();`);
await wait('performance.timeOrigin!=='+origin+'&&document.querySelectorAll(".ber").length===12');
assert.deepEqual(await ev(`Array.from(document.querySelectorAll('.ber[open]'),n=>n.id)`),['g8','g10']);
// Bereits gespeichertes Zuklappen wird vom expliziten Anker überstimmt.
await ev(`location.hash='#g3'`);
await wait(`document.querySelector('#g3').open`);
assert.equal(await ev(`document.querySelectorAll('.teil').length`),57);
await ev(`document.querySelector('#g8').scrollIntoView()`);
await ev(`Promise.all(document.getAnimations().map(a=>a.finished))`);
fs.writeFileSync(belege+'/nachbesserung_uebersicht.png',Buffer.from((await send('Page.captureScreenshot',{format:'png'})).data,'base64'));
await send('Page.navigate',{url:url+'/mein-dashboard'});
await wait(`document.querySelectorAll('.chip').length===57`);
await ev(`document.querySelector('.pre[data-set="mo_kenn,mo_matrix,gl_tab,gl_zahlen"]').click()`);
assert.equal(await ev(`document.querySelectorAll('#dgrid .teil').length`),4);
await ev(`Promise.all(document.getAnimations().map(a=>a.finished))`);
fs.writeFileSync(belege+'/nachbesserung_dashboard.png',Buffer.from((await send('Page.captureScreenshot',{format:'png'})).data,'base64'));
assert.deepEqual(errors,[]);
console.log(JSON.stringify({port:8081,bereiche:12,teile:57,bereichsspeicher:'Auto-Erneuern',anker:'g8 Start / g3 hashchange',screenshots:2,fehler:errors}));
await cmd('Target.closeTarget',{targetId});await cmd('Browser.close');ws.close();
"""
    with glance_starten(tmp_path / "probe8081", True, port=8081) as instanz:
        browser_pruefen(instanz, tmp_path, probe.replace("__BELEGE__", json.dumps(belege)))


def test_teile_abgleich_neu_erzeugen(glance):
    """Opt-in Beleg aus geprüften Render-Ergebnissen, nie aus alten Ja/Nein-Werten.

    Der bisherige Abgleich liefert ausschließlich seine unveränderte Soll-Spalte.
    H5: nur der ausdrücklich gesetzte eigene Wegwerf-Belegort wird beschrieben.
    """
    belege = os.environ.get("KS_COCKPIT_BELEGE")
    if not belege:
        pytest.skip("bewusst: Abgleich nur im ausdrücklich benannten eigenen Belegort")
    pfad = Path(belege) / "teile_abgleich.md"
    soll = {}
    for zeile in pfad.read_text(encoding="utf-8").splitlines():
        spalten = zeile.split(" | ")
        if len(spalten) >= 5:
            kennung = spalten[0].removeprefix("| ")
            if kennung in ERWARTETE_FELDER:
                soll[kennung] = spalten[1]
    assert set(soll) | set(NACH_ENTWURF) == set(ERWARTETE_FELDER), "Soll-Spalte für alle 55 Entwurf-Teile erforderlich"
    zeilen = ["# SYS-COCKPIT-01 W3 – vollständiger Teile-Abgleich nach Nachbesserung", "",
        "CWD: `" + ROOT.as_posix() + "`.",
        "Soll: unveränderte Entwurf-Spalte aus ENTWURF_W1_runde5_b.html; Wellen-Papier nicht geöffnet.",
        "Ist: echte Glance-v0.8.8-Ausgabe; alle 57 Feldverträge (55 Entwurf-Teile, dazu ro_herz aus E18 und te_mut aus E20) und alle Entwurf-Auswertungen geprüft.",
        "Ergebnis: 57 Teile, 12 Bereiche; **0 offene Nein-Zeilen**. Ja schließt die ausdrücklich verlangte sichtbare Quellenlücke ein, nicht einen erfundenen Wert.",
        "Gemeinsam: Datenstand/Alter nach V19; bei fehlender Quelle Hinweis ohne Alter. Listenstand bleibt separat vom Sammler-Alter.", "",
        "| Kennung | Entwurf zeigt (neben dem identischen Titel) | Kachel zeigt nach Korrektur | Feld der Quelle | gleich ja/nein |",
        "|---|---|---|---|---|"]
    widgets = {w["options"]["teil"]: w for w in teile(config_lesen())}
    for kennung, felder in ERWARTETE_FELDER.items():
        test_feldvertrag_je_kennung(kennung)
        test_entwurf_alle_groessen_je_kennung_echt(glance, kennung)
        o = widgets[kennung]["options"]
        sichtbar = [f["titel"] for f in o["felder"] + o["zusatz"]]
        sichtbar.extend(ENTWURF_AUSWERTUNGEN.get(kennung, []))
        if o["art"] == "gruppen":
            sichtbar.append(o["gruppentitel"] + " gruppiert und gezählt")
        elif o["art"] == "quarantaene":
            sichtbar.append("Datei-/Testzahlen, Listenstand/Listenalter, Pfad/Grund und vollständige Fensterdetails")
        elif o["art"] == "tickets":
            sichtbar.append("Alle offenen Tickets mit Marken/Links und Fenstern; Text und drei jüngste Kommentare mit id/zeit")
        nachher = "; ".join(dict.fromkeys(sichtbar))
        if o["hinweis"]:
            nachher = (nachher + "; " if nachher else "") + o["hinweis"]
        zeilen.append("| " + " | ".join((kennung, soll.get(kennung, "nicht im Entwurf (E18)"), nachher.replace("|", "/"),
            felder.replace("|", "/") if felder else "Hinweis gemäß §5", "ja")) + " |")
    zeilen.extend(["", "## Grenzen und echte Nachprobe", "",
        "Test-Quittungen: kein verlässliches Merkmal der Quittungen; sichtbarer Hinweis statt ticket-42-Heuristik.",
        "Geschlossen seit Stichtag: kein aktueller Stichtag im bindenden Schema; historisches 2026-11-17 wird nicht still zur heutigen Festlegung. Sichtbarer Hinweis.",
        "Ideen-Sichtungsstand: kein belegtes strukturiertes Feld; sichtbarer Hinweis samt Sichtungsregel, Liste/Angelegt/Alter/Links hingegen echt erhoben.",
        "Routinen ohne offenen Fälligkeitseintrag: ausdrücklich Quelle fehlt; vorhandene Fälligkeits-/Meldungszeilen vollständig angezeigt.",
        "Edge headless auf 8081: Bereichszustand nach Auto-Erneuern, Anker beim Laden und hashchange; 57 Teile und zwei Screenshots. Fenster/Chips/Uhr/Reload über die bestehenden echten Browserfälle.",
        "Screenshots: nachbesserung_uebersicht.png und nachbesserung_dashboard.png. Alle Probe-Prozesse über finally beendet; keine Aufgaben, kein Push/Landen.",
        "Keine neue Abnahme der Welle E15–E17 oder P-Bindung behauptet."])
    ce.atomar(pfad, "\n".join(zeilen) + "\n")
    from utils import validate_code_write
    validierung = validate_code_write(str(pfad))
    assert validierung["ok"], validierung
    print(validierung)


@pytest.mark.parametrize("quelle,kennung,listenfeld", [
    ("leistung", "le_dienste", "ziele"),
    ("system", "sy_dienste", "dienste"),
])
@pytest.mark.parametrize("ziele,alter_min,quellausfall,rot,gelb", [
    ([True, False], 0, False, True, False),
    ([True, True], 0, False, False, False),
    ([], 0, False, False, False),
    ([False], 35, False, True, False),
    ([True], 35, False, False, True),
    ([True], 65, False, True, False),
    ([True], 0, True, True, False),
])
def test_echter_browser_dienstausfall_und_erholung(glance, tmp_path, ziele,
                                                alter_min, quellausfall, rot, gelb,
                                                quelle, kennung, listenfeld):
    """Audit: echte Quelle -> Glance -> Uhr/Farbe -> beide Seiten, kein DOM-Stub.

    Auch eine gesunde Messquelle kann einen ausgefallenen Dienst melden.
    Die Standard-Fixture ist allseits oben; hier bleibt jeder Eingriff lokal.
    """
    url, ziel = glance
    pfad = ziel / "assets/daten" / (quelle + ".json")
    original = pfad.read_text(encoding="utf-8")
    huelle = json.loads(original)
    zeit = datetime.now(timezone.utc).timestamp() - alter_min * 60
    huelle["erzeugt_um"] = datetime.fromtimestamp(zeit, timezone.utc).isoformat()
    huelle["daten"][listenfeld] = [
        {"dienst": f"Dienst-{i}", "oben": oben} if quelle == "leistung" else
        {"name": f"Dienst-{i}", "lage": "oben" if oben else "unten", "info": "Probe"}
        for i, oben in enumerate(ziele)]
    if quellausfall:
        huelle["zustand"] = "ausgefallen"
        huelle["fehler"] = {"art": "exit", "text": "Dienste-Probe", "seit": huelle["versuch_um"]}
    try:
        ce.json_schreiben(pfad, huelle)
        def uebernommen():
            html = kachel_html(http(url + "/api/pages/uebersicht/content/"), kennung)
            return Seite(html).teile[0]["data-erzeugt"] == huelle["erzeugt_um"]
        warte_auf(uebernommen, "Glance übernimmt Dienste-Probe nicht")
        probe = CDP_PROBE.split("await send('Page.navigate'", 1)[0] + r"""
for(const slug of ['uebersicht','mein-dashboard']){
  await send('Page.navigate',{url:url+'/'+slug});
  await wait(`document.querySelectorAll('${slug==='uebersicht'?'.ber':'.chip'}').length===${slug==='uebersicht'?12:57}`);
  if(slug==='mein-dashboard')await ev(`document.querySelector('.chip[data-id="le_dienste"]').click()`);
  const selector=slug==='uebersicht'?'#p-le_dienste':'#dgrid [data-id="le_dienste"]';
  for(let tick=0;tick<2;tick++){
    const farben=await ev(`(()=>{__timers[60000]();const n=document.querySelector('${selector}');return {rot:n.classList.contains('ks-rot'),gelb:n.classList.contains('ks-alt'),andere:Array.from(document.querySelectorAll('.teil.ks-rot,.teil.ks-alt')).filter(n=>n.dataset.id!=='le_dienste').length};})()`);
    assert.deepEqual(farben,__FARBEN__);
  }
}
assert.deepEqual(errors,[]);
console.log(JSON.stringify({dienste:__FARBEN__,seiten:2,fehler:errors}));
await cmd('Target.closeTarget',{targetId});await cmd('Browser.close');ws.close();
"""
        andere = sum("url" in w and w["url"].endswith("/" + quelle + ".json")
                     and w["options"]["teil"] != kennung for w in teile(config_lesen()))
        browser_pruefen(glance, tmp_path, probe.replace("le_dienste", kennung).replace(
            "__FARBEN__", json.dumps(
                # Alter/Quellausfall trifft alle Teile dieser Quelle;
                # fachlicher Dienstausfall nur die Dienstkachel.
                {"rot": rot, "gelb": gelb,
                 "andere": andere if alter_min >= 30 or quellausfall else 0})))
    finally:
        ce.atomar(pfad, original)
        warte_auf(lambda: Seite(kachel_html(
            http(url + "/api/pages/uebersicht/content/"), kennung)).teile[0]["data-erzeugt"] == json.loads(original)["erzeugt_um"],
            "Wiederhergestellte Dienstquelle noch nicht sichtbar")


# V1-Abweichung: Erststart und verlorene Widgets müssen am echten Glance/DOM
# sichtbar bleiben. Gleiches CDP-Protokoll wie oben, keine Produkt-Attrappe.
CDP_LUECKEN = CDP_PROBE.split("await send('Page.navigate'", 1)[0] + r"""
const entfernen=__ENTFERNEN__;
await send('Page.addScriptToEvaluateOnNewDocument',{source:`
  const fehlen=${JSON.stringify(entfernen)};
  // Vor dem Produkt-Observer registriert: echter Transportverlust vor Montage.
  const observer=new MutationObserver(()=>{
    if(!fehlen.length)return;
    const treffer=fehlen.map(id=>document.querySelector('.ks-widget:has(.teil[data-id="'+id+'"])'));
    if(treffer.every(Boolean)){observer.disconnect();treffer.forEach(n=>n.remove());}
  });observer.observe(document,{childList:true,subtree:true});`});
for(const slug of ['uebersicht','mein-dashboard']){
  await send('Page.navigate',{url:url+'/'+slug});
  await wait(`document.querySelectorAll('${slug==='uebersicht'?'.ber':'.chip'}').length===${slug==='uebersicht'?12:57}`);
  assert.equal(await ev(`document.querySelectorAll('.teil').length`),57);
  assert.equal(await ev(`document.querySelectorAll('#ks-kopfzahlen .k').length`),4);
  const erste=__ERSTSTART__;
  if(erste){
    assert.equal(await ev(`document.querySelector('.ks-sammler-text').textContent`),'Sammler nie gelaufen');
    assert.equal(await ev(`document.querySelector('#ks-ampel').textContent`),'Gesamt-Ampel: unbekannt (Quelle ausgefallen)');
    assert.equal(await ev(`Array.from(document.querySelectorAll('#ks-kopfzahlen .k b')).every(n=>n.textContent.includes('noch keine Daten'))`),true);
    assert.equal(await ev(`document.querySelectorAll('#ks-kopfzahlen [data-erzeugt],#ks-kopfzahlen .ks-alter').length`),0);
    assert.equal(await ev(`document.querySelectorAll('.teil[data-fehlt="true"]').length`),0);
    assert.equal(await ev(`document.querySelectorAll('.teil[data-zustand="ausgefallen"]').length`),__DATENTEILE__);
    assert.equal(await ev(`Array.from(document.querySelectorAll('.teil[data-zustand="ausgefallen"]')).every(n=>n.classList.contains('ks-rot')&&n.textContent.includes('Quelle ausgefallen: fehlt')&&n.textContent.includes('HTTP 404'))`),true);
  }
  for(const id of entfernen){
    assert.equal(await ev(`document.querySelector('#p-${id}').textContent.includes('Teil fehlt: ${id}')`),true);
    assert.equal(await ev(`document.querySelector('#p-${id}').hasAttribute('data-erzeugt')`),false);
    if(id==='w_kpi')assert.equal(await ev(`document.querySelector('#ks-kopfzahlen').textContent.includes('Teil fehlt: w_kpi')`),true);
    if(id==='ro_meld')assert.equal(await ev(`document.querySelector('#ks-ampel').textContent.includes('Teil fehlt: ro_meld')`),true);
  }
  if(!erste){
    // Ein fehlendes Teil darf die übrigen Werte/Fenster nicht beschädigen.
    assert.equal(await ev(`document.querySelectorAll('.mdl').length`),__FENSTER__);
    assert.equal(await ev(`document.querySelector('#p-wv_art').textContent.includes('Bauplan')`),true);
    if(slug==='mein-dashboard')await ev(`document.querySelector('.chip[data-id="ti_zuletzt"]').click()`);
    assert.equal(await ev(`(()=>{document.querySelectorAll('.ber').forEach(n=>n.open=true);const a=document.querySelector('a[href="#m-t2818"]');a.focus();a.click();const offen=document.querySelector('#m-t2818').classList.contains('open');document.dispatchEvent(new KeyboardEvent('keydown',{key:'Escape',bubbles:true}));return offen&&!document.querySelector('.mdl.open')&&document.activeElement===a;})()`),true);
  }
  if(slug==='mein-dashboard'){
    assert.equal(await ev(`(()=>{const c=document.querySelector('.chip[data-id="w_kpi"]');c.click();return c.getAttribute('aria-pressed')==='true'&&document.querySelector('#dgrid [data-id="w_kpi"]').textContent.includes(${erste?JSON.stringify('Quelle ausgefallen: fehlt'):JSON.stringify('Teil fehlt: w_kpi')});})()`),erste||entfernen.includes('w_kpi'));
  }
}
assert.deepEqual(errors,[]);
console.log(JSON.stringify({erststart:__ERSTSTART__,entfernt:entfernen,bereiche:12,teile:57,kopfzahlen:4,chips:57,fehler:errors}));
await cmd('Target.closeTarget',{targetId});await cmd('Browser.close');ws.close();
"""


def test_echter_erststart_ohne_alle_json_dateien(tmp_path):
    """Runde 2: nicht bloß index.json, sondern ALLE 13 Quellen fehlen."""
    if not os.environ.get("KS_COCKPIT_BROWSER"):
        pytest.skip("bewusst: Erststart-DOM-Probe benötigt ausdrücklich benannten KS_COCKPIT_BROWSER")
    # Wirklicher Kaltstart: Glance behält nach Quellausfällen zuvor gerenderte
    # Templates. Dateien eines warmen Prozesses zu verschieben ist kein Erststart.
    with glance_starten(tmp_path / "glance", False) as instanz:
        url, ziel = instanz
        assert not list((ziel / "assets/daten").glob("*.json"))
        # D13/V19: eine Lese-Adresse macht einen Hinweis nicht zur Daten-Kachel.
        hinweise = sum(w["options"]["art"] == "hinweis" for w in teile(config_lesen()))
        assert 57 - hinweise == 42
        content = http(url + "/api/pages/uebersicht/content/")
        assert len(Seite(content).teile) == 57, content
        assert 'data-sammler=' not in content
        probe = CDP_LUECKEN.replace("__ENTFERNEN__", "[]").replace("__ERSTSTART__", "true")
        browser_pruefen(instanz, tmp_path, probe.replace("__DATENTEILE__", str(57 - hinweise)))


@pytest.mark.parametrize("fehlend", ["w_kpi", "ro_meld"])
def test_echter_browser_mit_54_widgets_baut_trotzdem_auf(glance, tmp_path, fehlend):
    probe = CDP_LUECKEN.replace("__ENTFERNEN__", json.dumps([fehlend])).replace("__ERSTSTART__", "false").replace("__DATENTEILE__", "0")
    browser_pruefen(glance, tmp_path, probe)


@pytest.mark.parametrize("alter_min,ausfall,guter_lauf", [
    (0, False, True), (35, False, True), (65, False, True),
    (5, True, True), (0, True, False),
])
def test_konto_hinweis_bleibt_ohne_heuristische_handgriffe(glance, tmp_path,
                                                     alter_min, ausfall, guter_lauf):
    """§5/V19: Konto-Zustand hat keine Quelle, auch nicht vermeintliche Indizien.

    Abhängigkeiten: halte.json darf mo_kz auf keiner Seite beeinflussen.
    Schema/Leser/CSS/Bestandsskripte: unverändert, neue Felder: leer.
    """
    url, ziel = glance
    pfad = ziel / "assets/daten/halte.json"
    original = pfad.read_text(encoding="utf-8")
    huelle = json.loads(original)
    huelle["erzeugt_um"] = datetime.fromtimestamp(
        time.time() - alter_min * 60, timezone.utc).isoformat() if guter_lauf else None
    if ausfall:
        huelle["zustand"] = "ausgefallen"
        huelle["fehler"] = {"art": "exit", "text": "Konto-Probe", "seit": huelle["versuch_um"]}
    if guter_lauf:
        huelle["daten"]["handgriffe"][0]["text"] = "Grafana anmelden, Konto Guthaben, C:/Temp/claude/Probe.py"
    else:
        huelle["daten"] = None
    try:
        ce.json_schreiben(pfad, huelle)
        def uebernommen():
            text = http(url + "/api/pages/uebersicht/content/")
            kacheln = [kachel_html(text, w["options"]["teil"]) for w in teile(config_lesen())
                       if w["options"]["art"] != "hinweis"
                       and w["url"].endswith("/halte.json")]
            return all(Seite(html).teile[0].get("data-erzeugt") == huelle["erzeugt_um"]
                       and Seite(html).teile[0]["data-zustand"] == huelle["zustand"]
                       for html in kacheln)
        warte_auf(uebernommen, "Konto-Handgriffe nicht übernommen")
        # D13: Hinweis liest die Grundstellung, nicht die letzten Halte-Zahlen.
        def hinweis_uebernommen():
            text = kachel_html(http(url + "/api/pages/uebersicht/content/"), "ht_tafel")
            return ("Grundstellung nicht lesbar" in text) == ausfall
        warte_auf(hinweis_uebernommen, "Grundstellungs-Hinweis nicht übernommen")
        hinweis = kachel_html(http(url + "/api/pages/uebersicht/content/"), "ht_tafel")
        assert 'data-quelle=""' in hinweis and 'data-zustand=""' in hinweis
        assert "data-erzeugt=" not in hinweis and "ks-alter" not in hinweis
        assert ("Grundstellung:" in hinweis) is (not ausfall)
        if ausfall:
            assert 'class="ks-fehler"' in hinweis
        html = kachel_html(http(url + "/api/pages/uebersicht/content/"), "mo_kz")
        assert 'data-quelle=""' in html and 'data-zustand=""' in html
        assert "Quelle fehlt" in html
        assert "ks-alter" not in html and "data-erzeugt=" not in html
        assert "Konto-Probe" not in html and "Grafana anmelden" not in html
        assert 'href="#m-t2818"' not in html
        probe = CDP_PROBE.split("await send('Page.navigate'", 1)[0] + r"""
for(const slug of ['uebersicht','mein-dashboard']){
  await send('Page.navigate',{url:url+'/'+slug});
  await wait(`document.querySelectorAll('${slug==='uebersicht'?'.ber':'.chip'}').length===${slug==='uebersicht'?12:57}`);
  if(slug==='mein-dashboard')await ev(`document.querySelector('.chip[data-id="mo_kz"]').click()`);
  const sel=slug==='uebersicht'?'#p-mo_kz':'#dgrid [data-id="mo_kz"]';
  const state=await ev(`(()=>{__timers[60000]();const n=document.querySelector('${sel}');return {rot:n.classList.contains('ks-rot'),gelb:n.classList.contains('ks-alt'),alter:!!n.querySelector('.ks-alter')};})()`);
  assert.deepEqual(state,__ZUSTAND__);
  assert.equal(await ev(`document.querySelector('${sel}').textContent.includes('Quelle fehlt')`),true);
  assert.equal(await ev(`document.querySelector('${sel}').textContent.includes('Grafana anmelden')`),false);
  if(slug==='mein-dashboard')await ev(`document.querySelector('.chip[data-id="ht_tafel"]').click()`);
  const hs=slug==='uebersicht'?'#p-ht_tafel':'#dgrid [data-id="ht_tafel"]';
  assert.equal(await ev(`document.querySelector('${hs}').textContent.includes('Grundstellung nicht lesbar')`),__AUSFALL__);
  assert.equal(await ev(`document.querySelector('${hs}').textContent.includes('Grundstellung:')`),!__AUSFALL__);
  assert.equal(await ev(`document.querySelector('${hs} [data-erzeugt],${hs}[data-erzeugt],${hs} .ks-alter')===null`),true);
  // CSS-Vertrag: --bad=#ff5d57, Hinweistext rot, nicht eine Daten-Kachel.
  if(__AUSFALL__)assert.equal(await ev(`getComputedStyle(document.querySelector('${hs} .ks-fehler')).color`),'rgb(255, 93, 87)');
}
assert.deepEqual(errors,[]);
console.log(JSON.stringify({konto:__ZUSTAND__,seiten:2,fehler:errors}));
await cmd('Target.closeTarget',{targetId});await cmd('Browser.close');ws.close();
"""
        browser_pruefen(glance, tmp_path, probe.replace(
            "__ZUSTAND__", json.dumps({"rot": False, "gelb": False, "alter": False})).replace(
                "__AUSFALL__", json.dumps(ausfall)))
    finally:
        ce.atomar(pfad, original)
        warte_auf(lambda: all(t.get("data-erzeugt") == json.loads(original)["erzeugt_um"]
            and t["data-zustand"] == "ok" for t in Seite(http(
                url + "/api/pages/uebersicht/content/")).teile if t["data-quelle"] == "halte"),
            "Halte-Quelle nicht wiederhergestellt")


@pytest.mark.parametrize("inhalt", [{}, {"sammler_lauf_um": "kaputt"}, "kein JSON"])
def test_sammlerstand_lesefehler_ist_nicht_erststart(glance, tmp_path, inhalt):
    """HTTP 200 ohne gültiges index-Schema ist kein fehlender erster Lauf."""
    url, ziel = glance
    pfad = ziel / "assets/daten/index.json"
    original = pfad.read_text(encoding="utf-8")
    try:
        ce.atomar(pfad, inhalt if isinstance(inhalt, str) else json.dumps(inhalt))
        from html import unescape
        warte_auf(lambda: 'data-sammler="' + json.loads(original)["sammler_lauf_um"] + '"'
            not in unescape(http(url + "/api/pages/uebersicht/content/")), "Indexänderung nicht übernommen")
        probe = CDP_PROBE.split("await send('Page.navigate'", 1)[0] + r"""
await send('Page.navigate',{url:url+'/uebersicht'});
await wait(`document.querySelectorAll('.ber').length===12`);
assert.equal(await ev(`document.querySelector('.ks-sammler-text').textContent.includes('Sammlerstand nicht lesbar')`),true);
assert.equal(await ev(`document.querySelector('.ks-sammler').classList.contains('ks-rot')`),true);
assert.deepEqual(errors,[]);
console.log(JSON.stringify({index:'Lesefehler sichtbar',fehler:errors}));
await cmd('Target.closeTarget',{targetId});await cmd('Browser.close');ws.close();
"""
        browser_pruefen(glance, tmp_path, probe)
    finally:
        ce.atomar(pfad, original)
        warte_auf(lambda: json.loads(original)["sammler_lauf_um"] in unescape(http(
            url + "/api/pages/uebersicht/content/")), "Index nicht wiederhergestellt")

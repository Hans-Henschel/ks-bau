# -*- coding: utf-8 -*-
"""Netzlose Tests fuer scripts/langstack_ernte_urteil.py
(W-LANGFUSE-EXPERIMENTE-1 E2, Umzug von LangSmith auf Langfuse).

Kein Netz, kein echter `Langfuse(...)`-Client, kein CLI-Aufruf -- ein Attra-
ppen-Client in der Form der Anbindung `experiment_backend` (`create_dataset`
 Upsert nach Name, `create_dataset_item` Upsert nach Item-ID, `get_dataset(name)
.items`) und (fuer B3) eine Attrappen-Modell-Funktion. `tests/conftest.py`
setzt `LANGFUSE_TRACING_ENABLED=false` fuer alle Tests; wir verlassen uns
darauf und setzen die Variable nicht um. Geprueft: Item-Form, GO/NO-GO-Filter,
Idempotenz ueber die uuid5-Item-ID (inkl. pruefung_id im Tripel), smoke- und
treue-Ausschluss, Tracing-aus, fehlende LANGFUSE-Variablen laute Meldung, und
die Vergleichs-Logik B3.
"""

import sys
import types
import uuid
from pathlib import Path

import pytest

_REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(_REPO))
sys.path.insert(0, str(_REPO / "scripts"))

import experiment_backend as eb   # noqa: E402
import langstack_ernte_urteil as eu  # noqa: E402


# --------------------------------------------------------------------------- #
# Attrapen
# --------------------------------------------------------------------------- #

class FakeClient:
    """Bildet das am installierten langfuse-SDK gemessene Server-Verhalten
    nach (orientiert an der Attrappe in tests/test_experiment_backend.py):
    Datensatz als Upsert nach Name, Item als Upsert nach fester ID."""

    def __init__(self):
        self.datensaetze = {}      # name -> {"name","description"}
        self.items = {}            # dataset_name -> {item_id: SimpleNamespace}
        self.item_aufrufe = 0      # wie oft create_dataset_item gerufen wurde
        self._aufrufe = []         # Protokoll der create_dataset-Aufrufe

    def create_dataset(self, *, name, description=None):
        self._aufrufe.append(("create_dataset", name))
        self.datensaetze.setdefault(name, {"name": name,
                                           "description": description})
        return self.datensaetze[name]

    def create_dataset_item(self, *, dataset_name, id, input=None,  # noqa: A002
                            expected_output=None, metadata=None):
        self._aufrufe.append(("create_dataset_item", dataset_name, id))
        self.items.setdefault(dataset_name, {})[id] = types.SimpleNamespace(
            id=id, input=input, expected_output=expected_output,
            metadata=metadata)
        self.item_aufrufe += 1
        return self.items[dataset_name][id]

    def get_dataset(self, name):
        return types.SimpleNamespace(
            items=list(self.items.get(name, {}).values()))

    # Zählhilfe für Tests
    def items_von(self, name):
        return self.items.get(name, {})


class BoomClient:
    """Jeder Zugriff ist ein Fehler -- belegt, dass er NICHT beruehrt wird."""

    def __getattr__(self, name):
        raise AssertionError("Client wurde beruehrt: %s" % name)


def _finding(verdict="GO", platz="0", versuch="1", cli="opencode",
             model="glm-5.2", adapter_exit=0, returncode=0,
             abbruch_grund=None, run_status=None, raw_output="",
             raw_output_truncated=False):
    # Default = SAUBERER Lauf (adapter_exit==0, returncode==0, kein Abbruch),
    # wie ihn jeder gegencheck-Befund traegt. Die Lauf-Status-Felder werden fuer
    # den Ernte-Gate (`_sauberer_lauf`) gebraucht.
    return {"verdict": verdict, "pruef_platz": platz, "pruef_versuch": versuch,
            "cli": cli, "model": model, "adapter_exit": adapter_exit,
            "returncode": returncode, "abbruch_grund": abbruch_grund,
            "run_status": run_status, "raw_output": raw_output,
            "raw_output_truncated": raw_output_truncated}


# --------------------------------------------------------------------------- #
# Item-Form + GO/NO-GO-Filter
# --------------------------------------------------------------------------- #

def test_item_form():
    bsp = eu.beispiel_bauen(_finding("GO"), "PROMPT-TEXT", "plan", "abc123")
    assert bsp["input"] == {"prompt": "PROMPT-TEXT"}
    assert bsp["expected"] == {"verdict": "GO"}
    m = bsp["metadata"]
    assert m["pruefung_id"] == "abc123"
    assert m["pruef_art"] == "plan"
    assert m["pruef_platz"] == "0"
    assert m["pruef_versuch"] == "1"
    assert m["cli"] == "opencode" and m["model"] == "glm-5.2"
    # Die Item-ID ist eine UUID-Zeichenkette der Form str(uuid5(NAMENSRAUM, ...))
    assert isinstance(bsp["id"], str)
    uuid.UUID(bsp["id"])  # parsiert -> gueltige UUID-Zaichenkette
    assert bsp["id"] == eu._item_id(("abc123", "0", "1"))


def test_beispiel_art_wird_geerntet():
    assert "beispiel" in eu.URTEIL_ARTEN
    cli = FakeClient()
    assert eu.ernte_von_gegencheck(
        [_finding("GO"), _finding("NO-GO", platz="1")],
        "Beispiel-Zeilen und Test-Datei", "beispiel", "beispiel-id",
        client=cli, tracing_an=True) == 2
    alle = list(eb.beispiele_lesen("ks-pruefurteil-beispiel", client=cli))
    assert len(alle) == 2
    assert {b["expected"]["verdict"] for b in alle} == {"GO", "NO-GO"}
    assert all(b["metadata"]["pruef_art"] == "beispiel" for b in alle)


def test_sauberes_urteil_mit_begruendung_und_gekuerzt_markiert():
    for roh in ("Begruendung", "X" * (eu.gegencheck.RAW_OUTPUT_MAX + 1)):
        text, gekuerzt = eu.gegencheck._keep_raw(roh)
        finding = _finding("NO-GO", raw_output=text,
                           raw_output_truncated=gekuerzt)
        bsp = eu.beispiel_bauen(finding, "P", "plan", "pid")
        assert bsp["expected"] == {"verdict": "NO-GO", "begruendung": text,
                                   "begruendung_gekuerzt": gekuerzt}
        assert gekuerzt is (len(roh) > eu.gegencheck.RAW_OUTPUT_MAX)


def test_leerer_text_bleibt_ohne_erfundene_begruendung():
    assert eu.beispiel_bauen(_finding("GO"), "P", "plan", "pid")["expected"] == {
        "verdict": "GO"}


def test_unsauberes_urteil_mit_text_wird_nicht_geerntet():
    finding = _finding("NO-GO", raw_output="nicht hochladen",
                       abbruch_grund="kontingent_erschoepft")
    assert eu.beispiel_bauen(finding, "P", "plan", "pid") is None
    cli = FakeClient()
    assert eu.ernte_von_gegencheck([finding], "P", "plan", "pid",
                                   client=cli, tracing_an=True) == 0
    assert cli.item_aufrufe == 0
    assert cli.datensaetze == {}


def test_nur_go_und_no_go_geerntet():
    assert eu.beispiel_bauen(_finding("GO"), "p", "plan", "x") is not None
    assert eu.beispiel_bauen(_finding("NO-GO"), "p", "plan", "x") is not None
    # kein Urteil -> nichts ablegen
    assert eu.beispiel_bauen(_finding(None), "p", "plan", "x") is None
    # Fremd-Label (LAUF-FEHLER etc.) landet nie roh im finding["verdict"],
    # aber zur Sicherheit: alles ausser GO/NO-GO faellt raus.
    assert eu.beispiel_bauen(_finding("LAUF-FEHLER"), "p", "plan", "x") is None


def test_verdikt_werte_kommen_aus_gegencheck():
    import gegencheck as gc
    assert eu._sauberes_verdikt(_finding(gc.EXIT_VERDICT_LABEL[gc.EX_GO])) == "GO"
    assert eu._sauberes_verdikt(
        _finding(gc.EXIT_VERDICT_LABEL[gc.EX_NO_GO])) == "NO-GO"
    assert eu._sauberes_verdikt(_finding(gc.EXIT_VERDICT_LABEL[gc.EX_UNPARSED])) is None


# --------------------------------------------------------------------------- #
# Item-ID (Reparation des Vorab-Abfrage-Wegs durch uuid5)
# --------------------------------------------------------------------------- #

def test_item_id_stabil_ueber_festem_namensraum():
    import uuid as uuid_mod
    assert eu.ITEM_ID_NAMENSRAUM == uuid_mod.UUID(
        "044b434a-b71b-583d-b471-bccd674ca303")
    # zweimal gebaut = gleich; anderes Tripel = anders.
    assert eu._item_id(("pid", "3", "2")) == eu._item_id(("pid", "3", "2"))
    assert eu._item_id(("pid", "3", "2")) != eu._item_id(("pid", "3", "3"))
    # anderer Platz bei gleicher pruefung_id = anders.
    assert eu._item_id(("pid", "3", "2")) != eu._item_id(("pid", "4", "2"))
    # Tripel-Teile eindeutig verbunden: keine String-Kollision.
    assert eu._item_id(("p1", "2", "")) != eu._item_id(("p1", "", "2"))


def test_item_id_skaliert_nicht_mit_elementname():
    # Die Form str(uuid5(NAMENSRAUM, ...)) macht die ID eine Funktion nur von
    # Namensraum + Tripel; sie haengt NOT an Datensatz-Name oder Modell.
    a = eu._item_id(("pid", "0", "1"))
    b = eu.beispiel_bauen(_finding("GO", "0", "1"), "X", "plan", "pid")["id"]
    assert a == b


# --------------------------------------------------------------------------- #
# Ernte-Haken: schreiben (Upsert), filtern, idempotent
# --------------------------------------------------------------------------- #

def test_ernte_legt_ab_und_ist_idempotent():
    cli = FakeClient()
    befunde = [_finding("GO", "0", "1", raw_output="ja"),
               _finding("NO-GO", "1", "1", raw_output="nein")]
    n1 = eu.ernte_von_gegencheck(befunde, "PROMPT", "plan", "pid-1",
                                 client=cli, tracing_an=True)
    assert n1 == 2
    items = cli.datensaetze["ks-pruefurteil-plan"]
    alle = list(eb.beispiele_lesen("ks-pruefurteil-plan", client=cli))
    assert len(alle) == 2
    assert [b["expected"] for b in alle] == [
        {"verdict": "GO", "begruendung": "ja", "begruendung_gekuerzt": False},
        {"verdict": "NO-GO", "begruendung": "nein",
         "begruendung_gekuerzt": False}]
    # Zweiter identischer Lauf: schreibt erneut (Rueckgabe ist die geschrieben
    # Zahl), aber der Upsert nach fester Item-ID laesst die Item-ZAHL gleich.
    n2 = eu.ernte_von_gegencheck(befunde, "PROMPT", "plan", "pid-1",
                                 client=cli, tracing_an=True)
    assert n2 == 2
    assert len(cli.items["ks-pruefurteil-plan"]) == 2
    assert len(eb.beispiele_lesen("ks-pruefurteil-plan", client=cli)) == 2
    # Datensatz selbst bleibt ein Upsert nach Name (zweiter Aufruf = derselbe).
    assert items is cli.datensaetze["ks-pruefurteil-plan"]


def test_dedup_schluessel_enthaelt_pruefung_id():
    cli = FakeClient()
    # Gleiche platz/versuch, ANDERE pruefung_id -> andere Item-ID -> beide
    # muessen landen.
    eu.ernte_von_gegencheck([_finding("GO", "0", "1")], "P", "plan", "pid-A",
                            client=cli, tracing_an=True)
    n = eu.ernte_von_gegencheck([_finding("GO", "0", "1")], "P", "plan", "pid-B",
                                client=cli, tracing_an=True)
    assert n == 1
    ds = cli.items["ks-pruefurteil-plan"]
    assert len(ds) == 2
    ids = set(ds.keys())
    assert eu._item_id(("pid-A", "0", "1")) in ids
    assert eu._item_id(("pid-B", "0", "1")) in ids


def test_nur_saubere_urteile_landen():
    cli = FakeClient()
    befunde = [_finding("GO", "0", "1"), _finding(None, "1", "1"),
               _finding("NO-GO", "1", "2")]
    n = eu.ernte_von_gegencheck(befunde, "P", "audit", "pid-2",
                                client=cli, tracing_an=True)
    assert n == 2  # das None-Urteil faellt raus
    assert len(cli.items["ks-pruefurteil-audit"]) == 2


def test_alle_drei_arten_gehen_mit():
    for art in ("plan", "audit", "kontra"):
        cli = FakeClient()
        n = eu.ernte_von_gegencheck([_finding("GO")], "P", art, "pid",
                                    client=cli, tracing_an=True)
        assert n == 1
        assert ("ks-pruefurteil-%s" % art) in cli.datensaetze


def test_smoke_wird_uebersprungen():
    cli = FakeClient()
    n = eu.ernte_von_gegencheck([_finding("GO")], "P", "smoke", "pid",
                                client=cli, tracing_an=True)
    assert n == 0
    assert cli.item_aufrufe == 0
    assert cli.datensaetze == {}


def test_treue_wird_nicht_geerntet():
    """SYS-ZIELFADEN-01 W5: ein Treue-Lauf traegt kein GO/NO-GO-Urteil --
    `treue` steht in der Adapter-Liste, aber NICHT in URTEIL_ARTEN."""
    assert "treue" not in eu.URTEIL_ARTEN
    cli = FakeClient()
    n = eu.ernte_von_gegencheck([_finding("GO"), _finding("NO-GO", "1")], "P",
                                "treue", "pid", client=cli, tracing_an=True)
    assert n == 0
    assert cli.item_aufrufe == 0
    assert cli.datensaetze == {}


def test_fehlende_pruef_art_uebersprungen():
    cli = FakeClient()
    n = eu.ernte_von_gegencheck([_finding("GO")], "P", None, "pid",
                                client=cli, tracing_an=True)
    assert n == 0
    assert cli.item_aufrufe == 0


# --------------------------------------------------------------------------- #
# fail-open: Tracing aus -> Client wird NICHT beruehrt
# --------------------------------------------------------------------------- #

def test_tracing_aus_ruehrt_client_nicht_an():
    n = eu.ernte_von_gegencheck([_finding("GO")], "P", "plan", "pid",
                                client=BoomClient(), tracing_an=False)
    assert n == 0


def test_tracing_aus_meldet_eine_zeile(capsys):
    """E6a/Router-Urteil K2: Tor aus ist kein stilles Nichts -- genau eine
    stderr-Zeile nennt den fehlenden Schalter, der Client bleibt unberuehrt."""
    n = eu.ernte_von_gegencheck([_finding("GO")], "P", "plan", "pid",
                                client=BoomClient(), tracing_an=False)
    assert n == 0
    err = capsys.readouterr().err
    zeilen = [z for z in err.splitlines() if z.strip()]
    assert len(zeilen) == 1, err
    assert zeilen[0].startswith("[ernte-urteil]"), zeilen[0]
    assert "KS_SPUREN_AN" in zeilen[0], zeilen[0]


def test_tracing_an_meldet_die_aus_zeile_nicht(capsys):
    """Gegenprobe: bei Tor an erscheint die Aus-Zeile nicht."""
    cli = FakeClient()
    eu.ernte_von_gegencheck([_finding("GO")], "P", "plan", "pid",
                            client=cli, tracing_an=True)
    assert "KS_SPUREN_AN" not in capsys.readouterr().err


def test_tracing_weiche_liest_env(monkeypatch):
    monkeypatch.setenv("KS_SPUREN_AN", "true")
    assert eu._tracing_an() is True
    monkeypatch.setenv("KS_SPUREN_AN", "off")
    assert eu._tracing_an() is False
    monkeypatch.delenv("KS_SPUREN_AN", raising=False)
    assert eu._tracing_an() is False


# --------------------------------------------------------------------------- #
# fehlende LANGFUSE-Variablen -> laute Meldung, nur Namen
# --------------------------------------------------------------------------- #

def test_ernte_ohne_variable_wirft_ohne_werte(monkeypatch):
    monkeypatch.setenv("LANGFUSE_BASE_URL", "http://geheim-url.invalid")
    monkeypatch.setenv("LANGFUSE_PUBLIC_KEY", "pk-testwert-123")
    monkeypatch.delenv("LANGFUSE_SECRET_KEY", raising=False)
    with pytest.raises(eb.VoraussetzungFehlt) as exc:
        eu.ernte_von_gegencheck([_finding("GO")], "P", "plan", "pid-fehlt",
                                client=None, tracing_an=True)
    meldung = str(exc.value)
    assert "LANGFUSE_SECRET_KEY" in meldung
    assert "geheim-url" not in meldung
    assert "pk-testwert-123" not in meldung

def test_vergleiche_ohne_variable_wirft(monkeypatch):
    for name in ("LANGFUSE_BASE_URL", "LANGFUSE_PUBLIC_KEY",
                 "LANGFUSE_SECRET_KEY"):
        monkeypatch.delenv(name, raising=False)
    with pytest.raises(eb.VoraussetzungFehlt) as exc:
        eu.vergleiche("plan", "opencode", "m", client=None,
                      rufe_fn=lambda *a: ("", {}))
    assert "LANGFUSE" in str(exc.value)


def test_cmd_run_ohne_variable_endet_mit_exit_2(monkeypatch, capsys):
    for name in ("LANGFUSE_BASE_URL", "LANGFUSE_PUBLIC_KEY",
                 "LANGFUSE_SECRET_KEY"):
        monkeypatch.delenv(name, raising=False)
    args = types.SimpleNamespace(run="opencode:glm-5.2", art="plan")
    ergebnis = eu.cmd_run(args)
    assert ergebnis == 2
    fehlertext = capsys.readouterr().err
    assert fehlertext.startswith("FEHLER:")
    assert "LANGFUSE" in fehlertext


# --------------------------------------------------------------------------- #
# B3 -- Vergleichs-Logik (liest ueber experiment_backend aus dem Datensatz)
# --------------------------------------------------------------------------- #

def _vorbereiteter_client(paare):
    """FakeClient mit einem plan-Datensatz aus (prompt, soll)-Paaren —
    Form `input`/`expected_output` wie bei `experiment_backend`."""
    cli = FakeClient()
    cli.create_dataset(name="ks-pruefurteil-plan")
    for i, (prompt, soll) in enumerate(paare, 1):
        cli.create_dataset_item(
            dataset_name="ks-pruefurteil-plan", id="item-%d" % i,
            input={"prompt": prompt}, expected_output={"verdict": soll},
            metadata={})
    return cli


def test_vergleich_liest_ueber_backend_und_zaehlt_treffer():
    cli = _vorbereiteter_client([("p1", "GO"), ("p2", "NO-GO"), ("p3", "GO")])

    # Attrappe: erste zwei Prompts korrekt, der dritte falsch.
    antworten = {
        "p1": "Analyse ...\nVERDIKT: GO\n",
        "p2": "Es gibt einen Blocker.\nVERDIKT: NO-GO\n",
        "p3": "VERDIKT: NO-GO\n",   # soll waere GO -> Fehltreffer
    }

    def fake_rufe(cli_name, modell, prompt):
        # Sauberer Envelope: adapter_exit UND innerer returncode == 0 (ein echter
        # cli_adapter-Envelope traegt returncode immer, cli_adapter.py:2371).
        return antworten[prompt], {"meta": {"adapter_exit": 0, "returncode": 0}}

    erg = eu.vergleiche("plan", "opencode", "glm-5.2", client=cli,
                        rufe_fn=fake_rufe)
    assert erg["gesamt"] == 3
    assert erg["treffer"] == 2
    assert erg["unparsbar"] == 0
    assert erg["lauf_fehler"] == 0
    assert abs(erg["quote"] - (2 / 3)) < 1e-9


def test_vergleich_zaehlt_unparsbar():
    cli = _vorbereiteter_client([("p1", "GO")])

    def fake_rufe(cli_name, modell, prompt):
        # extract_verdict -> None, aber sauberer Lauf (adapter_exit==0,
        # innerer returncode==0)
        return "kein Urteil im Text", {"meta": {"adapter_exit": 0,
                                                 "returncode": 0}}

    erg = eu.vergleiche("plan", "opencode", "glm-5.2", client=cli,
                        rufe_fn=fake_rufe)
    assert erg["gesamt"] == 1
    assert erg["treffer"] == 0
    assert erg["unparsbar"] == 1
    assert erg["lauf_fehler"] == 0


def test_vergleich_ueberspringt_unvollstaendige_item():
    cli = FakeClient()
    cli.create_dataset(name="ks-pruefurteil-plan")
    cli.create_dataset_item(
        dataset_name="ks-pruefurteil-plan", id="leer",
        input={"prompt": ""},
        expected_output={"verdict": "GO"}, metadata={})
    cli.create_dataset_item(
        dataset_name="ks-pruefurteil-plan", id="ohne_verdict",
        input={"prompt": "p"}, expected_output={}, metadata={})
    cli.create_dataset_item(
        dataset_name="ks-pruefurteil-plan", id="ok",
        input={"prompt": "p_ok"}, expected_output={"verdict": "GO"},
        metadata={})

    def fake_rufe(cli_name, modell, prompt):
        return "VERDIKT: GO\n", {"meta": {"adapter_exit": 0, "returncode": 0}}

    erg = eu.vergleiche("plan", "opencode", "glm-5.2", client=cli,
                        rufe_fn=fake_rufe)
    assert erg["gesamt"] == 1     # nur das vollstaendige Item
    assert erg["treffer"] == 1


def test_vergleich_nutzt_gegencheck_parser():
    # Der Vergleich muss denselben Parser wie der Waechter nehmen.
    import gegencheck as gc
    assert eu._verdikt_aus_modell("VERDIKT: GO") == gc.extract_verdict(
        "VERDIKT: GO")[0]


# --------------------------------------------------------------------------- #
# W-LANGSTACK-E2-URTEIL Fix -- Ernte-Gate: NO-GO aus unsauberem Lauf faellt
# --------------------------------------------------------------------------- #

def test_no_go_aus_rc_fehler_wird_nicht_geerntet():
    # gegencheck honoriert ein NO-GO konservativ auch bei returncode!=0 -- die
    # Ernte muss es selbst verwerfen (kein Soll aus FEHLGESCHLAGENEM Lauf).
    assert eu.beispiel_bauen(_finding("NO-GO", returncode=1), "p", "plan",
                             "x") is None
    cli = FakeClient()
    n = eu.ernte_von_gegencheck([_finding("NO-GO", returncode=1)], "P", "plan",
                                "pid-rc", client=cli, tracing_an=True)
    assert n == 0
    assert cli.item_aufrufe == 0
    assert cli.datensaetze == {}


def test_no_go_aus_abbruch_wird_nicht_geerntet():
    # Zweite Grenze: abbruch_grund gesetzt -> Torso, kein Soll.
    assert eu.beispiel_bauen(
        _finding("NO-GO", abbruch_grund="kontingent_erschoepft"),
        "p", "plan", "x") is None
    # run_status == 'abgebrochen' zieht dieselbe Grenze.
    assert eu.beispiel_bauen(
        _finding("NO-GO", run_status="abgebrochen"), "p", "plan", "x") is None
    cli = FakeClient()
    n = eu.ernte_von_gegencheck(
        [_finding("NO-GO", abbruch_grund="kontingent_erschoepft")],
        "P", "audit", "pid-ab", client=cli, tracing_an=True)
    assert n == 0
    assert cli.item_aufrufe == 0


def test_sauberer_lauf_haelt_gute_befunde():
    # Ein sauberer Lauf (Default) darf NICHT faelschlich gefiltert werden.
    assert eu.beispiel_bauen(_finding("NO-GO"), "p", "plan", "x") is not None
    assert eu.beispiel_bauen(_finding("GO"), "p", "plan", "x") is not None


# --------------------------------------------------------------------------- #
# W-LANGSTACK-E2-URTEIL Fix -- B3: fehlgeschlagener Modell-Lauf zaehlt nicht
# --------------------------------------------------------------------------- #

def test_vergleich_lauf_fehler_nicht_in_gesamt():
    cli = _vorbereiteter_client([("p_ok", "GO"), ("p_fehler", "NO-GO")])

    def fake_rufe(cli_name, modell, prompt):
        if prompt == "p_fehler":
            # Torso aus fehlgeschlagenem Lauf: cli_adapter-Prozess-Exit != 0.
            return "VERDIKT: GO\n", {"meta": {"adapter_exit": 1}}
        return "VERDIKT: GO\n", {"meta": {"adapter_exit": 0, "returncode": 0}}

    erg = eu.vergleiche("plan", "opencode", "glm-5.2", client=cli,
                        rufe_fn=fake_rufe)
    assert erg["gesamt"] == 1          # nur der saubere Lauf
    assert erg["treffer"] == 1
    assert erg["lauf_fehler"] == 1     # der Torso separat gezaehlt
    assert erg["unparsbar"] == 0
    assert abs(erg["quote"] - 1.0) < 1e-9


def test_vergleich_innerer_returncode_fehler_ist_lauf_fehler():
    # DER reproduzierte Re-Audit-Fall: cli_adapter-Prozess-Exit sauber
    # (adapter_exit==0), aber INNERER Modell-Exit gescheitert (returncode==1).
    # Frueher zaehlte das faelschlich als sauberer Treffer -> jetzt lauf_fehler.
    cli = _vorbereiteter_client([("p_innen", "GO")])

    def fake_rufe(cli_name, modell, prompt):
        return "VERDIKT: GO\n", {"meta": {"adapter_exit": 0, "returncode": 1}}

    erg = eu.vergleiche("plan", "opencode", "glm-5.2", client=cli,
                        rufe_fn=fake_rufe)
    assert erg["gesamt"] == 0          # NICHT in gesamt
    assert erg["treffer"] == 0         # NICHT als Treffer
    assert erg["lauf_fehler"] == 1
    assert erg["quote"] == 0.0


def test_vergleich_run_error_ist_lauf_fehler():
    # run_status == "run_error" (cli_adapter.py:2359) bei adapter_exit==0,
    # returncode==0 -> ebenfalls unsauber, kein Treffer.
    cli = _vorbereiteter_client([("p_re", "GO")])

    def fake_rufe(cli_name, modell, prompt):
        return "VERDIKT: GO\n", {"meta": {"adapter_exit": 0, "returncode": 0,
                                          "run_status": "run_error"}}

    erg = eu.vergleiche("plan", "opencode", "glm-5.2", client=cli,
                        rufe_fn=fake_rufe)
    assert erg["gesamt"] == 0
    assert erg["treffer"] == 0
    assert erg["lauf_fehler"] == 1


def test_vergleich_abbruch_grund_ist_lauf_fehler():
    # abbruch_grund gesetzt bei adapter_exit==0, returncode==0 -> Torso.
    cli = _vorbereiteter_client([("p_ab", "GO")])

    def fake_rufe(cli_name, modell, prompt):
        return "VERDIKT: GO\n", {"meta": {"adapter_exit": 0, "returncode": 0,
                                          "abbruch_grund": "kontingent_erschoepft"}}

    erg = eu.vergleiche("plan", "opencode", "glm-5.2", client=cli,
                        rufe_fn=fake_rufe)
    assert erg["gesamt"] == 0
    assert erg["treffer"] == 0
    assert erg["lauf_fehler"] == 1


def test_vergleich_sauberer_lauf_zaehlt_normal():
    # Gegenprobe: adapter_exit==0, returncode==0, kein Abbruch, run_status fehlend
    # -> zaehlt normal (der Fix darf saubere Laeufe nicht faelschlich filtern).
    cli = _vorbereiteter_client([("p_ok", "GO")])

    def fake_rufe(cli_name, modell, prompt):
        return "VERDIKT: GO\n", {"meta": {"adapter_exit": 0, "returncode": 0}}

    erg = eu.vergleiche("plan", "opencode", "glm-5.2", client=cli,
                        rufe_fn=fake_rufe)
    assert erg["gesamt"] == 1
    assert erg["treffer"] == 1
    assert erg["lauf_fehler"] == 0


# --------------------------------------------------------------------------- #
# W1e -- Papier-Text, Commit und Stand im Ernte-Eintrag
# --------------------------------------------------------------------------- #

def _runner(rev="a" * 40, status="", rc_rev=0, rc_status=0, wurzeln=None,
            protokoll=None):
    """wurzeln: {Verzeichnis-Teilstring: Wurzel | None}; Default eine Wurzel."""
    def run(args, verzeichnis):
        if protokoll is not None:
            protokoll.append(list(args))
        if args == ["rev-parse", "--show-toplevel"]:
            for teil, w in (wurzeln or {}).items():
                if teil in str(verzeichnis):
                    return (0, w) if w else (128, "", "fatal: not a git repository")
            return (rc_rev, "/repo/a" if rc_rev == 0 else "")
        if args[0] == "rev-parse":
            return rc_rev, (rev + "\n") if rev else ""
        return rc_status, status
    return run


def _papier(text="# Plan\nText mit Umlaut ä"):
    return [{"name": "PLAN.md", "sha256": "f" * 64, "text": text}]


def _geerntet(cli, art="plan"):
    return list(cli.items_von("ks-pruefurteil-" + art).values())


def test_w1e_sauberer_stand_traegt_papier_commit_voll():
    cli = FakeClient()
    n = eu.ernte_von_gegencheck(
        [_finding("GO")], "PROMPT", "plan", "pid", client=cli,
        tracing_an=True, papier=_papier(), stand_verzeichnis=".",
        git_runner=_runner())
    assert n == 1
    item = _geerntet(cli)[0]
    assert item.input["papier"][0]["text"] == "# Plan\nText mit Umlaut ä"
    assert item.input["papier"][0]["name"] == "PLAN.md"
    assert item.metadata["commit"] == "a" * 40
    assert item.metadata["stand"] == "sauber"
    assert item.metadata["rekonstruierbar"] == "voll"


def test_w1e_unsauberer_stand_markiert_merkmal(capsys):
    cli = FakeClient()
    eu.ernte_von_gegencheck(
        [_finding("NO-GO")], "PROMPT", "plan", "pid", client=cli,
        tracing_an=True, papier=_papier("UNCOMMITTETER NACHTRAG"),
        git_runner=_runner(status=" M plan.md\n?? neu.md\n"))
    item = _geerntet(cli)[0]
    assert item.input["papier"][0]["text"] == "UNCOMMITTETER NACHTRAG"
    assert item.metadata["stand"] == "unsauber"
    assert item.metadata["commit"] == "a" * 40
    assert item.metadata["rekonstruierbar"] == "Stand nur teilweise rekonstruierbar"
    assert "unsauber" in capsys.readouterr().err


def test_w1e_kein_git_ist_unbekannt_mit_merkmal_und_stderr(capsys):
    def kein_git(args, verzeichnis):
        raise FileNotFoundError("git")
    cli = FakeClient()
    eu.ernte_von_gegencheck(
        [_finding("GO")], "PROMPT", "plan", "pid", client=cli,
        tracing_an=True, papier=_papier(), git_runner=kein_git)
    item = _geerntet(cli)[0]
    assert item.metadata["stand"] == "unbekannt"
    assert item.metadata["commit"] is None
    assert item.metadata["rekonstruierbar"] == "Stand nur teilweise rekonstruierbar"
    assert "Stand unbekannt" in capsys.readouterr().err


def test_w1e_kein_repo_rc_ungleich_null_ist_unbekannt(capsys):
    st = eu.stand_ermitteln(".", runner=_runner(rev="", rc_rev=128))
    assert st["stand"] == "unbekannt" and st["commit"] is None
    assert "Stand unbekannt" in capsys.readouterr().err


def test_w1e_ohne_papier_altes_verhalten():
    cli = FakeClient()
    eu.ernte_von_gegencheck([_finding("GO")], "PROMPT", "plan", "pid",
                            client=cli, tracing_an=True,
                            git_runner=_runner())
    item = _geerntet(cli)[0]
    assert item.input == {"prompt": "PROMPT"}
    assert "commit" not in item.metadata and "stand" not in item.metadata
    bsp = eu.beispiel_bauen(_finding("GO"), "P", "plan", "pid")
    assert bsp["input"] == {"prompt": "P"}


def test_w1e_stand_einmal_je_pruefung():
    aufrufe = []

    def zaehl(args, verzeichnis):
        aufrufe.append(args[0])
        return _runner()(args, verzeichnis)
    eu.ernte_von_gegencheck(
        [_finding("GO", "0"), _finding("NO-GO", "1")], "P", "plan", "pid",
        client=FakeClient(), tracing_an=True, papier=_papier(),
        git_runner=zaehl)
    assert aufrufe == ["rev-parse", "rev-parse", "status"]  # Wurzel, HEAD, status


def test_w1e_grosses_papier_ungekuerzt():
    gross = "Zeile 0123456789\n" * 41000   # ~700 KB
    assert len(gross) > 690_000
    cli = FakeClient()
    eu.ernte_von_gegencheck(
        [_finding("GO")], "P", "plan", "pid", client=cli, tracing_an=True,
        papier=_papier(gross), git_runner=_runner())
    assert _geerntet(cli)[0].input["papier"][0]["text"] == gross


def test_w1e_item_id_haengt_nicht_von_papier_oder_stand_ab():
    a = eu.beispiel_bauen(_finding("GO"), "P", "plan", "pid")
    b = eu.beispiel_bauen(_finding("GO"), "P", "plan", "pid",
                          papier=_papier(), stand={"commit": "c", "stand": "sauber",
                                                   "rekonstruierbar": "voll"})
    assert a["id"] == b["id"]


def test_w1e_gegencheck_papier_fuer_ernte_text_und_dekodierfehler(tmp_path, capsys):
    import hashlib
    gc = eu.gegencheck
    gut = tmp_path / "0_gut.md"
    gut.write_bytes("Grüße".encode("utf-8"))
    schlecht = tmp_path / "1_schlecht.md"
    schlecht.write_bytes(bytes([0xFF, 0xFE, 0x00]) + b"bad")
    fass = [{"original_pfad": str(tmp_path / "gut.md"), "lauf_pfad": str(gut),
             "sha256": hashlib.sha256(gut.read_bytes()).hexdigest()},
            {"original_pfad": str(tmp_path / "schlecht.md"),
             "lauf_pfad": str(schlecht),
             "sha256": hashlib.sha256(schlecht.read_bytes()).hexdigest()}]
    erg = gc._papier_fuer_ernte(fass)
    assert erg[0]["text"] == "Grüße" and erg[0]["name"] == "gut.md"
    assert erg[1]["text"] is None and "text_fehler" in erg[1]
    assert "nicht uebernommen" in capsys.readouterr().err


def test_w1e_status_mit_untracked_all():
    prot = []
    eu.stand_ermitteln(".", runner=_runner(protokoll=prot))
    assert ["status", "--porcelain", "--untracked-files=all"] in prot


def test_w1e_text_fehlt_dann_nie_voll():
    papier = [{"name": "A.md", "sha256": "f" * 64, "text": "ok"},
              {"name": "B.md", "sha256": "e" * 64, "text": None,
               "text_fehler": "UnicodeDecodeError: x"}]
    cli = FakeClient()
    eu.ernte_von_gegencheck(
        [_finding("GO")], "P", "plan", "pid", client=cli, tracing_an=True,
        papier=papier, git_runner=_runner())
    item = _geerntet(cli)[0]
    assert item.metadata["stand"] == "sauber"
    assert item.metadata["rekonstruierbar"] == "Stand nur teilweise rekonstruierbar"


def test_w1e_fertiger_stand_hat_vorrang_kein_git_aufruf():
    def boom(args, verzeichnis):
        raise AssertionError("git darf nicht laufen")
    cli = FakeClient()
    eu.ernte_von_gegencheck(
        [_finding("GO")], "P", "plan", "pid", client=cli, tracing_an=True,
        papier=_papier(), git_runner=boom,
        stand={"commit": "c1", "stand": "sauber", "rekonstruierbar": "voll"})
    assert _geerntet(cli)[0].metadata["commit"] == "c1"


def test_w1e_papier_in_anderem_repo_ist_unbekannt(capsys):
    r = _runner(wurzeln={"fremd": "/repo/b", "eigen": "/repo/a"})
    st = eu.stand_ermitteln("/repo/a/eigen", runner=r,
                            papier_pfade=["/repo/b/fremd/PLAN.md"])
    assert st == {"commit": None, "stand": "unbekannt",
                  "rekonstruierbar": "Stand nur teilweise rekonstruierbar"}
    err = capsys.readouterr().err
    assert "/repo/b" in err and "/repo/a" in err


def test_w1e_papier_im_gleichen_repo_oder_ausserhalb_ist_kein_konflikt():
    r = _runner(wurzeln={"eigen": "/repo/a", "tmp": None, "docs": "/repo/a"})
    st = eu.stand_ermitteln("/repo/a/eigen", runner=r,
                            papier_pfade=["/x/tmp/P.md", "/repo/a/docs/Q.md"])
    assert st["stand"] == "sauber" and st["commit"] == "a" * 40


def _runner_papier_fehler(perr, prc=128, exc=None):
    def run(args, verzeichnis):
        if args == ["rev-parse", "--show-toplevel"]:
            if "papierdir" in str(verzeichnis):
                if exc is not None:
                    raise exc
                return prc, "", perr
            return 0, "/repo/a", ""
        if args[0] == "rev-parse":
            return 0, "a" * 40, ""
        return 0, "", ""
    return run


def test_w1e_papier_dir_kein_repo_meldung_ist_ausserhalb():
    st = eu.stand_ermitteln(
        "/repo/a", runner=_runner_papier_fehler(
            "fatal: not a git repository (or any of the parent directories): .git"),
        papier_pfade=["/x/papierdir/P.md"])
    assert st["stand"] == "sauber"


def test_w1e_papier_dir_anderer_git_fehler_ist_unbekannt(capsys):
    for runner in (
            _runner_papier_fehler("fatal: detected dubious ownership "
                                  "(safe.directory)"),
            _runner_papier_fehler("", exc=subprocess_timeout()),
            _runner_papier_fehler("", exc=PermissionError("verweigert"))):
        st = eu.stand_ermitteln("/repo/a", runner=runner,
                                papier_pfade=["/x/papierdir/P.md"])
        assert st == {"commit": None, "stand": "unbekannt",
                      "rekonstruierbar": "Stand nur teilweise rekonstruierbar"}
        assert "Stand unbekannt" in capsys.readouterr().err


def subprocess_timeout():
    import subprocess
    return subprocess.TimeoutExpired("git", 60)

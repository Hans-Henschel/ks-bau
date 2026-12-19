"""E19c 11.14.8: additive Datei-Zellen; netzfreie echte Ablage-Rundlaeufe."""
import json
from pathlib import Path

import ablage_zustand as az
import langfuse_modell_bericht as mb
import modell_hinweise as mh
import pytest

LAUF = "2026-12-04T05:30:12+00:00"
STAND = "2026-12-04"
VON = "2026-11-07"


@pytest.fixture(autouse=True)
def probe_ablage(tmp_path, monkeypatch):
    # Gleicher Weg wie conftest._ablage_ordner_isoliert; gilt auch fuer Kindprozesse.
    monkeypatch.setenv("KS_ABLAGE_ORDNER", str(tmp_path / "ablage_zustand"))


def zelle(modell, k, n, rolle="pruefer-audit", art="audit"):
    return {"modell": modell, "rolle": rolle, "aufgabenart": art,
            "trefferquote": mb.quote(k, n)}


def beispiel():
    # Wörtliche Zahlen aus #3483 Beispiel 1 (nicht neu Wilson-gerundet).
    return [{"modell": m, "rolle": "pruefer-audit", "aufgabenart": "audit",
             "trefferquote": {"k": k, "n": 40, "quote": q, "von": lo, "bis": hi}}
            for m, k, q, lo, hi in [("modell-a", 12, .30, .18, .45),
                                     ("modell-b", 30, .75, .60, .86)]]


def erwartet(z):
    return {"modell": z["modell"], "rolle": z["rolle"], "engine_rolle": "pruefer",
            "aufgabenart": z["aufgabenart"],
            **{f: z["trefferquote"][f] for f in ("k", "n", "von", "bis")}}


def schreiben(hinweise, **kwargs):
    assert mh.schreibe(hinweise, STAND, VON, STAND, 30, lauf_um=LAUF, **kwargs)
    return az.lies(mh.DATEI)


def test_T_HZ_01_zellen_fuer_datei():
    # Faengt falsche Rollen, Verlust kleiner n, None-Quote und instabile Reihenfolge.
    zs = [zelle("z", 4, 5), zelle("a", 30, 40),
          zelle("b", 1, 5, art="plan"), zelle("t", 4, 5, "treue"),
          zelle("k", 30, 40, "kontra"), zelle("p", 2, 5, "pruefer-plan"),
          zelle("g", 2, 5, "pruefer"), zelle("leer", 0, 0)]
    zs += [zelle(r, 30, 40, r) for r in ("messung", "smoke", "bauer")]
    soll = [erwartet(z) for z in sorted(zs[:7],
            key=lambda z: (z["rolle"], z["aufgabenart"], z["modell"]))]
    vorher = json.dumps(zs)
    assert zs[7]["trefferquote"]["quote"] is None
    assert mh.zellen_fuer_datei(zs) == soll
    assert mh.zellen_fuer_datei(list(reversed(zs))) == soll
    assert json.dumps(zs) == vorher


def test_T_HZ_02_schreibe_ohne_zellen_wie_bisher():
    # Faengt Altlast-Zellen beim anschliessenden alten Aufruf.
    basis = {"stand": STAND, "lauf_um": LAUF, "von": VON, "bis": STAND,
             "min_faelle": 30, "hinweise": []}
    assert schreiben([], zellen=None) == basis
    zs = [erwartet(zelle("a", 4, 5))]
    assert schreiben([], zellen=zs) == {**basis, "zellen": zs}
    assert schreiben([]) == basis
    assert schreiben([], zellen=[]) == {**basis, "zellen": []}
    assert json.loads(Path(az.pfad(mh.DATEI)).read_text(encoding="utf-8"))["schema"] == 1


def test_T_HZ_03_bericht_lauf_schreibt_zellen(monkeypatch, capsys):
    # Echte main -> schreibe -> aendere; nur das Netz (Bericht) ist ersetzt.
    zs = beispiel() + [zelle("klein", 6, 12)]
    def bericht(*args, **kwargs):
        assert kwargs["kosten_lesen"] is False
        return {"zellen": zs, "fenster": {"heute": STAND, "von": VON, "bis": STAND}}
    monkeypatch.setattr(mb, "bericht", bericht)
    assert mb.main(["--json", "--hinweise-schreiben", "--ohne-kosten"]) == 0
    daten = az.lies(mh.DATEI)
    assert daten["zellen"] == [erwartet(z) for z in [zs[2], zs[0], zs[1]]]
    assert json.dumps(daten["hinweise"], ensure_ascii=False) == GOLDEN
    err = capsys.readouterr().err
    assert "Hinweise: 2 geschrieben" in err
    assert "3 Zellen" in err


def test_T_HZ_04_berechne_unveraendert():
    # Golden aus unveraendertem Code vor Bau; Byte- und Zeichenvergleich.
    zs = beispiel()
    hs = mh.berechne(zs, 30)
    assert json.dumps(hs, ensure_ascii=False).encode("utf-8") == GOLDEN.encode("utf-8")
    schreiben(hs)
    kandidaten = [{"model": "modell-a"}, {"model": "modell-b"}]
    alt = mh.zeilen(kandidaten, "pruefer", "[test]")
    assert len(alt) == 2
    schreiben(hs, zellen=[erwartet(z) for z in zs])
    assert mh.zeilen(kandidaten, "pruefer", "[test]") == alt


def test_T_HZ_05_alte_quelle_liest_zellen(monkeypatch):
    # Router-Entscheid E19c: alter Leser braucht auch seine alte Prüfung.
    # Neuer Pflichtvertrag bleibt strikt (T-MH-32); keine Schema-Aufweichung.
    import sys
    import types

    alt_modul = types.ModuleType('cockpit_erzeuger')
    # Vertrauenswuerdige, unten eingefrorene Repository-Fixture, keine Fremdeingabe.
    exec(compile(ALTE_PRUEFUNG, 'cockpit_erzeuger@28b87be69b', 'exec'), alt_modul.__dict__)  # noqa: S102
    monkeypatch.setitem(sys.modules, 'cockpit_erzeuger', alt_modul)
    # Eingefrorene ganze Funktion @28b87be69b, kein Nachbau des pruefe-Ausdrucks.
    namespace = {"Path": Path}
    # Vertrauenswuerdige, unten eingefrorene Repository-Fixture, keine Fremdeingabe.
    exec(compile(ALTE_QUELLE, "cockpit_quellen@28b87be69b", "exec"), namespace)  # noqa: S102
    quelle = namespace["modell_hinweise"]
    zs = beispiel()
    hs = mh.berechne(zs, 30)
    schreiben(hs)
    alt = quelle()
    assert alt["anzahl"] == 2 and alt["anzahl_paare"] == 1
    schreiben(hs, zellen=[erwartet(z) for z in zs])
    assert quelle() == alt


def test_T_HZ_06_groesse(capsys, record_property):
    # D3: Audit 14/9, Plan 12/8, Kontra 10/2, Treue 9/2 (gesamt/n>=30).
    zs = []
    for rolle, art, gesamt, gross in [("pruefer-audit", "audit/pruefung", 14, 9),
            ("pruefer-plan", "plan/pruefung", 12, 8),
            ("kontra", "kontra/pruefung", 10, 2), ("treue", "treue/pruefung", 9, 2)]:
        for i in range(gesamt):
            n = 40 if i < gross else 12
            zs.append(zelle(f"anbieter/modell-{i:02d}", n if i % 2 else 0, n, rolle, art))
    schreiben(mh.berechne(zs, 30), zellen=mh.zellen_fuer_datei(zs))
    daten = az.lies(mh.DATEI)
    assert len(daten["zellen"]) == 45
    assert sum(z["n"] >= 30 for z in daten["zellen"]) == 21
    groesse = Path(az.pfad(mh.DATEI)).stat().st_size
    record_property("datei_bytes", groesse)
    with capsys.disabled():
        print(f"T-HZ-06: {groesse} Byte; Soll <64 KB (11.14.8, BAUCH-Messbefund)")
    assert groesse < 64 * 1024


# Golden captured before any production change, #3483 Beispiel 1.
GOLDEN = '[{"art": "abfall", "modell": "modell-a", "rolle": "pruefer-audit", "engine_rolle": "pruefer", "aufgabenart": "audit", "k": 12, "n": 40, "von": 0.18, "bis": 0.45, "gegen": [{"modell": "modell-b", "quote": 0.75, "von": 0.6, "bis": 0.86, "n": 40}]}, {"art": "heraus", "modell": "modell-b", "rolle": "pruefer-audit", "engine_rolle": "pruefer", "aufgabenart": "audit", "k": 30, "n": 40, "von": 0.6, "bis": 0.86, "gegen": [{"modell": "modell-a", "quote": 0.3, "von": 0.18, "bis": 0.45, "n": 40}]}]'

# Whole old consumer function, frozen from git 28b87be69b.
ALTE_QUELLE = 'def modell_hinweise():\n    """E19 §11.3: nur die Hinweis-Ablage lesen; Reihenfolge unverändert."""\n    import ablage_zustand as az\n    import modell_hinweise as mh\n    from cockpit_erzeuger import ISO, TAG, ZAHL, pruefe, schema_pruefen\n\n    if not Path(az.pfad(mh.DATEI)).is_file():\n        raise OSError("modell_hinweise.json fehlt: der tägliche Lauf ks-modell-hinweise hat noch nie geschrieben")\n    meldungen = []\n    e = az.lies(mh.DATEI, meldungen.append)\n    if not e:\n        raise ValueError("; ".join(meldungen) or "modell_hinweise.json: leeres eintraege-Objekt")\n    # Datei ist eine Systemgrenze: vor Quotentext und Division Typen prüfen.\n    pruefe(e, {"lauf_um": ISO, "stand": TAG, "von": TAG, "bis": TAG,\n        "min_faelle": int, "hinweise": [{"art": ("abfall", "heraus"), "modell": str,\n            "rolle": str, "aufgabenart": str, "k": int, "n": int, "von": ZAHL, "bis": ZAHL,\n            "gegen": [{"modell": str, "quote": ZAHL, "von": ZAHL, "bis": ZAHL, "n": int}]}]})\n    hinweise = []\n    for h in e["hinweise"]:\n        if h["n"] == 0:\n            raise ValueError("modell_hinweise: n darf nicht null sein")\n        hinweise.append({"richtung": {"abfall": "faellt_ab", "heraus": "ragt_heraus"}[h["art"]],\n            **{k: h[k] for k in ("modell", "rolle", "aufgabenart", "k", "n")},\n            "treffer": mh._quote({**h, "quote": h["k"] / h["n"]}),\n            "gegen": [{"modell": g["modell"], "treffer": mh._quote(g), "n": g["n"]} for g in h["gegen"]]})\n    # E19b §11.13 Z1/Z6: nur Darstellungsstruktur, keine Kandidaten-Sortierung.\n    from fractions import Fraction\n\n    woerter = {"pruefer-audit": "Audit-Prüfung", "pruefer-plan": "Plan-Prüfung",\n               "kontra": "Kontra-Prüfung", "treue": "Treue-Prüfung", "pruefer": "Prüfung"}\n    modelle, namen, arten, paarschluessel = {}, {}, {}, {}\n\n    def seite(rolle, art, modell, k, n, treffer):\n        if n < e["min_faelle"] or n <= 0 or not 0 <= k <= n:\n            raise ValueError("modell_hinweise: unglaubwürdige Paar-Zahlen")\n        schluessel = rolle, art, modell\n        if schluessel in modelle and (modelle[schluessel]["k"], modelle[schluessel]["n"]) != (k, n):\n            raise ValueError("modell_hinweise: widersprüchliche Zahlen desselben Modells in einer Zelle")\n        modelle[schluessel] = {"modell": modell, "k": k, "n": n, "treffer": treffer}\n        namen.setdefault(rolle, {})[modell] = modell.rsplit("/", 1)[-1]\n        arten.setdefault(rolle, {})[art] = None\n        return modelle[schluessel]\n\n    for h, roh in zip(hinweise, e["hinweise"], strict=True):\n        r, a = h["rolle"], h["aufgabenart"]\n        selbst = seite(r, a, h["modell"], h["k"], h["n"], h["treffer"])\n        for g, rg in zip(h["gegen"], roh["gegen"], strict=True):\n            n = g["n"]\n            k = round(rg["quote"] * n)\n            # §11.13.4: Gegenquote muss auf eine ganze Zahl bestätigter Fälle passen.\n            if n <= 0 or abs(k / n - rg["quote"]) > 1e-9:\n                raise ValueError("modell_hinweise: widersprüchliche Gegenquote")\n            andere = seite(r, a, g["modell"], k, n, g["treffer"])\n            stark, schwach = (andere, selbst) if h["richtung"] == "faellt_ab" else (selbst, andere)\n            key = r, a, schwach["modell"], stark["modell"]\n            paarschluessel.setdefault(key, (stark, schwach))\n\n    def kurz(rolle, modell):\n        name = namen[rolle][modell]\n        return name if list(namen[rolle].values()).count(name) == 1 else modell\n\n    def rollenwort(rolle, art):\n        wort = woerter.get(rolle, rolle)\n        return wort + (f" ({art})" if len(arten[rolle]) > 1 else "")\n\n    def prozente(stark, schwach):\n        oben, unten = stark["k"] / stark["n"] * 100, schwach["k"] / schwach["n"] * 100\n        stellen = 1 if f"{oben:.0f}" == f"{unten:.0f}" else 0\n        return round(oben, stellen), round(unten, stellen), f"{oben:.{stellen}f}", f"{unten:.{stellen}f}"\n\n    paare, zellen = [], {}\n    for r in namen:  # Gruppierung nach Rolle; innerhalb Dateireihenfolge, kein Ranking.\n        for (rolle, art, _, _), (stark, schwach) in paarschluessel.items():\n            if rolle != r:\n                continue\n            po, pu, so, su = prozente(stark, schwach)\n            wort = rollenwort(r, art)\n            s, w = ({**m, "kurz": kurz(r, m["modell"]), "prozent": p}\n                    for m, p in ((stark, po), (schwach, pu)))\n            paare.append({"rolle": r, "rolle_wort": woerter.get(r, r), "aufgabenart": art, "staerker": s, "schwaecher": w,\n                "satz": f\'{wort}: {s["kurz"]} wurde öfter bestätigt als {w["kurz"]} ({so} % gegen {su} % bestätigte Funde).\'})\n            zelle = zellen.setdefault((r, art), {"paare": 0, "modelle": {}})\n            zelle["paare"] += 1\n            for m in (s, w):\n                zelle["modelle"].setdefault(m["modell"], {k: m[k] for k in ("modell", "kurz", "k", "n")})\n    rollen = []\n    for (r, a), z in zellen.items():\n        ms = list(z["modelle"].values())\n        quote = lambda m: Fraction(m["k"], m["n"])\n        hoch, tief = max(map(quote, ms)), min(map(quote, ms))\n        hs, ts = ([m for m in ms if quote(m) == q] for q in (hoch, tief))\n        po, pu, so, su = prozente(hs[0], ts[0])\n\n        def liste(ms):\n            ns = [m["kurz"] for m in ms]\n            return ns[0] if len(ns) == 1 else ", ".join(ns[:-1]) + " und " + ns[-1]\n\n        wort, n = rollenwort(r, a), z["paare"]\n        unterschied = "1 deutlicher Unterschied" if n == 1 else f"{n} deutliche Unterschiede"\n        rollen.append({"rolle": r, "rolle_wort": woerter.get(r, r), "aufgabenart": a, "anzahl_paare": n,\n            "hoechste": {"prozent": po, "modelle": hs}, "niedrigste": {"prozent": pu, "modelle": ts},\n            "satz": f\'{wort}: {unterschied} · höchste Bestätigungsquote: {liste(hs)} ({so} %) · niedrigste: {liste(ts)} ({su} %)\'})\n    daten = {**{k: e[k] for k in ("lauf_um", "stand", "von", "bis", "min_faelle")},\n             "anzahl": len(hinweise), "hinweise": hinweise, "paare": paare,\n             "anzahl_paare": len(paare), "rollen": rollen, "anzahl_rollen": len(rollen)}\n    schema_pruefen("modell_hinweise", daten)\n    return daten'


# Old validation, verbatim source spans from cockpit_erzeuger.py @28b87be69b.
# Only SCHEMATA["modell_hinweise"] is retained; functions are complete.
ALTE_PRUEFUNG = 'import math\n\nfrom datetime import date, datetime\n\nISO, TAG = "ISO", "TAG"\n\nZAHL = (float, int)\n\nMH_MODELL = {"modell": str, "kurz": str, "k": int, "n": int}\n\nMH_SEITE = {**MH_MODELL, "prozent": ZAHL, "treffer": str}\n\nMH_EXTREM = {"prozent": ZAHL, "modelle": [MH_MODELL]}\n\nSCHEMATA = {\n    "modell_hinweise": {"lauf_um": ISO, "stand": TAG, "von": TAG, "bis": TAG,\n        "min_faelle": int, "anzahl": int, "hinweise": [{\n            "richtung": ("faellt_ab", "ragt_heraus"), "modell": str, "rolle": str,\n            "aufgabenart": str, "k": int, "n": int, "treffer": str,\n            "gegen": [{"modell": str, "treffer": str, "n": int}]}],\n        "anzahl_paare": int, "paare": [{"rolle": str, "rolle_wort": str, "aufgabenart": str,\n            "staerker": MH_SEITE, "schwaecher": MH_SEITE, "satz": str}],\n        "anzahl_rollen": int, "rollen": [{"rolle": str, "rolle_wort": str, "aufgabenart": str,\n            "anzahl_paare": int, "hoechste": MH_EXTREM, "niedrigste": MH_EXTREM, "satz": str}]},\n}\n\ndef pruefe(wert, schema, ort="daten"):\n    """Strikte Typen (bool ist keine Zahl), endliche Zahlen, zonierte ISO-Zeiten."""\n    if isinstance(schema, tuple):\n        for variante in schema:\n            try:\n                pruefe(wert, variante, ort)\n                return\n            except ValueError:\n                continue\n        raise ValueError(f"{ort}: kein erlaubter Wert/Typ")\n    if isinstance(schema, dict):\n        if type(wert) is not dict:\n            raise ValueError(f"{ort}: Objekt erwartet")\n        if str in schema:\n            for k, v in wert.items():\n                pruefe(k, str, ort)\n                pruefe(v, schema[str], f"{ort}.{k}")\n        else:\n            for k, s in schema.items():\n                if k not in wert:\n                    raise ValueError(f"{ort}.{k}: Pflichtfeld fehlt")\n                pruefe(wert[k], s, f"{ort}.{k}")\n    elif isinstance(schema, list):\n        if type(wert) is not list:\n            raise ValueError(f"{ort}: Liste erwartet")\n        for i, v in enumerate(wert):\n            pruefe(v, schema[0], f"{ort}[{i}]")\n    elif schema == ISO:\n        if not isinstance(wert, str):\n            raise ValueError(f"{ort}: ISO-Text erwartet")\n        zeit = datetime.fromisoformat(wert.replace("Z", "+00:00"))\n        if zeit.utcoffset() is None:\n            raise ValueError(f"{ort}: Zeitzone fehlt")\n    elif schema == TAG:\n        if not isinstance(wert, str) or date.fromisoformat(wert).isoformat() != wert:\n            raise ValueError(f"{ort}: Datum erwartet")\n    elif isinstance(schema, type):\n        if type(wert) is not schema:\n            raise ValueError(f"{ort}: {schema.__name__} erwartet")\n        if schema in (float, int) and not math.isfinite(wert):\n            raise ValueError(f"{ort}: Zahl nicht endlich")\n    elif wert != schema:\n        raise ValueError(f"{ort}: {schema!r} erwartet")\n\ndef schema_pruefen(quelle, daten):\n    if quelle == "tests_quarantaene" and "defekte_anzahl" in daten:\n        pruefe(daten, {"defekte_anzahl": int, "defekte_zeilen": [int], "hinweise": [str]})\n        if daten["defekte_anzahl"] != len(daten["defekte_zeilen"]) or len(daten["hinweise"]) != daten["defekte_anzahl"]:\n            raise ValueError("Quarantäne: widersprüchliche Defekt-Hinweise")\n        if daten["defekte_anzahl"] and not (daten["datei_zeilen"] or daten["test_zeilen"]):\n            raise ValueError("Quarantäne: keine lesbare Zeile; " + "; ".join(daten["hinweise"]))\n    pruefe(daten, SCHEMATA[quelle])\n    if quelle == \'langfuse\' and \'zahlen\' in daten:\n        pruefe(daten[\'zahlen\'], dict, \'langfuse.zahlen\')\n        for name, block in daten[\'zahlen\'].items():\n            ort = \'langfuse.zahlen.\' + name\n            pruefe(block, dict, ort)\n            if (\'fehler\' in block) == (\'daten\' in block):\n                raise ValueError(ort + \': genau Daten oder Fehler erwartet\')\n            if \'fehler\' in block:\n                pruefe(block, {\'fehler\': str}, ort)\n                if not block[\'fehler\']:\n                    raise ValueError(ort + \': leerer Fehler\')\n            else:\n                pruefe(block, {\'daten\': [dict]}, ort)\n        pruefe(daten[\'kacheln\'], dict, \'langfuse.kacheln\')\n        for name, k in daten[\'kacheln\'].items():\n            pruefe(k, {\'text\': str, \'fehler\': str, \'nicht_lieferbar\': bool, \'zeilen\': [dict]},\n                   \'langfuse.kacheln.\' + name)\n    if quelle == "tickets" and "kommentare_eingeschraenkt" in daten:\n        pruefe(daten["kommentare_eingeschraenkt"], bool)\n        if daten["kommentare_eingeschraenkt"]:\n            for ticket in daten["zuletzt"]:\n                if {"wartet-auf-hans", "halte-offen", "laeuft"}.intersection(ticket["marken"]):\n                    continue  # E8: aktive Tickets behalten ihre Kommentare.\n                if not ticket.get("kommentare_hinweis") or ticket["kommentare"]:\n                    raise ValueError("E8: ausgelassene Kommentare brauchen sichtbaren Hinweis")\n    if quelle == "modell_hinweise":\n        if daten["anzahl"] != len(daten["hinweise"]) or daten["von"] > daten["bis"]:\n            raise ValueError("modell_hinweise: Anzahl oder Fenster widersprüchlich")\n        for h in daten["hinweise"]:\n            if h["k"] > h["n"] or h["n"] < daten["min_faelle"] or not h["gegen"]:\n                raise ValueError("modell_hinweise: unglaubwürdige Hinweis-Zeile")\n        paare, rollen = daten["paare"], daten["rollen"]\n        if (daten["anzahl_paare"] != len(paare) or daten["anzahl_rollen"] != len(rollen)\n                or (daten["hinweise"] and not paare)\n                or sum(r["anzahl_paare"] for r in rollen) != len(paare)):\n            raise ValueError("modell_hinweise: widersprüchliche Paar-/Rollenzahl")\n        from fractions import Fraction\n\n        zellen, schluessel = {}, set()\n        for p in paare:\n            s, w = p["staerker"], p["schwaecher"]\n            key = p["rolle"], p["aufgabenart"], s["modell"], w["modell"]\n            if key in schluessel or not p["satz"].strip():\n                raise ValueError("modell_hinweise: doppeltes oder leeres Paar")\n            schluessel.add(key)\n            if any(m["n"] < daten["min_faelle"] or m["n"] <= 0 or not 0 <= m["k"] <= m["n"] for m in (s, w)):\n                raise ValueError("modell_hinweise: unglaubwürdige Paar-Zeile")\n            if s["k"] * w["n"] <= w["k"] * s["n"]:\n                raise ValueError("modell_hinweise: stärker muss strikt größere Quote haben")\n            z = zellen.setdefault((p["rolle"], p["aufgabenart"]), {"paare": 0, "modelle": {}})\n            z["paare"] += 1\n            for m in (s, w):\n                zahl = m["k"], m["n"]\n                if m["modell"] in z["modelle"] and z["modelle"][m["modell"]] != zahl:\n                    raise ValueError("modell_hinweise: widersprüchliche Modellzahlen")\n                z["modelle"][m["modell"]] = zahl\n        for h in daten["hinweise"]:\n            z = zellen.get((h["rolle"], h["aufgabenart"]))\n            if z is None or z["modelle"].get(h["modell"]) != (h["k"], h["n"]):\n                raise ValueError("modell_hinweise: Paarzahlen widersprechen dem Hinweis")\n        gesehen = set()\n        for r in rollen:\n            key = r["rolle"], r["aufgabenart"]\n            if key in gesehen or key not in zellen or not r["satz"].strip():\n                raise ValueError("modell_hinweise: doppelte/fremde oder leere Rolle")\n            gesehen.add(key)\n            z = zellen[key]\n            if r["anzahl_paare"] != z["paare"]:\n                raise ValueError("modell_hinweise: Paarzahl der Rolle widersprüchlich")\n            quoten = {m: Fraction(k, n) for m, (k, n) in z["modelle"].items()}\n            if max(quoten.values()) <= min(quoten.values()):\n                raise ValueError("modell_hinweise: höchste Quote muss strikt größer sein")\n            for name, extrem in (("hoechste", max(quoten.values())), ("niedrigste", min(quoten.values()))):\n                ms = r[name]["modelle"]\n                if not ms or [m["modell"] for m in ms] != [m for m, q in quoten.items() if q == extrem]:\n                    raise ValueError("modell_hinweise: fehlendes oder falsches Quoten-Extrem")\n                for m in ms:\n                    if (m["k"], m["n"]) != z["modelle"][m["modell"]]:\n                        raise ValueError("modell_hinweise: Rollen-Modellzahlen widersprüchlich")\n        if gesehen != set(zellen):\n            raise ValueError("modell_hinweise: Rolle fehlt")\n    if quelle == "mutation_trend":\n        from mutation_trend import FENSTER  # nicht neu getippt (Audit R1)\n        gezeigt = sum(z["im_fenster"] + z["aelter"] for z in daten["ziele"])\n        if daten["zeilen_gesamt"] != gezeigt or any(z["im_fenster"] != len(z["eintraege"]) for z in daten["ziele"]):\n            raise ValueError("mutation_trend: Zeilenzahlen widersprechen sich")\n        if any(z["im_fenster"] > FENSTER for z in daten["ziele"]):\n            raise ValueError("mutation_trend: im_fenster größer als das Fenster")\n        datums = [e["datum"] for z in daten["ziele"] for e in z["eintraege"]]\n        if (daten["juengste_zeile"] is None) != (daten["zeilen_gesamt"] == 0) or (\n                datums and daten["juengste_zeile"] != max(datums)):\n            raise ValueError("mutation_trend: juengste_zeile passt nicht zu den Zeilen")\n        for z in daten["ziele"]:\n            for e in z["eintraege"]:\n                if e["status"] != "ok" and (e["quote_text"] != "–" or any(\n                        e[k] is not None for k in ("mutanten", "getoetet", "ueberlebt", "zeitueberschreitung", "fehler"))):\n                    raise ValueError("mutation_trend: status != ok mit Zahlen")\n    if quelle == \'tafel\':\n        from cockpit_quellen import tafel_konstanten\n        k = tafel_konstanten()\n        if [r[\'schluessel\'] for r in daten[\'stellungen\']] != list(k[\'SCHLUESSEL\']):\n            raise ValueError(\'tafel: Schalter fehlen, doppelt oder falsche Reihenfolge\')\n        if daten[\'fest_an\'] != list(k[\'FESTE_SCHLUESSEL\']):\n            raise ValueError(\'tafel: feste Halte weichen vom Bestand ab\')\n    if quelle == "halte":\n        if daten["nicht_lesbar"] or len(daten["handgriffe"]) + len(daten["protokolle"]) != daten["offen_gesamt"]:\n            raise ValueError("halte: unlesbare Zeilen oder Teilzahlen != offen_gesamt")\n    if quelle == "wartende" and daten["anzahl"] != len(daten["eintraege"]):\n        raise ValueError("wartende: Teilzahl != anzahl")\n    if quelle == "wiedervorlagen" and (daten["faellig"] != len(daten["eintraege"])\n            or sum(daten["nach_quelle"].values()) != daten["faellig"]):\n        raise ValueError("wiedervorlagen: Teilzahlen != faellig")\n    if quelle == "tests_ci" and sum(daten["zaehlung"].values()) != len(daten["laeufe"]):\n        raise ValueError("tests_ci: Zaehlung != Laeufe")\n    if quelle == "routinen":\n        h = daten["handlungsbedarf"]\n        ampel = "gelb" if h or daten["ausgeblieben"] or daten["verspaetet_offen"] else "gruen"\n        if any(e["art"] in ("fehler", "kein_ergebnis") for e in h):\n            ampel = "rot"\n        if daten["gesamt_ampel"] != ampel or daten["anzahl_routinen"] != len(daten["routinen"]):\n            raise ValueError("routinen: Gesamt-Ampel/Anzahl widerspricht E21")\n        routinen_kartendaten_pruefen(daten)\n'

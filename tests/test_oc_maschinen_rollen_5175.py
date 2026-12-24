"""5175 T7: Adapter-Rollen und Meldeschranke teilen eine Rollen-Quelle."""


def test_t5175_7_adapter_rollen_an_eine_menge_gebunden(monkeypatch):
    # V5: kein Lastlauf; nur deterministische Importe/Mengen, Auftrag begrenzt lokale Testauswahl.
    import sys
    from pathlib import Path

    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts"))
    vorher = set(sys.modules)
    try:
        import cli_adapter
        import gegencheck
        import oc_sitzung_art

        rollen = getattr(oc_sitzung_art, "OC_MASCHINEN_ROLLEN", None)
        assert isinstance(rollen, frozenset), "eine unveraenderliche Rollen-Quelle fehlt"
        assert rollen == frozenset({cli_adapter.OC_MASCHINEN_ROLLE, gegencheck.PRUEFER_ROLLE})
        assert rollen.isdisjoint({"ks-ticket", "ks-steuer", "build"})
    finally:
        # H4: auch die erstmals importierten Module gehoeren zum rueckzubauenden Zustand.
        for name in set(sys.modules) - vorher:
            sys.modules.pop(name, None)

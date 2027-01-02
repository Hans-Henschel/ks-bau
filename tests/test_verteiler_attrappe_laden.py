"""#6512: Vorbereitung bindet echtes atomar, ohne Einreichen oder Worker-Start."""
from functools import lru_cache

from scripts import verteiler as v
from scripts import verteiler_worker as w
from tests import test_verteiler as vorlage

welt = vorlage.welt


def test_6512_welt_laedt_die_attrappe_vor_jeder_stoerung(monkeypatch, request):
    # Eigener Cache: weder ein vorheriger Test noch dieser veraendert den geteilten Cache.
    monkeypatch.setattr(v, "_liste_laden", lru_cache(maxsize=None)(v._liste_laden.__wrapped__))
    echt = w.atomar
    request.getfixturevalue("welt")

    def gestoert(*args, **kwargs):
        raise OSError("absichtliche Stoerung nach der Vorbereitung")

    monkeypatch.setattr(w, "atomar", gestoert)
    assert v._liste().atomar is echt

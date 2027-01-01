"""Stations-Tafel des Bau-Graphen (SYS-GRAPH-PFLEGE-01 E1): reine Daten + Aufloesung.

Der Graph faehrt einen Teil, den der Aufrufer beim Start nennt (`--von`,
`--bis`; ohne Angabe alles). Diese Datei kennt nur die acht Stationen, ihre
Knoten und was technisch mitzugeben ist. Welcher Teil wann gilt, steht
ausserhalb in den Regeln (`regeln/vor-jedem-bau-schritt-ueberhaupt/regel_bau_weg_ticket_graph_2026-11-15_ticket-1978.md` §3.2) — hier nicht.

Die Station plan braucht neben Plan-Auftrag und Plan-Dokument auch
`--build-cli` und `--build-model`, weil `plandoc_node` das Plan-Modell ueber
die Bau-CLI startet.

Importiert nichts aus dem Graphen: Starter und Graph lesen dieselbe Tafel,
der Starter ohne den Graphen zu laden.

Oeffentlich: `teil_pruefen(von, bis, angaben, schalter)` — Pruefung vor dem
Lauf, Aufloesung und Melde-Zeile in einem Aufruf; Fehler als `TeilFehler`.
"""
from __future__ import annotations

from typing import Mapping, Optional

#: Die acht Stationen in Lauf-Reihenfolge (Knoten-Kette des Graphen).
STATIONEN = ("plan", "kontra", "treue", "gegencheck", "bau", "test",
             "pruefung", "landung")

#: Station -> Graph-Knoten in Lauf-Reihenfolge. Der erste Knoten ist der
#: Einstieg der Station. `plan_node` (Bauplatz) laeuft immer und gehoert zu
#: keiner Station, ebenso `eskalation_node` und `abbruch_node`.
STATION_KNOTEN = {
    "plan": ("plandoc_node",),
    "kontra": ("kontra_node",),
    "treue": ("treue_node", "antwort_halt_node"),
    "gegencheck": ("gegencheck_node",),
    "bau": ("build_node", "uebernahme_node", "commit_node"),
    "test": ("test_node",),
    "pruefung": ("pruefen_node",),
    "landung": ("abschluss_node",),
}

#: Was technisch mitzugeben ist: Station -> ((Feld, Starter-Schalter), ...).
#: `plan` braucht seine Angaben nur, wenn `--plan-auftrag` gesetzt ist (ohne
#: Auftrag laeuft die Station nicht). Laufzeit-Voraussetzungen (Arbeitsbaum
#: sauber, eigener Commit auf dem Zweig, `Uebergabe.md` bei der Landung)
#: prueft der Graph im Lauf, nicht diese Tafel.
MITGABE = {
    # plandoc_node ruft build.py mit --cli/--model (Plan-Schreiben).
    "plan": (("plan_auftrag", "--plan-auftrag"), ("plan_doc", "--plan-doc"),
             ("build_cli", "--build-cli"), ("build_model", "--build-model")),
    "kontra": (("plan_doc", "--plan-doc"), ("native", "--native")),
    "treue": (("konzept_doc", "--konzept-doc"),
              ("hauptplan_doc", "--hauptplan-doc"), ("native", "--native")),
    "gegencheck": (("plan_doc", "--plan-doc"), ("native", "--native")),
    "bau": (("build_cli", "--build-cli"), ("build_model", "--build-model"),
            ("build_task_file", "--build-task-file"),
            ("build_out_dir", "--build-out-dir")),
    "test": (("test_path", "--test-path"),),
    # #5342: `_audit_start()` in scripts/gegencheck.py verlangt Bau-Modell und
    # Plan-Papier; ohne sie braeche der Lauf erst in der Pruef-Station ab.
    "pruefung": (("plan_doc", "--plan-doc"), ("build_model", "--build-model"),
                 ("prompt_file", "--prompt-file"), ("native", "--native")),
    "landung": (),
}

# Bedingte Mitgaben: nur der Starter erzwingt das Plan-Modell. Der direkte
# Graph-Aufruf bleibt optional (E8); beide Wege transportieren dieselben Felder.
PLAN_MODELL_MITGABE = (("plan_modell", "--plan-modell"),
                       ("plan_modell_grund", "--plan-modell-grund"))


def plan_modell_fehler(angaben, *, pruefung_laeuft=False):
    """Form und Widerspruch immer pruefen; Pflicht nur beim Starter."""
    modell = angaben.get("plan_modell")
    grund = angaben.get("plan_modell_grund")
    auftrag = angaben.get("plan_auftrag")
    if modell is not None and (not isinstance(modell, str) or not modell.strip()):
        return "--plan-modell braucht MODELL oder keins."
    if modell == "keins":
        if not isinstance(grund, str) or not grund.strip():
            return "--plan-modell keins braucht --plan-modell-grund im Wortlaut."
    elif grund is not None:
        return "--plan-modell-grund ist nur mit --plan-modell keins zulässig."
    if auftrag and modell is not None:
        autor = angaben.get("plandoc_schreibmodell") or angaben.get("build_model")
        if modell != autor:
            return "--plan-modell widerspricht dem Schreib-Modell bei --plan-auftrag."
    if pruefung_laeuft and not auftrag and modell is None:
        return "Kontra/Treue/Plan-Gegencheck ohne --plan-auftrag braucht --plan-modell MODELL|keins."
    return None

#: Zusatz in der Meldung, wenn `plan` ausgelassen ist: der Bauplatz wird immer
#: geprueft (`plan_node`), nur der Plan-Schreib-Knoten lief nicht.
PLAN_AUSGELASSEN_ZUSATZ = "nur Bauplatz-Prüfung lief"

VORGABE_VON = STATIONEN[0]
VORGABE_BIS = STATIONEN[-1]


class TeilFehler(ValueError):
    """Ein Teil ist vor dem Lauf nicht fahrbar; der Text nennt den Grund."""


def _leer(wert) -> bool:
    if wert is None:
        return True
    if isinstance(wert, str):
        return not wert.strip()
    if isinstance(wert, (list, tuple, set)):
        return not any(not _leer(w) for w in wert)
    return False


def _station(name, rolle) -> str:
    if name not in STATIONEN:
        raise TeilFehler("unbekannte Station %r für %s — bekannt sind: %s"
                         % (name, rolle, " ".join(STATIONEN)))
    return name


def station_knoten(knoten) -> Optional[str]:
    """Station eines Graph-Knotens oder None (Knoten ohne Station)."""
    for station, knoten_liste in STATION_KNOTEN.items():
        if knoten in knoten_liste:
            return station
    return None


def station_lief(teil, station) -> bool:
    """True, wenn `station` im Teil laeuft; ohne Teil (Voll-Lauf) immer True."""
    if not teil:
        return True
    return station in (teil.get("laeuft") or ())


def teil_pruefen(von=None, bis=None, angaben: Optional[Mapping] = None,
                 schalter: Optional[Mapping] = None, *,
                 bauwahl_ausstehend: bool = False) -> dict:
    """Prueft und loest einen Teil auf. Wirft `TeilFehler` mit Klartext.

    `von`/`bis`: Stationsnamen oder None (Vorgabe `plan` bzw. `landung`).
    `angaben`: Feld -> Wert der Mitgaben (Felder wie in `MITGABE`); fehlt ein
    Feld oder ist der Wert leer, fehlt die Mitgabe. `angaben=None` prueft die
    Mitgaben nicht (nur Aufloesung und Reihenfolge).
    `bauwahl_ausstehend`: nur der Starter schiebt Bau-Paar-Pflichten bis
    zu seiner Wahl auf; reine Pruef-Teile behalten ihre Herkunftspflicht.
    `schalter`: Feld -> anderer Schalter-Name fuer die Meldung (der Graph
    heisst `--plan-docs`, der Starter `--plan-doc`).

    Rueckgabe (alles JSON-faehig):
      von, bis       — die aufgeloesten Stationen
      laeuft         — Stationen, die laufen (Reihenfolge der Tafel)
      ausgelassen    — Stationen, die nicht laufen
      einstieg       — erster Knoten der Station `von`
      ende_vor       — erster Knoten hinter `bis`, None bei `bis landung`
      meldung        — Zeile `[TEIL] von <a> bis <b> — läuft: … — ausgelassen: …`
      ausgelassen_text — die Ausgelassen-Nennung ohne Vorspann (fuer die
                       Lauf-Zeile am Ticket)
    """
    von = _station(VORGABE_VON if von is None else von, "--von")
    bis = _station(VORGABE_BIS if bis is None else bis, "--bis")
    i_von, i_bis = STATIONEN.index(von), STATIONEN.index(bis)
    if i_von > i_bis:
        raise TeilFehler("--von %s liegt hinter --bis %s — ein Teil läuft "
                         "vorwärts (Reihenfolge: %s)." % (von, bis, " ".join(STATIONEN)))
    namen = dict(schalter or {})
    plan_auftrag = (not _leer((angaben or {}).get("plan_auftrag"))
                    if angaben is not None else False)
    if plan_auftrag and i_von > 0:
        raise TeilFehler("--plan-auftrag mit --von %s: der Plan-Schreib-Knoten "
                         "(Station plan) liegt vor dem Teil und liefe nicht." % von)
    if bis == "plan" and not plan_auftrag:
        raise TeilFehler("--bis plan ohne --plan-auftrag: ohne Auftrag läuft die "
                         "Station plan nicht, der Teil wäre leer.")

    im_bereich = STATIONEN[i_von:i_bis + 1]
    laeuft = [s for s in im_bereich if s != "plan" or plan_auftrag]
    if angaben is not None:
        fehler = plan_modell_fehler(angaben)
        if fehler:
            raise TeilFehler(fehler)
        for station in laeuft:
            for feld, standard in MITGABE[station]:
                if (bauwahl_ausstehend and {"plan", "bau"}.intersection(laeuft)
                        and feld in {"build_cli", "build_model"}):
                    continue
                if _leer(angaben.get(feld)):
                    raise TeilFehler(
                        "Station %s braucht %s — fehlt (Teil von %s bis %s)."
                        % (station, namen.get(feld, standard), von, bis))

    # `plan` ohne Auftrag laeuft auch im Voll-Lauf nicht und gilt dann nicht
    # als ausgelassen; liegt `--von` hinter `plan`, ist sie ausgelassen.
    ausgelassen = [s for s in STATIONEN if s not in laeuft
                   and not (s == "plan" and i_von == 0)]
    nennung = [("%s (%s)" % (s, PLAN_AUSGELASSEN_ZUSATZ)) if s == "plan" else s
               for s in ausgelassen]
    ausgelassen_text = ", ".join(nennung) or "nichts"
    meldung = ("[TEIL] von %s bis %s — läuft: %s — ausgelassen: %s"
               % (von, bis, ", ".join(laeuft) or "nichts", ausgelassen_text))
    einstieg = STATION_KNOTEN[von][0]
    ende_vor = (STATION_KNOTEN[STATIONEN[i_bis + 1]][0]
                if i_bis + 1 < len(STATIONEN) else None)
    return {"von": von, "bis": bis, "laeuft": laeuft,
            "ausgelassen": ausgelassen, "einstieg": einstieg,
            "ende_vor": ende_vor, "meldung": meldung,
            "ausgelassen_text": ausgelassen_text}

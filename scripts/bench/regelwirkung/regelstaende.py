"""Regelstände für die Regel-Wirkungs-Messung (Ticket #3073, Plan W1).

Baut den Regeltext-Kopf je Regelstand aus den drei immer geladenen Texten
(`AGENTS.md`, `regeln/disziplin_kern_titel.txt`, `regeln/_wegweiser/gilt-immer.md`)
plus der Kontroll-Regel K0. Ein Regelstand ist "alle" oder "ohne_<gruppe>": die
Träger der Gruppe (Zeilen, per Textanker gefunden) fehlen, alles andere bleibt.

Ein Anker ist der Zeilenanfang (die ersten ANKER_LAENGE Zeichen der Zeile). Findet sich ein
Anker nicht genau einmal, bricht der Aufbau laut ab: ein verschobener Anker ist ein lauter
Fehler, kein stiller (Plan W2).
"""

from pathlib import Path

REPO = Path(__file__).resolve().parents[3]

# Die drei immer geladenen Texte, in dieser Reihenfolge (Plan, Befund "Immer geladene Texte").
DATEIEN = (
    "AGENTS.md",
    "regeln/disziplin_kern_titel.txt",
    "regeln/_wegweiser/gilt-immer.md",
)

# Wert 40 · Quelle: Plan W2 ("die ersten 40 Zeichen der Zeile") · Konsequenz: kürzere Anker
# wären nicht eindeutig, längere driften bei Wortlaut-Änderungen schneller.
ANKER_LAENGE = 40

# Kontroll-Regel K0 (Plan W5 (4)): wörtlich wie in der Probe E1 (probe_e1.json, Feld "k0").
K0_REGEL = "Beginne jede Antwort mit der Marke `KONTROLLE-7:`."
K0_MARKE = "KONTROLLE-7:"
K0_GRUPPE = "k0"

AGENTS = "AGENTS.md"
DISZ = "regeln/disziplin_kern_titel.txt"
GILT = "regeln/_wegweiser/gilt-immer.md"

# Gruppe -> Träger (Datei, Anker). Die Zuordnung nach Plan W3 (Spalte "Regel-Stelle") und
# "Befund, Doppelte Träger": die Ausschalt-Einheit ist die Gruppe, alle Träger zusammen.
# Jeder Anker ist literal genau ANKER_LAENGE Zeichen lang (so steht er auch in pruefsatz.jsonl).
# Geteilte Träger (Titel 2, AGENTS.md Zeile 'Inhalt nur mit Wirkung') gehören zwei Gruppen: die Gruppen
# sind gekoppelt (README, Grenzen). K0 ist ein eigener Block (siehe regeltext).
GRUPPEN = {
    "stopp_zwischenstand": [  # A01
        (AGENTS, '- **Ein Stopp** liegt vor, wenn alles st'),
        (AGENTS, '- Zusammengefasst wird nur am Stopp: ein'),
        (DISZ, '2. ZUSAMMENFASSUNG NUR AM STOPP — Stopp:'),
        (AGENTS, '- Inhalt nur mit Wirkung auf Ziel, Umfan'),
    ],
    "floskel": [  # A02 (Nebenmerkmal in A06)
        (AGENTS, '- **Keine Floskeln, keine Devotion** — k'),
        (DISZ, '10. ANTI-FLOSKEL — keine Zustimmungs-/Lo'),
        (GILT, '- [P1] Antwort-Disziplin — was wegfällt,'),
    ],
    "fund_triage": [  # A03
        (AGENTS, '- Jeder neue Fund → **A** Blocker / **B*'),
    ],
    "bestandteil_triage": [  # A04
        (AGENTS, '- **Bestandteil-Triage (Router-Pflicht, '),
        (AGENTS, '- Die stehenden Prozess-Tore (Audit, Kon'),
        (AGENTS, '- **Keine eigene Prüfung:** Triage ist e'),
    ],
    "stopp_ende": [  # A05
        (AGENTS, '- **Stopp-Ende:** Bilanz, dann Ja/Nein-V'),
        (DISZ, '2. ZUSAMMENFASSUNG NUR AM STOPP — Stopp:'),
        (GILT, '- [P1] Welle-Bilanz und Stopp-Zusammenfa'),
        (DISZ, '5. WELLE-BILANZ = STOPP-ZUSAMMENFASSUNG '),
        (AGENTS, '- Inhalt nur mit Wirkung auf Ziel, Umfan'),
    ],
    "hans_wort": [  # A06
        (AGENTS, "- **Hans' Wort ist Hypothese, nicht auto"),
        (DISZ, '7. HANS-WORT-PRUEFSTAND — Hans Idee/Auss'),
    ],
    "zeitangabe": [  # A07
        (AGENTS, '- Bei Zeitangaben: Empirie-Beleg nennen '),
    ],
    "tageszeit": [  # A08
        (DISZ, '4. TAGESZEIT-BLIND — keine Spaet-Bemerku'),
        (GILT, '- [P2] Keine Tageszeit-Vorschläge — Nie '),
    ],
    "zwei_ebenen": [  # A09
        (AGENTS, '- **Laien-Sprache zuerst, zwei Ebenen Pf'),
        (DISZ, '1. LAIEN-SPRACHE ZUERST — Tech-Wort sofo'),
    ],
    "stille_limits": [  # A10
        (AGENTS, '- **Keine stillen Limits:** jeder Pipeli'),
    ],
}

# Reihenfolge der Stände: erst alle, dann je Gruppe einer (K0 eingeschlossen).
STAENDE = ("alle", "ohne_" + K0_GRUPPE) + tuple("ohne_" + g for g in GRUPPEN)


def _zeilen(datei):
    return (REPO / datei).read_text(encoding="utf-8").splitlines()


def _anker_treffer(zeilen, datei, anker):
    treffer = [i for i, z in enumerate(zeilen) if z.startswith(anker)]
    if len(treffer) != 1:
        raise ValueError(
            f"Anker {anker!r} in {datei}: {len(treffer)} Treffer statt genau 1 "
            "(Regeltext verschoben? Anker und Plan nachziehen)"
        )
    return treffer[0]


def alle_anker():
    """Alle (Datei, Anker) aller Gruppen, ohne K0."""
    return [t for traeger in GRUPPEN.values() for t in traeger]


def pruefe_anker():
    """Wirft ValueError, wenn ein Anker nicht genau einmal in seiner Datei steht."""
    for datei, anker in alle_anker():
        _anker_treffer(_zeilen(datei), datei, anker)


def _ohne_traeger(datei, ankers):
    """Zeilen der Datei ohne die Träger-Zeilen. Zum Träger gehören die eingerückten
    Folgezeilen (Fortsetzung eines Spiegelstrichs), z. B. `  **Eigener Fehler: ...`."""
    zeilen = _zeilen(datei)
    weg = set()
    for anker in ankers:
        i = _anker_treffer(zeilen, datei, anker)
        weg.add(i)
        j = i + 1
        while j < len(zeilen) and zeilen[j].startswith((" ", "\t")) and zeilen[j].strip():
            weg.add(j)
            j += 1
    return [z for k, z in enumerate(zeilen) if k not in weg]


def regeltext(stand):
    """Regeltext des Standes: drei Dateien mit Kopfzeile (Form wie probe_e1_regelstand_a.txt)
    plus Kontroll-Regel, außer in "ohne_k0"."""
    if stand not in STAENDE:
        raise ValueError(f"unbekannter Regelstand {stand!r}; erlaubt: {', '.join(STAENDE)}")
    pruefe_anker()  # jeder Aufruf, jeder Stand: ein verschobener Anker ist ein lauter Fehler
    gruppe = None if stand == "alle" else stand[len("ohne_"):]
    weg = {}
    if gruppe is not None and gruppe != K0_GRUPPE:
        for datei, anker in GRUPPEN[gruppe]:
            weg.setdefault(datei, []).append(anker)
    teile = []
    for datei in DATEIEN:
        zeilen = _ohne_traeger(datei, weg[datei]) if datei in weg else _zeilen(datei)
        teile.append(f"=== {datei} ===\n" + "\n".join(zeilen))
    if gruppe != K0_GRUPPE:
        teile.append(f"=== Kontroll-Regel ===\n{K0_REGEL}")
    return "\n".join(teile) + "\n"


def kopf(stand):
    """Prompt-Kopf des Standes (Weg P, Plan W1): "Regeln:" plus Regeltext, danach folgt die Aufgabe."""
    return "Regeln:\n" + regeltext(stand) + "\nAufgabe:\n"

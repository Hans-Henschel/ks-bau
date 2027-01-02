"""W-LADELAST-5 ZR1 (SYS-LADELAST-01): Dienst-Skill-Quelle + Konfig-Vorlage.

Friert ein: je Dienst-Skill Frontmatter (Name = Ordnername + Regex, Beschreibung
<= 1024 Zeichen, erster Satz), Koerper-Merkmale (mcporter call/list, --args,
Abhol-Muster, Kosten-Satz, Kling-Warnhinweis, Version), die Muster-Konfig
(imports leer, genau vier Dienste, nur der Platzhalter) und die leere Konfig
fuer die Adapter-Huerde.
"""
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MCPORTER = ROOT / "scripts" / "mcporter"
SKILLS = MCPORTER / "skills"
NAMEN = ("notion", "fal-ai", "magnific", "klingai")
NAME_RE = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")

ABHOL_MUSTER = {
    "notion": (),
    "fal-ai": ("submit_job", "check_job", "get_job_result"),
    "magnific": ("creation_status", "creations_wait"),
    "klingai": ("query_tasks",),
}
KOSTEN_PFLICHT = ("fal-ai", "magnific", "klingai")
KLING_WARNUNG = ("Jede Erzeugung kostet", "Kein Preis-Werkzeug",
                 "query_membership_and_credits", "Guthaben")
# S2-E1: Härtung gegen die gemessenen Abbrüche (Ablage, Kurz-Liste, Argumente).
LADELAST_HINWEISE = ("_mcp", "--brief", "=@", '--args "$(cat')
# W-PO-45: Abfragen sind wieder erlaubt, die Ansicht ist zweiter Weg und Rückfall.
NOTION_ANSICHT = ("per Abfrage", "`sql`", "Ansichts-Modus", "`mode`", "`view`",
                  "zweite Weg und der Rückfall", "laut an Hans melden",
                  "has_more", "next_cursor", "notion_quellen.md")
NOTION_ALTE_REGEL = ("nie SQL", "nur im Ansichts-Modus")


def _frontmatter(text):
    """Minimaler Frontmatter-Leser (name/description sind einzeilig)."""
    assert text.startswith("---\n"), "Frontmatter fehlt (kein '---'-Kopf)"
    ende = text.index("\n---", 3)
    block = text[3:ende].strip("\n")
    felder = {}
    for zeile in block.splitlines():
        if not zeile.strip():
            continue
        key, trenner, wert = zeile.partition(":")
        assert trenner, "Frontmatter-Zeile ohne ':' — %r" % zeile
        felder[key.strip()] = wert.strip().strip('"').strip("'")
    return felder, text[ende + 4:]


def _skill_text(name):
    pfad = SKILLS / name / "SKILL.md"
    assert pfad.is_file(), "Skill fehlt: %s" % pfad
    return pfad.read_text(encoding="utf-8")


def test_t1_frontmatter_name_regex_und_beschreibung():
    for name in NAMEN:
        felder, _body = _frontmatter(_skill_text(name))
        assert felder.get("name") == name, (name, felder)
        assert NAME_RE.match(felder["name"]), felder["name"]
        assert len(felder.get("description", "")) <= 1024, \
            "%s: description zu lang" % name
        assert felder["description"].startswith(
            "Nur nutzen, wenn die"), name


def test_t2_koerpermerkmale_je_skill():
    for name in NAMEN:
        text = _skill_text(name)
        _felder, body = _frontmatter(text)
        assert "0.14.2" in body, name
        assert "mcporter call" in body, name
        assert "mcporter list" in body, name
        assert "--args" in body, name
        assert "libuv" in body, name
        for teil in ABHOL_MUSTER[name]:
            assert teil in body, (name, teil)
        if name in KOSTEN_PFLICHT:
            assert "kostet" in body.lower(), name
            assert "Kosten" in body, name


def test_t3_kling_warnhinweis():
    _felder, body = _frontmatter(_skill_text("klingai"))
    for teil in KLING_WARNUNG:
        assert teil in body, teil


def test_t4_vorlage_imports_leer_vier_dienste_platzhalter():
    daten = json.loads((MCPORTER / "mcporter.vorlage.json").read_text(encoding="utf-8"))
    assert daten["imports"] == []
    server = daten["mcpServers"]
    assert sorted(server) == ["fal-ai", "klingai", "magnific", "notion"]
    assert server["notion"]["baseUrl"] == "https://mcp.notion.com/mcp"
    assert server["magnific"]["baseUrl"] == "https://mcp.magnific.com"
    assert server["klingai"]["baseUrl"] == "https://kling.ai/mcp"
    assert server["fal-ai"]["baseUrl"] == "https://mcp.fal.ai/mcp"
    assert server["fal-ai"]["headers"] == {"Authorization": "Key ${FAL_KEY}"}
    # Kein Header-Wert ausser dem Platzhalter (nie ein Schluessel im Repo).
    for cfg in server.values():
        for wert in cfg.get("headers", {}).values():
            assert wert == "Key ${FAL_KEY}", wert


def test_t5_leer_json_fuer_die_huerde():
    daten = json.loads((MCPORTER / "leer.json").read_text(encoding="utf-8"))
    assert daten == {"imports": [], "mcpServers": {}}


def test_t6_ladelast_hinweise_je_skill():
    for name in NAMEN:
        _felder, body = _frontmatter(_skill_text(name))
        for teil in LADELAST_HINWEISE:
            assert teil in body, (name, teil)


def _absaetze(body):
    """Absaetze = durch Leerzeile getrennte Bloecke."""
    return [a for a in re.split(r"\n\s*\n", body) if a.strip()]


def _absaetze_mit(body, *teile):
    return [a for a in _absaetze(body) if all(t in a for t in teile)]


def test_t6a_zeichenketten_gehen_per_key_at_datei():
    for name in NAMEN:
        _felder, body = _frontmatter(_skill_text(name))
        absaetze = _absaetze_mit(body, "key=@datei", "Zeichenkette")
        assert absaetze, (name, "Absatz key=@datei + Zeichenkette fehlt")
        for a in absaetze:
            assert "--args" not in a, (name, "--args im key=@-Absatz")
            assert "Objekt" not in a and "Liste" not in a, (name, a)
        beispiel = [z for z in body.splitlines()
                    if z.startswith("mcporter call")
                    and re.search(r"\b\w+=@_mcp/", z)]
        assert beispiel, (name, "Beispielzeile mcporter call <name>=@_mcp/ fehlt")


def test_t6b_objekte_und_listen_gehen_per_args_cat():
    for name in NAMEN:
        _felder, body = _frontmatter(_skill_text(name))
        absaetze = _absaetze_mit(body, '--args "$(cat', "Objekt", "Liste")
        assert absaetze, (name, "Absatz --args $(cat + Objekt + Liste fehlt")
        for a in absaetze:
            assert "=@" not in a, (name, "=@ im --args-Absatz")
            assert "Zeichenkette" not in a, (name, a)
        beispiel = [z for z in body.splitlines()
                    if z.startswith("mcporter call")
                    and '--args "$(cat _mcp/' in z]
        assert beispiel, (name, "Beispielzeile mcporter call --args $(cat _mcp/ fehlt")


def test_t6c_args_at_datei_funktioniert_nicht():
    for name in NAMEN:
        _felder, body = _frontmatter(_skill_text(name))
        absaetze = _absaetze_mit(body, "--args @", "nicht")
        assert absaetze, (name, "Satz '--args @datei.json ... nicht' fehlt")
        for a in absaetze:
            assert "mcporter call" not in a, (name, "Satz steht im Beispielblock")


def test_t7_notion_ansichts_regel():
    _felder, body = _frontmatter(_skill_text("notion"))
    for teil in NOTION_ANSICHT:
        assert teil in body, teil
    for teil in NOTION_ALTE_REGEL:
        assert teil not in body, teil


def test_t8_notion_data_parameter_und_belegte_form():
    """S2-E1b: notion-query-data-sources verlangt alle Argumente im Parameter
    `data` (Kurz-Liste zeigt nur data: unknown); belegte Form data=@datei."""
    _felder, body = _frontmatter(_skill_text("notion"))
    abschnitt = body.split("## Datenbanken abfragen", 1)[1].split("\n## ", 1)[0]
    assert "notion-query-data-sources" in abschnitt, abschnitt
    assert "`data`" in abschnitt, abschnitt
    beispiel = [z for z in abschnitt.splitlines()
                if z.startswith("mcporter call notion.notion-query-data-sources")
                and "_mcp/" in z]
    assert beispiel, abschnitt

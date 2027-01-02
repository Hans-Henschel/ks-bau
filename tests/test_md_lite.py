#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Tests für scripts/md_lite.py (SYS-STATUS-001 Doc-Viewer Stufe 1).

Deckt jede Konstrukt-Art + die Codex-Sicherheits-Auflagen (Escaping aller
Textinhalte, Link-Schema-Allowlist).
Lauffähig ohne pytest:  python3 tests/test_md_lite.py
"""
import os
import sys

sys.path.insert(0, os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts"))

import md_lite as ml  # noqa: E402


# ---- Überschriften ----
def test_headings_levels():
    h = ml.render("# H1\n## H2\n###### H6")
    assert "<h1>H1</h1>" in h
    assert "<h2>H2</h2>" in h
    assert "<h6>H6</h6>" in h


# ---- fett / kursiv ----
def test_bold_and_italic():
    h = ml.render("Das ist **fett** und __auch fett__ und *kursiv* und _kursiv2_.")
    assert "<strong>fett</strong>" in h
    assert "<strong>auch fett</strong>" in h
    assert "<em>kursiv</em>" in h
    assert "<em>kursiv2</em>" in h


# ---- Inline-Code ----
def test_inline_code():
    h = ml.render("Ein `code_span()` Wort.")
    assert "<code>code_span()</code>" in h


def test_inline_code_keine_re_interpretation():
    # Sonderzeichen im Code-Span werden escapet, nicht als fett interpretiert.
    h = ml.render("`**nicht fett**`")
    assert "<code>**nicht fett**</code>" in h
    assert "<strong>" not in h


# ---- Code-Zaun ----
def test_code_fence():
    h = ml.render("```\nzeile1\nzeile2\n```")
    assert "<pre><code>" in h
    assert "zeile1\nzeile2" in h
    assert "</code></pre>" in h


def test_code_fence_escaped():
    h = ml.render("```\n<script>alert(1)</script>\n```")
    assert "<script>alert(1)</script>" not in h
    assert "&lt;script&gt;" in h


# ---- Listen ----
def test_unordered_list():
    h = ml.render("- a\n- b\n* c\n+ d")
    assert h.count("<ul>") >= 1
    assert "<li>a</li>" in h
    assert "<li>d</li>" in h


def test_ordered_list():
    h = ml.render("1. eins\n2. zwei")
    assert "<ol>" in h
    assert "<li>eins</li>" in h
    assert "<li>zwei</li>" in h


def test_nested_list_grob():
    h = ml.render("- oben\n  - tiefer\n- wieder oben")
    # Mindestens zwei <ul> (Außen + verschachtelt), beide geschlossen.
    assert h.count("<ul>") >= 2
    assert h.count("</ul>") == h.count("<ul>")
    assert "<li>tiefer</li>" in h


# ---- Zitat ----
def test_blockquote():
    h = ml.render("> eine Zeile\n> noch eine")
    assert "<blockquote>" in h
    assert "eine Zeile" in h
    assert "noch eine" in h


# ---- Trennlinie ----
def test_hr():
    assert "<hr>" in ml.render("oben\n\n---\n\nunten")
    assert "<hr>" in ml.render("***")


# ---- Tabellen ----
def test_table():
    md = "| a | b |\n|---|---|\n| 1 | 2 |\n| 3 | 4 |"
    h = ml.render(md)
    assert "<table" in h
    assert "<th>a</th>" in h and "<th>b</th>" in h
    assert "<td>1</td>" in h and "<td>4</td>" in h


def test_table_escaped_cells():
    md = "| x |\n|---|\n| <b>raw</b> |"
    h = ml.render(md)
    assert "<b>raw</b>" not in h
    assert "&lt;b&gt;raw&lt;/b&gt;" in h


# ---- Absätze ----
def test_paragraphs():
    h = ml.render("Erster Absatz.\n\nZweiter Absatz.")
    assert h.count("<p>") == 2
    assert "Erster Absatz." in h
    assert "Zweiter Absatz." in h


# ---- Links + Schema-Allowlist ----
def test_link_http():
    h = ml.render("[Klick](https://example.com)")
    assert '<a href="https://example.com">Klick</a>' in h


def test_link_relativ():
    h = ml.render("[Doc](../konzepte/X.md)")
    assert '<a href="../konzepte/X.md">Doc</a>' in h


def test_link_mailto():
    h = ml.render("[Mail](mailto:a@b.de)")
    assert '<a href="mailto:a@b.de">Mail</a>' in h


def test_link_fragment():
    h = ml.render("[Anker](#oben)")
    assert '<a href="#oben">Anker</a>' in h


def test_link_javascript_kein_href():
    # Codex-Auflage: javascript:-Schema → KEIN href, nur der (escapete) Linktext.
    h = ml.render("[x](javascript:alert(1))")
    assert "href" not in h, "javascript: darf KEIN href erzeugen"
    assert "javascript:alert" not in h
    assert "x" in h


def test_link_data_kein_href():
    h = ml.render("[y](data:text/html;base64,PHN2Zz4=)")
    assert "href" not in h
    assert "data:text/html" not in h
    assert "y" in h


# ---- Eingebettete Bilder ![alt](src) (W-UI3.3e) ----
def _img_resolver(src):
    # Test-Resolver: tut so, als läge jede .svg im Doc-Kanal.
    return "/doc?p=plan/konzepte/" + src + "&raw=1"


def test_image_mit_resolver_wird_img():
    h = ml.render("![a](x.svg)", resolver=_img_resolver)
    assert '<img src="/doc?p=plan/konzepte/x.svg&amp;raw=1"' in h
    assert 'alt="a"' in h
    assert "<a" not in h, "Bild darf KEIN <a>-Link werden"
    assert "!<a" not in h, "kein literales !<a (alter Bug)"


def test_image_ohne_resolver_nur_alttext():
    h = ml.render("![a](x.svg)")
    assert "a" in h
    assert "<img" not in h, "ohne Resolver KEIN <img>"
    assert "<a" not in h, "ohne Resolver KEIN <a>"
    assert "!<a" not in h, "kein toter !<a-Link"


def test_image_resolver_none_nur_alttext():
    # Resolver gibt None (Bild nicht freigegeben) → nur alt-Text, kein <img>.
    h = ml.render("![a](x.svg)", resolver=lambda s: None)
    assert "a" in h
    assert "<img" not in h
    assert "<a" not in h


def test_image_alt_escaped():
    # alt wird escaped (auch wenn Resolver None liefert).
    h = ml.render("![<b>](x.svg)", resolver=lambda s: None)
    assert "<b>" not in h
    assert "&lt;b&gt;" in h


def test_image_alt_escaped_mit_resolver():
    h = ml.render("![<b>](x.svg)", resolver=_img_resolver)
    assert "<img" in h
    assert 'alt="&lt;b&gt;"' in h
    assert "<b>" not in h


def test_image_und_link_gemischt():
    # Eine Zeile mit Bild UND Link: Bild → <img>, Link → <a>, kein Vermischen.
    h = ml.render("![a](x.svg) [b](y.md)", resolver=_img_resolver)
    assert '<img src="/doc?p=plan/konzepte/x.svg&amp;raw=1"' in h
    assert 'alt="a"' in h
    assert '<a href="y.md">b</a>' in h


def test_image_verschachtelt_in_link():
    # [![alt](x.svg)](y.md): Link-Label enthält ein Bild — iteratives Unstash muss
    # beide Platzhalter auflösen (kein \x00N\x00-Rest, kein literales !).
    h = ml.render("[![a](x.svg)](y.md)", resolver=_img_resolver)
    assert "\x00" not in h, "kein Platzhalter-Rest"
    assert "<img" in h
    assert '<a href="y.md">' in h


# ---- Doc-zu-Doc-Links via link_resolver (W-UI3.5) ----
def test_link_resolver_internal_treffer():
    # Schema-loser relativer Link, Resolver liefert rel → klickbarer Reiter-Link.
    h = ml.render("siehe [Doc](X.md)",
                  link_resolver=lambda u: "plan/konzepte/X.md" if u == "X.md" else None)
    assert 'data-doc-rel="plan/konzepte/X.md"' in h
    assert 'class="doc-link"' in h
    assert 'href="#"' in h
    assert 'href="X.md"' not in h, "relativer href darf NICHT roh durchgereicht werden"


def test_link_resolver_extern_neuer_tab():
    # http(s)-Link → neuer Tab (kapert das iframe nicht).
    h = ml.render("[g](https://x.io)", link_resolver=lambda u: None)
    assert 'target="_blank"' in h
    assert 'rel="noopener noreferrer"' in h


def test_link_resolver_unaufloesbar_relativ_nur_text():
    # Schema-loser Link, Resolver liefert None → KEIN <a>, nur escapeter Label-Text.
    h = ml.render("[x](y.md)", link_resolver=lambda u: None)
    assert "<a" not in h, "unauflösbarer relativer Link darf KEIN <a> werden"
    assert "data-doc-rel" not in h
    assert "x" in h


def test_link_resolver_backward_compat_ohne_resolver():
    # Codex-Auflage 1: OHNE link_resolver → byte-identisch zum alten Verhalten.
    h = ml.render("[x](y.md)")
    assert '<a href="y.md">' in h
    assert "target=\"_blank\"" not in h
    assert "data-doc-rel" not in h


def test_link_resolver_reiner_anker():
    # Reiner In-Doc-Anker → wie heute (harmlos), NICHT als internal behandelt.
    h = ml.render("[s](#sec)", link_resolver=lambda u: None)
    assert '<a href="#sec">' in h
    assert "data-doc-rel" not in h
    assert "target=\"_blank\"" not in h


def test_link_resolver_bekommt_rohe_url():
    # md_lite reicht die ROHE (schema-lose) url an den link_resolver durch — das
    # Fragment-Abschneiden ist Sache des Resolvers (beim Aufrufer),
    # nicht von md_lite. Hier prüfen wir nur: der Resolver-Treffer wird zum Reiter-Link.
    seen = []

    def _res(u):
        seen.append(u)
        # Resolver-seitiges Fragment-Abschneiden nachgebildet:
        base = u.split("#", 1)[0]
        return "plan/memos/other.md" if base == "other.md" else None

    h = ml.render("[x](other.md#sec)", link_resolver=_res)
    assert seen == ["other.md#sec"], "md_lite reicht die rohe url (inkl. #frag) durch"
    assert 'data-doc-rel="plan/memos/other.md"' in h


# ---- XSS / Escaping (Codex-Pflicht) ----
def test_script_im_text_escaped():
    h = ml.render("Text mit <script>alert(1)</script> drin.")
    assert "<script>alert(1)</script>" not in h
    assert "&lt;script&gt;" in h


def test_rohes_html_im_absatz_escaped():
    h = ml.render('Ein <img src=x onerror="alert(1)"> Tag.')
    assert "<img" not in h
    assert "&lt;img" in h


def test_link_text_escaped():
    # Markup im Linktext muss escapet werden.
    h = ml.render("[<b>böse</b>](https://ok.de)")
    assert "<b>böse</b>" not in h
    assert "&lt;b&gt;" in h


def test_heading_inhalt_escaped():
    h = ml.render("# <script>x</script>")
    assert "<script>x</script>" not in h
    assert "&lt;script&gt;" in h


# ---- Robustheit ----
def test_leerer_und_nicht_string_input():
    assert ml.render("") == ""
    assert ml.render(None) == ""


def _run():
    fns = [v for k, v in sorted(globals().items()) if k.startswith("test_") and callable(v)]
    failed = 0
    for fn in fns:
        try:
            fn()
            print(f"  PASS {fn.__name__}")
        except AssertionError as e:
            failed += 1
            print(f"  FAIL {fn.__name__}: {e}")
        except Exception as e:  # noqa: BLE001
            failed += 1
            print(f"  ERROR {fn.__name__}: {type(e).__name__}: {e}")
    print(f"\n{len(fns) - failed}/{len(fns)} grün")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(_run())

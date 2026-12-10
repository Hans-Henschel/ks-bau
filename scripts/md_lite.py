#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Mini-Markdown → HTML-Formatierer (SYS-STATUS-001 Doc-Viewer Stufe 1).

Kein externer Markdown-Lib-Zwang — eine kleine, EIGENE Render-Funktion für den
Doc-Reiter-Modal. Subset unseres Doc-Stils (Überschriften, fett/kursiv, Code,
Listen, Zitate, Tabellen, Links, Trennlinien).

SICHERHEIT (Codex-Auflage, PFLICHT):
- JEDER Textinhalt geht durch `html.escape`, bevor er ins HTML kommt. Wir
  emittieren NUR die bekannten Tags selbst; nie Roh-Doc-Text durchreichen.
- Link-Schema-Allowlist: `[t](url)` wird NUR dann als `<a href>` gerendert,
  wenn `url` mit http://, https://, mailto: beginnt ODER ein relativer Pfad ist
  (kein fremdes `:`-Schema; oder beginnt mit /, ./, ../, #). Sonst NUR der Text
  (kein href). `javascript:`/`data:` → niemals href. href + Linktext escapet.

EINGEBETTETE BILDER (W-UI3.3e):
- `![alt](src)` wird NUR über einen vom Aufrufer injizierten `resolver(src)` zu
  einem `<img>`. md_lite selbst bleibt fs-frei (kein os/open) — die Pfad-/fs-
  Arbeit macht ausschließlich der Resolver. Gibt der Resolver None (oder fehlt er),
  bleibt NUR der escapete alt-Text übrig (KEIN `<img>`, KEIN toter `<a>`-Link).

Vertrag:  render(md_text: str, resolver=None, link_resolver=None) -> str
          resolver: Callable[[str], str|None] | None — src → freigegebene URL/None
          link_resolver: Callable[[str], str|None] | None — relative Link-url →
            kanonischer rel-Pfad/None (Doc-zu-Doc-Klick-Reiter, W-UI3.5). Nur für
            schema-lose relative Links; None = Alt-Verhalten (relativer href bleibt).
"""
import html
import re

# Inline-Konstrukte (Reihenfolge im Tokenizer wichtig): Code zuerst, dann BILDER,
# dann Links, dann fett vor kursiv (** vor *). Code-Spans werden zuerst
# „ausgeschnitten", damit Sonderzeichen darin nicht als fett/kursiv re-interpretiert
# werden. Bilder VOR Links, sonst frisst `_LINK_RE` den `[alt](pfad)`-Teil von
# `![alt](pfad)` (Codex-Auflage).
_IMG_RE = re.compile(r"!\[([^\]]*)\]\(([^)\s]+)\)")
_LINK_RE = re.compile(r"\[([^\]]*)\]\(([^)\s]+)\)")
_BOLD_RE = re.compile(r"(\*\*|__)(.+?)\1")
_ITALIC_RE = re.compile(r"(?<![\*_\w])([*_])(?!\s)(.+?)(?<!\s)\1(?![\*_\w])")
_CODE_SPAN_RE = re.compile(r"`([^`]+)`")

# Block-Marker.
_HEADING_RE = re.compile(r"^(#{1,6})\s+(.*)$")
_HR_RE = re.compile(r"^\s*(?:---+|\*\*\*+)\s*$")
_UL_RE = re.compile(r"^(\s*)[-*+]\s+(.*)$")
_OL_RE = re.compile(r"^(\s*)\d+\.\s+(.*)$")
_QUOTE_RE = re.compile(r"^>\s?(.*)$")
_TABLE_SEP_RE = re.compile(r"^\s*\|?\s*:?-{2,}:?\s*(\|\s*:?-{2,}:?\s*)+\|?\s*$")


def _is_safe_url(url):
    """Link-Schema-Allowlist (Codex-Auflage). True → href erlaubt.

    Erlaubt: http://, https://, mailto:; Fragment (#…); explizit relativ
    (/, ./, ../). Generell relativ = ohne fremdes `scheme:`-Präfix. Verboten:
    javascript:, data:, file:, vbscript:, alles andere mit `:`-Schema.
    """
    if not isinstance(url, str):
        return False
    u = url.strip()
    if not u:
        return False
    low = u.lower()
    if low.startswith(("http://", "https://", "mailto:")):
        return True
    if u.startswith(("#", "/", "./", "../")):
        return True
    # Ein `scheme:`-Präfix (z.B. javascript:, data:) → nur erlauben, wenn KEIN
    # Schema vorliegt (= relativer Pfad ohne Doppelpunkt vor dem ersten /).
    m = re.match(r"^([a-zA-Z][a-zA-Z0-9+.\-]*):", u)
    if m:
        return False   # irgendein anderes Schema → nicht erlaubt
    return True         # kein Schema → relativer Pfad → ok


def _render_inline(text, resolver=None, link_resolver=None):
    """Eine Text-Zeile → inline-HTML. Alles escapet; nur bekannte Tags emittiert.

    Strategie: Code-Spans zuerst herausschneiden (als Platzhalter parken), DANN
    Bilder, DANN Links (Reihenfolge kritisch — sonst frisst `_LINK_RE` den
    `[alt](pfad)`-Teil von `![alt](pfad)`), den Rest escapen + fett/kursiv setzen,
    dann die geparkten Platzhalter (selbst escapet) wieder einsetzen.

    `resolver`: Callable[[str], str|None] | None. Liefert für die Bild-`src` eine
    freigegebene URL ODER None. None/fehlend → nur escapeter alt-Text (kein <img>).
    md_lite selbst bleibt fs-frei; alle Pfad-/fs-Prüfungen macht der Resolver.

    `link_resolver`: Callable[[str], str|None] | None (W-UI3.5). Wird NUR für
    schema-lose relative `[text](url)`-Links aufgerufen → liefert einen kanonischen
    rel-Pfad (Doc-zu-Doc-Klick-Reiter) ODER None. Bei None (Default) bleibt das
    Link-Verhalten byte-identisch zum alten Pfad (relative Links behalten ihr href).
    """
    placeholders = []

    def _stash_code(m):
        code = html.escape(m.group(1))
        placeholders.append("<code>%s</code>" % code)
        return "\x00%d\x00" % (len(placeholders) - 1)

    # 1) Code-Spans parken (ihr Inhalt wird NICHT fett/kursiv interpretiert).
    work = _CODE_SPAN_RE.sub(_stash_code, text)

    # 2) Bilder parken — VOR Links (sonst frisst _LINK_RE den `[alt](pfad)`-Teil).
    #    Der injizierte Resolver entscheidet über die Bild-URL; ohne Freigabe
    #    bleibt NUR der escapete alt-Text (kein <img>, kein toter <a>-Link).
    def _stash_image(m):
        alt, src = m.group(1), m.group(2)
        alt_html = html.escape(alt)
        target = resolver(src) if resolver else None
        if target:
            tag = '<img src="%s" alt="%s">' % (html.escape(target, quote=True), alt_html)
        else:
            tag = alt_html
        placeholders.append(tag)
        return "\x00%d\x00" % (len(placeholders) - 1)

    work = _IMG_RE.sub(_stash_image, work)

    # 3) Links parken (Text-Teil escapet + selbst inline-formatiert wäre zu viel —
    #    wir escapen den Linktext schlicht; href streng escapet + Schema-geprüft).
    def _stash_link(m):
        label, url = m.group(1), m.group(2)
        label_html = html.escape(label)
        if link_resolver is None:
            # DEFAULT-MODUS: EXAKT bisheriges Verhalten (unveraendert) — kein
            # target=_blank, relative Links behalten ihr href. Bestandstests/desc_html.
            if _is_safe_url(url):
                tag = '<a href="%s">%s</a>' % (html.escape(url, quote=True), label_html)
            else:
                tag = label_html
        else:
            # RESOLVER-MODUS (nur serve_doc): erst klassifizieren, dann ggf. resolvern.
            u = url.strip()
            low = u.lower()
            if low.startswith(("http://", "https://", "mailto:")):
                # extern -> neuer Tab, kapert das iframe NICHT
                tag = '<a href="%s" target="_blank" rel="noopener noreferrer">%s</a>' % (
                    html.escape(u, quote=True), label_html)
            elif u.startswith("#"):
                # reiner In-Doc-Anker -> wie heute (harmlos), NICHT internal
                tag = '<a href="%s">%s</a>' % (html.escape(u, quote=True), label_html)
            elif _is_safe_url(u):
                # schema-loser relativer Pfad -> Resolver entscheidet
                internal = link_resolver(u)
                if internal:
                    tag = '<a href="#" data-doc-rel="%s" class="doc-link">%s</a>' % (
                        html.escape(internal, quote=True), label_html)
                else:
                    tag = label_html   # unaufloesbar -> nur Text, KEIN toter Link
            else:
                tag = label_html       # fremdes Schema -> nur Text
        placeholders.append(tag)
        return "\x00%d\x00" % (len(placeholders) - 1)

    work = _LINK_RE.sub(_stash_link, work)

    # 4) Restlichen Text escapen (Platzhalter \x00N\x00 bleiben unberührt).
    work = html.escape(work)

    # 5) Fett vor Kursiv (auf dem escapeten Text — Marker sind ASCII, unberührt).
    work = _BOLD_RE.sub(lambda m: "<strong>%s</strong>" % m.group(2), work)
    work = _ITALIC_RE.sub(lambda m: "<em>%s</em>" % m.group(2), work)

    # 6) Geparkte Platzhalter wieder einsetzen — ITERATIV, bis keine Marker mehr
    #    übrig sind. Verschachtelung (`[![a](x.svg)](y)`) erzeugt einen Platzhalter,
    #    dessen eingesetzter Inhalt selbst noch einen Marker enthält; ein einziger
    #    Durchlauf ließe den stehen. Defensiv begrenzt gegen Endlosschleifen.
    def _unstash(m):
        return placeholders[int(m.group(1))]

    for _ in range(50):
        new_work = re.sub(r"\x00(\d+)\x00", _unstash, work)
        if new_work == work:
            break
        work = new_work
    return work


def _split_table_row(line):
    """Eine `| a | b |`-Zeile → Liste der Zellen (Rand-Pipes weg)."""
    s = line.strip()
    if s.startswith("|"):
        s = s[1:]
    if s.endswith("|"):
        s = s[:-1]
    return [c.strip() for c in s.split("|")]


class _Renderer:
    """Block-Zustandsmaschine. Sammelt Output-Fragmente in `self.out`."""

    def __init__(self, resolver=None, link_resolver=None):
        self.out = []
        self.para = []          # offene Absatz-Zeilen
        self.list_stack = []    # offene Listen: [("ul"|"ol", indent), ...]
        self.resolver = resolver  # für eingebettete Bilder (W-UI3.3e), kann None sein
        self.link_resolver = link_resolver  # Doc-zu-Doc-Links (W-UI3.5), kann None sein

    # --- offene Blöcke schließen ---------------------------------------
    def _flush_para(self):
        if self.para:
            joined = "<br>".join(_render_inline(ln, self.resolver, self.link_resolver) for ln in self.para)
            self.out.append("<p>%s</p>" % joined)
            self.para = []

    def _close_lists_to(self, indent):
        """Listen schließen, deren Einrückung > indent ist."""
        while self.list_stack and self.list_stack[-1][1] > indent:
            tag = self.list_stack.pop()[0]
            self.out.append("</%s>" % tag)

    def _close_all_lists(self):
        while self.list_stack:
            tag = self.list_stack.pop()[0]
            self.out.append("</%s>" % tag)

    # --- Listen-Eintrag (grob verschachtelt nach Einrückung) -----------
    def _list_item(self, kind, indent, content):
        self._flush_para()
        # Tiefere Listen schließen, bis wir auf/unter unserem Level sind.
        self._close_lists_to(indent)
        if not self.list_stack or self.list_stack[-1][1] < indent:
            # Neue (ggf. verschachtelte) Liste öffnen.
            self.out.append("<%s>" % kind)
            self.list_stack.append((kind, indent))
        elif self.list_stack[-1][0] != kind:
            # Gleiche Tiefe, aber ul↔ol-Wechsel → alte schließen, neue öffnen.
            old = self.list_stack.pop()[0]
            self.out.append("</%s>" % old)
            self.out.append("<%s>" % kind)
            self.list_stack.append((kind, indent))
        self.out.append("<li>%s</li>" % _render_inline(content, self.resolver, self.link_resolver))

    # --- Haupt-Lauf ----------------------------------------------------
    def render(self, md_text):
        if not isinstance(md_text, str):
            md_text = "" if md_text is None else str(md_text)
        lines = md_text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
        i = 0
        n = len(lines)
        in_code = False
        code_buf = []
        quote_buf = []

        def _flush_quote():
            if quote_buf:
                inner = "<br>".join(_render_inline(q, self.resolver, self.link_resolver) for q in quote_buf)
                self.out.append("<blockquote>%s</blockquote>" % inner)
                quote_buf.clear()

        while i < n:
            line = lines[i]

            # Code-Zaun ``` (öffnen/schließen). Innerhalb: roh sammeln, escapen.
            if line.strip().startswith("```"):
                if not in_code:
                    self._flush_para()
                    self._close_all_lists()
                    _flush_quote()
                    in_code = True
                    code_buf = []
                else:
                    in_code = False
                    code = html.escape("\n".join(code_buf))
                    self.out.append("<pre><code>%s</code></pre>" % code)
                i += 1
                continue
            if in_code:
                code_buf.append(line)
                i += 1
                continue

            # Zitat-Zeilen sammeln (zusammenhängende > …).
            qm = _QUOTE_RE.match(line)
            if qm:
                self._flush_para()
                self._close_all_lists()
                quote_buf.append(qm.group(1))
                i += 1
                continue
            else:
                _flush_quote()

            # Leerzeile → Absatz/Listen beenden.
            if not line.strip():
                self._flush_para()
                self._close_all_lists()
                i += 1
                continue

            # Trennlinie.
            if _HR_RE.match(line):
                self._flush_para()
                self._close_all_lists()
                self.out.append("<hr>")
                i += 1
                continue

            # Überschrift.
            hm = _HEADING_RE.match(line)
            if hm:
                self._flush_para()
                self._close_all_lists()
                lvl = len(hm.group(1))
                self.out.append("<h%d>%s</h%d>" % (lvl, _render_inline(hm.group(2), self.resolver, self.link_resolver), lvl))
                i += 1
                continue

            # Tabelle: Header-Zeile + Separator-Zeile + Body.
            if "|" in line and i + 1 < n and _TABLE_SEP_RE.match(lines[i + 1]):
                self._flush_para()
                self._close_all_lists()
                header = _split_table_row(line)
                i += 2  # Header + Separator übersprungen
                rows = []
                while i < n and "|" in lines[i] and lines[i].strip():
                    if _HR_RE.match(lines[i]):
                        break
                    rows.append(_split_table_row(lines[i]))
                    i += 1
                self._emit_table(header, rows)
                continue

            # Listen (ungeordnet / geordnet).
            um = _UL_RE.match(line)
            om = _OL_RE.match(line)
            if um:
                indent = len(um.group(1).replace("\t", "  "))
                self._list_item("ul", indent, um.group(2))
                i += 1
                continue
            if om:
                indent = len(om.group(1).replace("\t", "  "))
                self._list_item("ol", indent, om.group(2))
                i += 1
                continue

            # Sonst: normale Absatz-Zeile.
            self._close_all_lists()
            self.para.append(line.strip())
            i += 1

        # Restliche offene Blöcke schließen.
        if in_code and code_buf:
            self.out.append("<pre><code>%s</code></pre>" % html.escape("\n".join(code_buf)))
        _flush_quote()
        self._flush_para()
        self._close_all_lists()
        return "\n".join(self.out)

    def _emit_table(self, header, rows):
        parts = ['<table class="md-table">', "<thead><tr>"]
        for cell in header:
            parts.append("<th>%s</th>" % _render_inline(cell, self.resolver, self.link_resolver))
        parts.append("</tr></thead>")
        if rows:
            parts.append("<tbody>")
            for r in rows:
                parts.append("<tr>")
                for cell in r:
                    parts.append("<td>%s</td>" % _render_inline(cell, self.resolver, self.link_resolver))
                parts.append("</tr>")
            parts.append("</tbody>")
        parts.append("</table>")
        self.out.append("".join(parts))


def render(md_text, resolver=None, link_resolver=None):
    """Markdown-Subset → sicheres HTML-Fragment (alles escapet, nur bekannte Tags).

    `resolver`: optionale Funktion `(src:str) -> str|None` für eingebettete Bilder
    `![alt](src)`. Liefert sie eine URL → `<img src=…>`; liefert sie None oder fehlt
    sie → nur escapeter alt-Text. md_lite bleibt fs-frei; der Resolver (vom Aufrufer,
    z.B. board_server) macht alle Pfad-/fs-Prüfungen.

    `link_resolver`: optionale Funktion `(url:str) -> str|None` für Doc-zu-Doc-Links
    `[text](url)` (W-UI3.5). Wird NUR für schema-lose relative Links aufgerufen.
    Liefert sie einen kanonischen rel-Pfad → klickbarer Reiter-Link
    (`<a href="#" data-doc-rel=… class="doc-link">`); None → nur escapeter Text.
    Fehlt sie (Default) → Link-Verhalten byte-identisch zum alten Pfad.
    """
    return _Renderer(resolver, link_resolver).render(md_text)

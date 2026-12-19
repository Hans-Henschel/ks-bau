"""Plan-Bindung (#4379): gemeinsames Urteil, ob ein Bau-Auftrag ein gebundenes
Plan-Papier als Schreib-Ziel traegt. Starter-Vorflug (`graph_starter`) und
Self-Check Punkt 24 (`brief_preflight`) rufen beide `urteil()`/`meldung()`;
es gibt genau eine Grammatik.

Regeln: Hat der Text einen Block `reno:dateien`, zaehlt nur ein Block-Eintrag,
der das Papier trifft (Pfad, Dateiname ohne Pfad, Verzeichnis, absoluter Pfad,
abgelehnter Eintrag fail-closed). Der Fliesstext zaehlt dann nicht (lesende
Nennung ist frei). Ohne Block gilt die bisherige Nennung (Pfad als Teilstring
oder Dateiname als eigenes Wort). Ein leerer Block gibt frei.
Die Bindung des Pruefwerts (`plan_fingerprint`) bleibt unberuehrt."""
import posixpath
import re

import plan_fingerprint
import pruef_stufe


def _trenner(s):
    return s.replace("\\", "/")


def _zeilen_eintraege(text):
    """[(zeile, pfad)] je Block-Zeile; Pfad aus `pruef_stufe.block_pfade()`
    (Rueckwaerts-Schraegstrich vorher zu `/`, damit Verzeichnisse erkannt werden)."""
    ergebnis = []
    for block in pruef_stufe._DATEIEN_BLOCK.findall(text or ""):
        for zeile in block.replace("\r\n", "\n").split("\n"):
            z = zeile.strip()
            if not z:
                continue
            huelle = ("<!-- reno:dateien -->\n" + _trenner(z)
                      + "\n<!-- /reno:dateien -->")
            for pfad in pruef_stufe.block_pfade(huelle):
                ergebnis.append((z, pfad))
    return ergebnis


def _eltern(s):
    teile = s.split("/")
    return ["/".join(teile[:i]) for i in range(1, len(teile))]


def _block_trifft(wurzel, s, pfad):
    verz = pfad.endswith("/") or "." not in pfad.rstrip("/").rsplit("/", 1)[-1]
    schluessel, _voll, _grund = plan_fingerprint._plan_doc_kanonisch(wurzel, pfad)
    if schluessel is not None:
        if schluessel == s:
            return True
        if "/" not in schluessel and schluessel == posixpath.basename(s):
            return True
        return bool(verz and s.startswith(schluessel + "/"))
    # abgelehnter Eintrag: nie still frei, reiner Zeichenketten-Vergleich
    roh = posixpath.normpath(re.sub(r"/+", "/", pfad)).casefold()
    if roh.endswith("/" + s):
        return True
    if verz and any(roh.endswith("/" + e) for e in _eltern(s)):
        return True
    wz = _trenner(str(wurzel)).casefold().rstrip("/")
    aufgeloest = posixpath.normpath(wz + "/" + re.sub(r"/+", "/", pfad.casefold()))
    ziel = wz + "/" + s
    if verz and (ziel == aufgeloest or ziel.startswith(aufgeloest.rstrip("/") + "/")):
        return True
    return False


def urteil(wurzel, auftrag_text, plan_docs):
    """Liste der Treffer `{"papier", "art", "eintrag"}`; leer = frei."""
    treffer = []
    hat_block = pruef_stufe._DATEIEN_BLOCK.search(auftrag_text or "") is not None
    eintraege = _zeilen_eintraege(auftrag_text) if hat_block else []
    norm = _trenner(auftrag_text or "").casefold()
    for roh in plan_docs:
        s, _voll, _grund = plan_fingerprint._plan_doc_kanonisch(wurzel, roh)
        if s is None:
            continue  # die Form meldet der Aufrufer
        if hat_block:
            for zeile, pfad in eintraege:
                if _block_trifft(wurzel, s, pfad):
                    treffer.append({"papier": roh, "art": "schreib_ziel",
                                    "eintrag": zeile})
                    break
            continue
        name = posixpath.basename(s).casefold()
        wort = re.compile(r"(?<![A-Za-z0-9_-])" + re.escape(name)
                          + r"(?![A-Za-z0-9_])")
        if s.casefold() in norm or wort.search(norm):
            treffer.append({"papier": roh, "art": "nennt_ohne_block",
                            "eintrag": None})
    return treffer


def meldung(treffer, quelle_flag):
    """Gemeinsamer Text; `quelle_flag` ist der Name der Quelle (Starter:
    `--build-task-file '<pfad>'`, Self-Check: `Brief`). Leer bei keinem Treffer."""
    teile = []
    for t in treffer:
        kopf = f"{quelle_flag} nennt das mit --plan-doc gebundene Plan-Papier {t['papier']!r}."
        if t["art"] == "schreib_ziel":
            teile.append(
                f"{kopf} Der Block 'Berührte Dateien' führt es als Schreib-Ziel "
                f"(Eintrag: \"{t['eintrag']}\"). Grund: das gebundene Plan-Papier "
                f"darf der Bau nicht aendern; sonst bricht der Lauf nach dem Bau, "
                f"vor Commit und Test, an der Bau-Freigabe (v) ab. Ausweg: bei "
                f"Lese-Nennung das Papier aus dem Block 'Berührte Dateien' nehmen; "
                f"bei Schreib-Absicht gehört das Papier nicht in diesen gebundenen "
                f"Bau (Papier-Nachzug nach Commit und Test durch einen Helfer).")
        else:
            teile.append(
                f"{kopf} Ein Block 'Berührte Dateien' mit den Schreib-Zielen fehlt "
                f"(<!-- reno:dateien -->; leer genügt, etwa die Zeile `keine`), "
                f"darum gilt jede Nennung als Schreib-Absicht. Grund: das gebundene "
                f"Plan-Papier darf der Bau nicht aendern; sonst bricht der Lauf nach "
                f"dem Bau, vor Commit und Test, an der Bau-Freigabe (v) ab. Ausweg: "
                f"einen Block anlegen (leer genügt, etwa `keine`); bei "
                f"Schreib-Absicht gehört das Papier nicht in diesen gebundenen Bau "
                f"(Papier-Nachzug nach Commit und Test durch einen Helfer).")
    return " ".join(teile)

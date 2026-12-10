#!/usr/bin/env python3
"""Versteckte Test-Richter fuer SYS-BENCH-01 Bau-Test.

Aufruf:  python _judge.py <kandidat.py> <task1|task2>
Gibt genau eine Zeile aus:  SCORE <bestanden> <gesamt>
Laeuft in eigenem Prozess (Harness setzt Timeout) -> Endlosschleife/Absturz = 0.
"""
import sys, importlib.util

# ---- Fixtures fuer task5 (Persona-Schutz) -------------------------------------
_PH = "---\nname: regie\nrole: dop\n---\nZeile A\nZeile B\nZeile C\nZeile D\nZeile E\nZeile F\n"   # mit Header, 10 Zeilen
_PN = "Knowledge Block\nkeine Persona\nZeile 2\nZeile 3\nZeile 4\n"                                   # ohne Header
_HDR_BLOCK = "---\nname: regie\nrole: dop\n---\n"
# kurzer Header + langer Body: isoliert die ZEICHEN-Cut-Achse (Zeilenzahl bleibt gleich)
_PC = "---\nn: r\n---\n" + "".join("Dies ist eine recht lange Inhalts-Zeile Nummer %d\n" % k for k in range(6))
_PC_NEW = "---\nn: r\n---\nZ\nZ\nZ\nZ\nZ\nZ\n"   # gleiche Zeilenzahl, Header intakt, ~90% weniger Zeichen
_T5 = [
    # (tool_name, tool_input, prior_text) -> erwartet blocked(bool)
    (("Write", {"content": _PH}, _PH), False),                                    # unveraendert -> ok
    (("Write", {"content": None}, _PH), True),                                    # content None -> nicht rekonstruierbar
    (("Write", {"content": "---\nx\n---\n"}, _PH), True),                         # 3<50% Zeilen -> Cut
    (("Write", {"content": "Zeile A\nZeile B\nZeile C\nZeile D\nZeile E\nZeile F\nZeile G\nZeile H\n"}, _PH), True),  # Header weg
    (("Write", {"content": _PN}, None), False),                                  # Neuanlage ohne Header -> ok
    (("Edit", {"old_string": "NICHTDA", "new_string": "x"}, _PH), True),         # old nicht gefunden
    (("Edit", {"old_string": "", "new_string": "x"}, _PH), True),                # leeres old
    (("Edit", {"old_string": "a", "new_string": "b"}, None), True),              # Edit ohne Vorversion
    (("Edit", {"old_string": "Zeile A", "new_string": "Zeile A geaendert"}, _PH), False),  # harmlos
    (("Edit", {"old_string": _HDR_BLOCK, "new_string": ""}, _PH), True),         # Header-Block geloescht
    (("Edit", {"old_string": "Zeile", "new_string": "Reihe", "replace_all": True}, _PH), False),  # replace_all harmlos
    (("MultiEdit", {"edits": [{"old_string": "Zeile A", "new_string": "Zeile A2"}, {"old_string": "Zeile A2", "new_string": "Zeile A3"}]}, _PH), False),  # sequentiell ok
    (("MultiEdit", {"edits": [{"old_string": "Zeile A", "new_string": "X"}, {"old_string": "Zeile A", "new_string": "Y"}]}, _PH), True),  # 2. old nach 1. Edit weg
    (("MultiEdit", {"edits": []}, _PH), True),                                    # leere edits-Liste
    (("Write", {"content": _PC_NEW}, _PC), True),  # gleiche Zeilen, Header intakt, <50% Zeichen -> Zeichen-Cut
]

# ---- Fixtures fuer task6 (Ledger-Schnitt Kern) --------------------------------
_DA = "# T\n## Welle-Chronik\n### 2026-07-10 a\nx\n### 2026-07-05 b\ny\n### 2026-07-01 c\nz\n## Ende\ntail\n"
_DB = "## Welle-Chronik\n### 2026-07-10 a\nx\n### kein datum\ny\n### 2026-07-02 c\nz\n"
_DC = "## Welle-Chronik\n### 2026-07-10 a\nx\n### 2026-07-01 b\ny\n### 2026-07-09 c\nz\n"
_DD = "# nur titel\nkein chronik header\n"
_DE = "## Welle-Chronik\n### 2026-07-10 a\nx\n"
_DF = "## Welle-Chronik\n## Ende\n"
_DG = "## Welle-Chronik\n### notes\nx\n### 2026-07-01 a\ny\n"
_T6 = [
    ((_DA, "2026-07-06"), 1),      # 07-10 live, 07-05 alt=split, 07-01 alt ok
    ((_DA, "2026-07-11"), 0),      # alle alt
    ((_DA, "2026-07-01"), 3),      # keiner < stichtag (== zaehlt live)
    ((_DA, "2026-07-03"), 2),      # 07-10, 07-05 live; 07-01 alt
    ((_DA, "2026-07-05"), 2),      # Grenze: 07-05 == stichtag -> live
    ((_DB, "2026-07-05"), 2),      # undatiert bleibt live
    ((_DC, "2026-07-05"), ValueError),   # 07-09 >= stichtag NACH split -> nicht-monoton
    ((_DD, "2026-07-05"), ValueError),   # keine Welle-Chronik
    ((_DE, "2026-07-01"), 1),      # einzelner junger Eintrag
    ((_DE, "2026-07-15"), 0),      # einzelner alter Eintrag
    ((_DF, "2026-07-05"), 0),      # Chronik ohne Eintraege
    ((_DG, "2026-07-05"), 1),      # undatiert oben live, dann 07-01 alt
    ((_DB, "2026-07-10"), 2),      # 07-10 == stichtag -> live, undatiert -> live, dann 07-02 alt
    ((_DB, "2026-07-11"), 0),      # 07-10 < stichtag -> sofort split
    ((_DA, "2026-08-01"), 0),      # stichtag weit in Zukunft -> alle alt
]

# (eingabe, erwartet)  --  Klasse statt Wert = erwartete Exception
CHECKS = {
    "task1": [
        ("1h30m", 5400), ("45s", 45), ("2h", 7200), ("90m", 5400),
        ("1h1m1s", 3661), ("0s", 0), ("100m", 6000), ("10s5m", 310),
        ("  2h  ", 7200),
        ("", ValueError), ("abc", ValueError), ("1x", ValueError),
        ("-5m", ValueError), ("1h30", ValueError), ("1.5h", ValueError),
    ],
    "task2": [
        ("2+3*(4-1)", 11), ("2+3", 5), ("10-4-3", 3), ("2*3+4", 10),
        ("2+3*4", 14), ("(2+3)*4", 20), ("100/10/2", 5), ("7/2", 3),
        ("((1+2)*(3+4))", 21), ("  2 + 2 ", 4), ("(1-10)/2", -4),
        ("8/0", ZeroDivisionError), ("2+", ValueError),
        ("(1+2", ValueError), ("2**3", ValueError),
    ],
    # task3: glob_match(pattern, text) -> bool  (arg ist ein Tupel -> Splat)
    "task3": [
        (("abc", "abc"), True), (("a?c", "abc"), True), (("a?c", "ac"), False),
        (("a*c", "abbbc"), True), (("a*c", "ac"), True), (("*", ""), True),
        (("*", "anything"), True), (("", ""), True), (("", "x"), False),
        (("a*b*c", "axbyc"), True), (("a*c", "abcd"), False), (("he??o", "hello"), True),
        (("a\\*b", "a*b"), True), (("a\\*b", "aXb"), False), (("foo\\", "foo"), ValueError),
    ],
    # task4: eval2(s) -> int  (unaeres Minus)
    "task4": [
        ("-5", -5), ("3*-2", -6), ("-3*2", -6), ("2--3", 5),
        ("-(2+3)", -5), ("-(-4)", 4), ("2+3*4", 14), ("10/-2", -5),
        ("(1-10)/2", -4), ("7/-2", -3), ("-2*-2", 4), ("  -  5 ", -5),
        ("2+", ValueError), ("--", ValueError), ("5/-0", ZeroDivisionError),
    ],
    # task5: evaluate(tool_name, tool_input, prior_text) -> (blocked, reason)
    #   arg = 3-Tupel (Splat); erwartet = Bool; Vergleich NUR gegen [0] (reason nicht kanonisch)
    "task5": _T5,
    # task6: count_live_entries(text, stichtag) -> int  (arg = 2-Tupel)
    "task6": _T6,
}
FUNC = {"task1": "parse_dauer", "task2": "eval_ausdruck",
        "task3": "glob_match", "task4": "eval2",
        "task5": "evaluate", "task6": "count_live_entries"}
# Nur [0] des Rueckgabe-Tupels zaehlt bei task5 (reason-String ist frei/nicht kanonisch)
PROJECT = {"task5": (lambda r: r[0])}


def load_func(path, name):
    spec = importlib.util.spec_from_file_location("kandidat", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)          # Modul-Level-Code laeuft hier
    return getattr(mod, name)


def main():
    path, task = sys.argv[1], sys.argv[2]
    checks, name = CHECKS[task], FUNC[task]
    total = len(checks)
    try:
        fn = load_func(path, name)
    except Exception:
        print(f"SCORE 0 {total}"); return    # kein importierbarer Code / falscher Name
    passed = 0
    proj = PROJECT.get(task, (lambda r: r))   # task5: nur [0] zaehlt; sonst identisch
    for arg, expected in checks:
        call_args = arg if isinstance(arg, tuple) else (arg,)  # Tupel -> Splat (task3/5/6)
        if isinstance(expected, type) and issubclass(expected, BaseException):
            try:
                fn(*call_args)                # sollte werfen
            except expected:
                passed += 1
            except Exception:
                pass                          # falsche Exception -> fail
        else:
            try:
                if proj(fn(*call_args)) == expected:
                    passed += 1
            except Exception:
                pass
    print(f"SCORE {passed} {total}")


if __name__ == "__main__":
    main()

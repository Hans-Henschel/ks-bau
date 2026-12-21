"""Offline-Vertrag der versionierten KS-Monitoring-Konfiguration."""

import json
import re
from pathlib import Path

import yaml


ROOT = Path(__file__).resolve().parents[1] / "tools" / "monitoring"


def load():
    prom = yaml.safe_load((ROOT / "prometheus/prometheus.yml.vorlage").read_text(encoding="utf-8"))
    rules = yaml.safe_load((ROOT / "prometheus/ks_gruppen.rules.yml").read_text(encoding="utf-8"))
    source = yaml.safe_load((ROOT / "grafana/datasources/ks_prometheus.yaml").read_text(encoding="utf-8"))
    provider = yaml.safe_load((ROOT / "grafana/dashboards/provider.yaml").read_text(encoding="utf-8"))
    dashboard = json.loads((ROOT / "grafana/dashboards/ks_last_und_tor.json").read_text(encoding="utf-8"))
    return prom, rules, source, provider, dashboard


def test_load_and_provisioning():
    prom, rules, source, provider, dashboard = load()
    assert prom["global"]["scrape_interval"] == "15s"
    assert prom["rule_files"] == ["@@KS_REPO@@/tools/monitoring/prometheus/ks_gruppen.rules.yml"]
    assert source["datasources"][0]["uid"] == "ks-prometheus"
    # Grafana liest das Dashboard aus dem Hauptordner des aktuellen Arbeitslaufwerks
    # (#4205: Umzug G: -> D:; G: bleibt als Quelle, nicht mehr als Pfad).
    assert provider["providers"][0]["options"]["path"] == "D:/00_AI_Projekte/01_Bau_System/Bau_System/tools/monitoring/grafana/dashboards"
    assert len(rules["groups"][0]["rules"]) == 8
    assert dashboard["uid"] == "ks-last-tor"


def test_t4205_3_dashboard_und_lastsicht_regeln_filtern_c_d_g():
    """Faengt: Panels 6/22 und die Latenz-Regeln blieben auf `[CG]` fest verdrahtet;
    D: fehlte nach dem Umzug auf das neue Arbeitslaufwerk in Dashboard und Regeln."""
    _, rules, _, _, dashboard = load()
    for pid in (6, 22):
        panel = next(p for p in dashboard["panels"] if p["id"] == pid)
        treffer = [m.group(1) for t in panel["targets"]
                   for m in [re.search(r'volume=~"\[([A-Z]+)\]:', t["expr"])] if m]
        assert treffer and set(treffer) == {"CDG"}, (pid, treffer)
    latenz = [r for g in rules["groups"] if g["name"] == "ks_lastsicht"
              for r in g["rules"] if r["record"].startswith("ks:datentraeger")]
    assert len(latenz) == 2
    for r in latenz:
        assert re.search(r'volume=~"\[CDG\]:', r["expr"]), r["record"]
    # Panel 23 nutzt die Latenz-Regeln; sein Titel nennt die drei Laufwerke.
    panel23 = next(p for p in dashboard["panels"] if p["id"] == 23)
    assert "Datenträger C:/D:/G:" in panel23["title"]
    # kein Rueckfall auf [CG] irgendwo im Repo-Dashboard
    roh = (ROOT / "grafana/dashboards/ks_last_und_tor.json").read_text(encoding="utf-8")
    assert "[CG]" not in roh


def test_roles_only_python_and_precedence():
    prom, _, _, _, _ = load()
    windows = next(job for job in prom["scrape_configs"] if job["job_name"] == "windows")
    relabel = windows["metric_relabel_configs"]
    assert relabel[-1] == {"action": "labeldrop", "regex": "cmdline"}
    roles = [rule for rule in relabel[:-1] if rule["target_label"] == "ks_rolle"]
    assert [rule["replacement"] for rule in roles] == ["tests", "bauer", "pruefer"]

    def role(process, command, metric="windows_process_info"):
        assigned = ""
        for rule in roles:
            labels = {"__name__": metric, "process": process, "cmdline": command, "ks_rolle": assigned}
            value = rule["separator"].join(labels.get(label, "") for label in rule["source_labels"])
            if re.fullmatch(rule["regex"], value):
                assigned = rule["replacement"]
        return assigned

    assert role("python", r"C:\Python\python.exe -m pytest -n 4 tests") == "tests"
    assert role("python", r"python scripts\build.py --task-file X") == "bauer"
    assert role("python3", r"python3 scripts\gegencheck.py --pruef-art plan") == "pruefer"
    assert role("python", r"python scripts\kontra.py run") == "pruefer"
    assert role("python", r"python scripts\build.py -m pytest") == "tests"
    assert role("git", "git testgate") == ""
    assert role("powershell", "powershell pytest") == ""
    assert role("python", "python pytest", "windows_process_cpu_time_total") == ""


def test_script_name_from_real_relabel_rules():
    prom, rules, _, _, dashboard = load()
    windows = next(job for job in prom["scrape_configs"] if job["job_name"] == "windows")
    relabel = windows["metric_relabel_configs"]
    script_rules = [rule for rule in relabel if rule.get("target_label") == "ks_skript"]
    assert len(script_rules) == 2
    assert relabel.index(script_rules[-1]) < len(relabel) - 1

    def script(process, command, metric="windows_process_info"):
        assigned = ""
        for rule in script_rules:
            labels = {"__name__": metric, "process": process, "cmdline": command, "ks_skript": assigned}
            value = rule["separator"].join(labels.get(label, "") for label in rule["source_labels"])
            match = re.fullmatch(rule["regex"], value)
            if match:
                assigned = match.expand(rule["replacement"].replace("$1", r"\1"))
        return assigned

    assert script("python", r"python C:\x\scripts\welle_merge.py abschluss --execute") == "welle_merge.py"
    assert script("python", r"C:\x\scripts\welle_merge.py abschluss --execute") == ""
    assert script("python3", "/usr/bin/python3 tools/a/b.py --token=XYZ") == "b.py"
    assert script("python", "python -m pytest -n 4") == "pytest"
    assert script("python", 'python -c "print(1)"') == ""
    assert script("git", "git tools/a/x.py") == ""
    assert script("python", "python scripts/a.py scripts/b.py") == "a.py"
    assert script("python", "python -m pytest scripts/a.py") == "pytest"
    assert script("python", "python -m pytest --token ABC123.py") == "pytest"
    assert script("python", '"C:\\Program Files\\Python312\\python.exe" -u C:\\x\\scripts\\welle_merge.py --a b.py') == "welle_merge.py"
    assert script("python", r"python -X utf8 tools\run.py x.py") == "run.py"
    assert script("python", 'python -c "import a.py"') == ""
    assert script("python", r"C:\x\python.exe C:\y\secret_TOKEN123.txt a.py") == ""
    assert script("python", "cmd /c python a.py") == ""
    assert script("python", "python a.py --token=XYZ") == "a.py"
    assert script("python", "python a.py", "windows_process_cpu_time_total") == ""
    records = {rule["record"]: rule["expr"] for rule in rules["groups"][0]["rules"]}
    for suffix in ("anzahl", "cpu_kerne", "ram_bytes"):
        assert f"ks:python_skript_{suffix}" in records
        assert '"unbekannt"' in records[f"ks:python_skript_{suffix}"]
    assert "ks_skript" in records["ks:prozess_gruppe_info"]
    assert all("topk(10, ks:python_skript_" in panel["targets"][0]["expr"]
               for panel in dashboard["panels"] if panel["id"] in (9, 10))


def test_eltern_zuordnung_der_skript_rules():
    """Python ohne ks_skript wird ueber den Eltern-Prozess benannt (drei Faelle a/b/c)."""
    _, rules, _, _, _ = load()
    records = {rule["record"]: rule["expr"] for rule in rules["groups"][0]["rules"]}
    assert list(records) == [
        "ks:prozess_gruppe_info",
        "ks:gruppe_cpu_kerne",
        "ks:gruppe_ram_bytes",
        "ks:gruppe_anzahl",
        "ks:python_rolle_anzahl",
        "ks:python_skript_anzahl",
        "ks:python_skript_cpu_kerne",
        "ks:python_skript_ram_bytes",
    ]
    for suffix in ("anzahl", "cpu_kerne", "ram_bytes"):
        expr = records[f"ks:python_skript_{suffix}"]
        # (a) Eltern hat einen Skriptnamen -> "<eltern_skript> (Helfer)".
        assert '"ks_skript", "$1", "eltern_anzeige", "(.+)"' in expr
        assert '"eltern_anzeige", "$1 (Helfer)", "ks_skript", "(.+)"' in expr
        # (b) Eltern ist kein python/python3 -> "<eltern_process> (Helfer)".
        assert 'windows_process_info{process!~"python|python3"}' in expr
        # (c) Eltern unbekannt oder python ohne Namen -> "unbekannt".
        assert '"ks_skript", "unbekannt", "process", "(.*)"' in expr
        # Join eine Ebene: creating_process_id (Kind) gegen process_id (Eltern).
        assert '"eltern_pid", "$1", "creating_process_id", "(.*)"' in expr
        assert '"eltern_pid", "$1", "process_id", "(.+)"' in expr
        # Schutz gegen PID-Wiederverwendung: Elternseite auf eindeutige eltern_pid gefiltert.
        assert "count by (eltern_pid)" in expr
        assert "== 1" in expr
        assert "group_left(eltern_anzeige)" in expr


def test_disjoint_groups_and_rest():
    _, rules, _, _, _ = load()
    expr = rules["groups"][0]["rules"][0]["expr"]
    # Extract the actual PromQL selector regular expressions, not a duplicate classification table.
    selectors = dict(re.findall(r'windows_process_info\{process=~"([^"]+)"\}, "gruppe", "([^"]+)"', expr))
    assert 'windows_process_info{process=~"python|python3",ks_rolle=' in expr
    selectors["python|python3"] = "tests_python"
    assert "process!~" in expr
    rest = re.search(r'process!~"([^"]+)"', expr).group(1)
    literal_selectors = dict(re.findall(r'windows_process_info\{process="([^"]+)"\}, "gruppe", "([^"]+)"', expr))
    # The complement must be exactly the union of all positive selectors plus Idle.
    positive = [part for regex in selectors for part in regex.split("|")]
    positive += list(literal_selectors)
    assert set(rest.split("|")) == set(positive + ["Idle"])
    assert re.fullmatch(rest.replace("\\\\", "\\"), "Idle")
    assert re.fullmatch(rest.replace("\\\\", "\\"), "System")
    for process, expected in [
        ("opencode", "opencode"), ("claude", "claude"),
        ("python3", "tests_python"), ("MsMpEng", "virenschutz"),
        ("git", "git_shell"), ("git-upload-pack", "git_shell"),
        ("powershell", "git_shell"), ("bash", "git_shell"),
        ("conhost", "git_shell"), ("OpenConsole", "git_shell"),
        ("WindowsTerminal", "git_shell"), ("chrome", "browser_apps"),
        ("System", "windows_system"), ("svchost", "windows_system"),
        ("Memory Compression", "windows_system"), ("msedgewebview2", "browser_apps"),
        ("grafana", "monitoring"), ("prometheus", "monitoring"),
        ("com.docker.backend", "wsl_docker"), ("wslhost", "wsl_docker"),
        ("Registry", "windows_system"), ("Secure System", "windows_system"),
        ("csrss", "windows_system"), ("RuntimeBroker", "windows_system"),
        ("dllhost", "windows_system"), ("fontdrvhost", "windows_system"),
        ("WUDFHost", "windows_system"), ("NVDisplay.Container", "windows_system"),
        ("Notion", "browser_apps"), ("steamwebhelper", "browser_apps"),
        ("Creative Cloud UI Helper", "browser_apps"), ("AdobeCollabSync", "browser_apps"),
        ("crashpad_handler", "browser_apps"), ("ms-teams", "browser_apps"),
        ("OneDrive.Sync.Service", "browser_apps"), ("OneDrive", "browser_apps"),
        ("GoogleDriveFS", "browser_apps"), ("explorer", "windows_system"),
        ("dwm", "windows_system"), ("SearchIndexer", "windows_system"),
        ("tailscaled", "rest"), ("sleep", "rest"), ("vmwp", "rest"),
        ("Idle", None),
    ]:
        groups = [group for regex, group in selectors.items() if re.fullmatch(regex.replace("\\\\", "\\"), process)]
        groups += [group for literal, group in literal_selectors.items() if process == literal]
        assert len(groups) <= 1, (process, groups)
        if process == "Idle":
            assert not groups and re.fullmatch(rest.replace("\\\\", "\\"), process)
            continue
        if not re.fullmatch(rest.replace("\\\\", "\\"), process):
            assert not groups and expected == "rest"
        else:
            assert groups == [expected]

    # No root assignment means CPU, RAM and process counts cannot include Idle.
    assert not any(re.fullmatch(regex.replace("\\\\", "\\"), "Idle") for regex in selectors)
    assert "Idle" not in literal_selectors


def test_dashboard_datasource_and_panels():
    _, _, _, _, dashboard = load()
    assert dashboard["title"] == "KS – Last & Tor"
    assert dashboard["uid"] == "ks-last-tor"
    # Text-Panels (R1: „Abdeckung unbekannt“) haben keine Datenquelle.
    assert all(panel["datasource"]["uid"] == "ks-prometheus" for panel in dashboard["panels"]
               if panel["type"] not in ("row", "text"))
    assert dashboard["panels"][0]["fieldConfig"]["defaults"]["max"] == 24
    for panel in dashboard["panels"][:3]:
        overrides = {item["matcher"]["options"]: dict((prop["id"], prop["value"]) for prop in item["properties"])
                     for item in panel["fieldConfig"]["overrides"]}
        assert overrides["git_shell"]["displayName"] == "Git/Shell"
        for key, name, color in [
            ("windows_system", "Windows-System", "#EAB839"),
            ("browser_apps", "Browser & App-Oberflächen", "#5794F2"),
            ("monitoring", "Monitoring (Messung selbst)", "#B877D9"),
            ("rest", "Rest", "#808080"),
        ]:
            assert overrides[key] == {"displayName": name, "color": {"mode": "fixed", "fixedColor": color}}
    assert any("topk(10" in target["expr"] for panel in dashboard["panels"] for target in panel.get("targets", []))


def test_lastsicht_regeln_und_panels_begrenzt_und_aus_bestand():
    """W-TESTGATE-LASTSICHT-1 (M1, Beispiele 6/7): neue Regeln nur als
    Verbindung vorhandener Reihen, feste Labels; Panels nur auf bekannte
    Reihen/Regeln; kein neues Scrape-Ziel. Halter-Puls und Live-Laufsicht
    entfielen mit W-ABBAU-8."""
    import sys
    scripts = ROOT.parents[1] / "scripts"
    if str(scripts) not in sys.path:
        sys.path.insert(0, str(scripts))
    import tor_metrik
    import welle_merge  # noqa: F401  Import initialisiert Ausgabepufferung und die Prozessstart-Zaehlstelle.

    prom, rules, _, _, dashboard = load()
    assert [g["name"] for g in rules["groups"]] == [
        "ks_prozessgruppen", "ks_lastsicht", "ks_testbaum", "ks_gesamtlast",
        "ks_ohne_zuordnung", "ks_set_phase"]
    neu = {r["record"]: r["expr"] for r in rules["groups"][1]["rules"]}
    assert set(neu) == {
        "ks:cpu_kern_auslastung", "ks:datentraeger_lese_latenz_sekunden",
        "ks:datentraeger_schreib_latenz_sekunden"}
    assert "[1m]" in neu["ks:cpu_kern_auslastung"]
    # Gruppierungen nur nach festen Dimensionen (Beispiel 7): set, core, volume.
    for expr in neu.values():
        for gruppe in re.findall(r"(?:by|on) ?\(([^)]*)\)", expr):
            assert {g.strip() for g in gruppe.split(",")} <= {"set", "core", "volume"}
    assert prom["global"]["scrape_interval"] == "15s"  # kein neues Intervall

    panels = dashboard["panels"]
    zeilen = [p for p in panels if p["type"] == "row" and p["title"].startswith("Lastsicht")]
    assert [z["title"] for z in zeilen] == ["Lastsicht – Engpässe, Prozessstarts"]
    unten = [p for p in panels if p["gridPos"]["y"] > zeilen[0]["gridPos"]["y"]
             and p["type"] != "row" and p["id"] <= 29]
    assert len(unten) == 9  # 21-29 (inkl. Text-Panel 29)
    bekannte_ks = set(neu) | {"ks:gruppe_cpu_kerne"}
    start_namen = {eintrag[0] for eintrag in tor_metrik._START_ZAEHLER.values()}
    texte = [p for p in unten if p["type"] == "text"]
    assert len(texte) == 1 and "unbekannt, nie 0" in texte[0]["options"]["content"]
    assert "Werkzeug-Kinder der Modell-CLIs" in texte[0]["options"]["content"]
    alle_ausdruecke = []
    for panel in unten:
        if panel["type"] == "text":
            continue
        assert panel["datasource"]["uid"] == "ks-prometheus"
        for target in panel["targets"]:
            expr = target["expr"]
            alle_ausdruecke.append(expr)
            assert set(re.findall(r"\bks:[a-z_]+\b", expr)) <= bekannte_ks, expr
            assert set(re.findall(r"\bks_prozessstart_\w+\b", expr)) <= start_namen, expr
            for gruppe in re.findall(r"by \(([^)]*)\)", expr):
                assert {g.strip() for g in gruppe.split(",")} <= {
                    "art", "ergebnis", "set"}
            assert "process_id" not in expr and "cmdline" not in expr
    # R1 (G): kein allgemeines „run nicht erfasst“ mehr; Laufzeit getrennt.
    assert not any("nicht_erfasst" in expr for expr in alle_ausdruecke)
    assert any("ks_prozessstart_laufzeit_sekunden_summe_total" in e for e in alle_ausdruecke)


def test_testbaum_regel_und_getrennte_panels():
    _, rules, _, _, dashboard = load()
    gruppe = next(g for g in rules["groups"] if g["name"] == "ks_testbaum")
    assert len(gruppe["rules"]) == 1
    rule = gruppe["rules"][0]
    assert rule["record"] == "ks:testbaum_cpu_kerne"
    expr = rule["expr"]
    assert "rate(ks_testbaum_cpu_seconds_total" in expr and "[1m]" in expr
    assert "sum by (job, instance, ursprung, runner)" in expr
    assert 'mode=~"user|kernel"' in expr
    assert "ks_testbaum_generation_zeitpunkt_seconds <= time() - 60" in expr
    assert "process_info" not in expr and "process_id" not in expr
    panels = [p for p in dashboard["panels"] if 30 <= p["id"] <= 32]  # 40-45: Startkoordination
    assert {p["id"] for p in panels} == {30, 31, 32}
    assert all(p["datasource"]["uid"] == "ks-prometheus" for p in panels)
    assert all("unvollständig" in (p.get("description", "") + str(p["targets"]))
               or "Untergrenze" in p["description"] for p in panels)
    by_id = {p["id"]: p for p in panels}
    assert by_id[30]["fieldConfig"]["defaults"]["unit"] == "none"
    assert by_id[31]["fieldConfig"]["defaults"]["unit"] == "s"
    assert " > 30" in by_id[30]["targets"][0]["expr"]
    assert len(by_id[32]["targets"]) == 4
    # Gruppenansicht wird nicht umgedeutet oder mit dem Testbaum addiert.
    assert dashboard["panels"][0]["targets"][0]["expr"] == "ks:gruppe_cpu_kerne"


def test_startkoordination_panels_nennen_metriken_des_erzeugers():
    """W7-E2: PromQL der Felder gegen die Metrik-Namen des Moduls, keine zweite Liste."""
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
    import startkoordination

    _, _, _, _, dashboard = load()
    by_id = {p["id"]: p for p in dashboard["panels"]}
    assert {40, 41, 42, 43, 44, 45} <= set(by_id)
    assert by_id[40]["type"] == "row" and by_id[40]["gridPos"]["y"] > by_id[32]["gridPos"]["y"]
    startpanels = [by_id[i] for i in (41, 42, 43, 44, 45)]
    rang_metriken = {"ks_start_vorrang_total", "ks_start_rang_stand_zeitpunkt_seconds"}
    dashboard_metriken = set(startkoordination.METRIKEN) | {"ks_start_vorrang_total"}
    assert all(p["datasource"]["uid"] == "ks-prometheus" for p in startpanels)
    benutzt = set()
    for panel in startpanels:
        for target in panel["targets"]:
            namen = set(re.findall(r"ks_start_[a-z_]+", target["expr"]))
            assert namen and namen <= dashboard_metriken, target["expr"]
            assert target["expr"].count("(") == target["expr"].count(")")
            benutzt |= namen
    assert benutzt == dashboard_metriken
    # Erzeuger schreibt genau diese Namen
    text = startkoordination.prom_text([], {}, 1.0)
    assert set(re.findall(r"^# TYPE (\S+) ", text, re.M)) == set(startkoordination.METRIKEN)
    rang_text = startkoordination.prom_rang_text({}, 1.0)
    assert set(re.findall(r"^# TYPE (\S+) ", rang_text, re.M)) == rang_metriken
    assert "ks_start_vorrang_total" not in text
    assert by_id[44]["targets"][1]["expr"] == "sum by (stelle) (ks_start_vorrang_total)"
    assert by_id[41]["targets"][0]["expr"] == "sum(ks_start_wartend)"
    assert "ks_start_wartend > 0" in [t["expr"] for t in by_id[43]["targets"]]
    assert by_id[43]["title"] == "Wer wartet" and by_id[41]["title"] == "Wartende Starts"
    # vorhandene Gruppen unveraendert: kein Startkoordinations-Feld in den alten Panels
    assert not any("ks_start_wartend" in t["expr"] for p in dashboard["panels"]
                   if p["id"] < 40 for t in p.get("targets", []))



def test_wartezeit_panel_58_metriken_und_keine_daten(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts"))
    import wartezeit_auswertung

    _, _, _, _, dashboard = load()
    panels = dashboard["panels"]
    by_id = {p["id"]: p for p in panels}
    panel = by_id[58]
    assert panel["type"] == "table"
    assert panel["title"] == "Wartezeit und Laufzeit je Stelle (7 Tage)"
    assert panels.index(by_id[47]) < panels.index(panel) < panels.index(by_id[53])
    assert panel["gridPos"]["y"] > by_id[47]["gridPos"]["y"]  # unter der Zeile Gesamtlast (feste Zahl entfiel mit GL-23)
    assert panel["gridPos"]["y"] + panel["gridPos"]["h"] <= by_id[53]["gridPos"]["y"]
    assert panel["fieldConfig"]["defaults"]["noValue"] == "keine Daten"
    assert "nicht nur Rangfolge" in panel["description"]
    assert panel["datasource"]["uid"] == "ks-prometheus"
    benutzt = set()
    for target in panel["targets"]:
        assert target["instant"] is True and target["format"] == "table"
        assert "vector(0)" not in target["expr"]
        benutzt |= set(re.findall(r"ks_[a-z_]+", target["expr"]))
    assert benutzt == set(wartezeit_auswertung.METRIKEN) - {
        "ks_wartezeit_auswertung_zeitpunkt_seconds"}
    assert panel["transformations"][0]["options"] == {
        "byField": "stelle", "mode": "outerTabular"}


def test_runner_spalte_und_panel_46():
    _, _, _, _, dashboard = load()
    by_id = {p["id"]: p for p in dashboard["panels"]}
    assert by_id[46]["title"] == "Wer läuft (eingelassen)" and by_id[46]["type"] == "table"
    assert by_id[46]["targets"][0]["expr"] == "ks_start_eingelassen > 0"
    assert by_id[46]["targets"][0]["format"] == "table" and by_id[46]["targets"][0]["instant"] is True
    assert by_id[46]["description"].startswith("Grenze:")
    organize = [t for t in by_id[43]["transformations"] if t["id"] == "organize"][0]
    assert organize["options"]["renameByName"]["runner"] == "Runner"
    join = [t for t in by_id[43]["transformations"] if t["id"] == "joinByField"][0]
    assert join["options"]["mode"] == "outerTabular"  # gleiche Stelle, anderer Runner: nicht zusammenwerfen
    boxen = [(p["gridPos"]["x"], p["gridPos"]["y"], p["gridPos"]["w"], p["gridPos"]["h"])
             for i, p in sorted(by_id.items()) if 41 <= i <= 46]
    for a in range(len(boxen)):
        for b in range(a + 1, len(boxen)):
            (x1, y1, w1, h1), (x2, y2, w2, h2) = boxen[a], boxen[b]
            assert x1 + w1 <= x2 or x2 + w2 <= x1 or y1 + h1 <= y2 or y2 + h2 <= y1, (a, b)


def test_gesamtlast_rules_aus_hostquelle_und_testlauf_signalen():
    _, rules, _, _, _ = load()
    gruppe = next(g for g in rules["groups"] if g["name"] == "ks_gesamtlast")
    records = {r["record"]: r["expr"] for r in gruppe["rules"]}
    assert len(gruppe["rules"]) == 5
    assert set(records) == {
        "ks:host_cpu_prozent", "ks:host_cpu_ueber_90", "ks:testlauf_aktiv",
        "ks:host_cpu_prozent_ruhe", "ks:speicher_commit_anteil",
    }
    cpu = records["ks:host_cpu_prozent"]
    assert cpu == '100 * (1 - avg(rate(windows_cpu_time_total{mode="idle"}[1m])))'
    producer = (ROOT.parents[1] / "scripts/lastsicht.py").read_text(encoding="utf-8")
    assert cpu in producer  # kein Prozess-Summen-Ersatz fuer die Gesamtlast
    assert records["ks:host_cpu_ueber_90"] == "ks:host_cpu_prozent > bool 90"
    assert records["ks:testlauf_aktiv"] == (
        '((count(windows_process_info{ks_rolle="tests"}) > bool 0 or vector(0)) + '
        '(sum(ks:testbaum_cpu_kerne{job="windows"}) > bool 0.1 or vector(0))) > bool 0'
    )  # GL25-R7 Nachfuehrung: nur Haupt-PC-Job zaehlt, vorher ohne Rechnerfilter
    assert records["ks:host_cpu_prozent_ruhe"] == (
        "ks:host_cpu_prozent and on() (ks:testlauf_aktiv == 0)"
    )
    assert records["ks:speicher_commit_anteil"] == (
        "max(windows_memory_committed_bytes) / max(windows_memory_commit_limit)"
    )


def test_gesamtlast_panels_ausdruecke_schwelle_und_raster():
    _, _, _, _, dashboard = load()
    panels = dashboard["panels"]
    ids = [p["id"] for p in panels]
    assert len(ids) == len(set(ids))
    by_id = {p["id"]: p for p in panels}
    assert by_id[47]["title"] == "Gesamtlast (Z1)"
    assert by_id[47]["type"] == "row" and not by_id[47]["collapsed"]
    davor = panels[:panels.index(by_id[47])]
    ende = max(p["gridPos"]["y"] + p["gridPos"]["h"] for p in davor)  # lueckenlos statt fester Zahl (GL-23)
    assert by_id[47]["gridPos"] == {"x": 0, "y": ende, "w": 24, "h": 1}
    expected = {
        48: ("timeseries", "ks:host_cpu_prozent"),
        49: ("stat", "100 * avg_over_time(ks:host_cpu_ueber_90[24h])"),
        50: ("stat", "100 * avg_over_time(ks:host_cpu_ueber_90[7d])"),
        51: ("stat", "avg_over_time(ks:host_cpu_prozent_ruhe[24h])"),
        52: ("timeseries", "100 * ks:speicher_commit_anteil"),
    }
    # 53-57 gehoeren zu GL-4a (tests/test_monitoring_ohne_zuordnung.py).
    assert {p["id"] for p in panels if 47 <= p["id"] <= 52} == {47, *expected}
    for ident, (kind, expr) in expected.items():
        panel = by_id[ident]
        assert panel["type"] == kind
        assert panel["targets"][0]["expr"] == expr
        assert panel["datasource"] == {"type": "prometheus", "uid": "ks-prometheus"}
        assert panel["fieldConfig"]["defaults"]["unit"] == "percent"
        assert panel["fieldConfig"]["defaults"]["max"] == 100
        if kind == "stat":
            assert panel["targets"][0]["instant"] is True
    cpu = by_id[48]["fieldConfig"]["defaults"]
    assert cpu["thresholds"]["steps"][-1]["value"] == 90
    assert cpu["custom"]["thresholdsStyle"]["mode"] == "line"
    # Neue Elemente auch gegen alle alten Panels pruefen, nicht nur untereinander.
    for panel in (p for p in panels if p["id"] >= 47):
        a = panel["gridPos"]
        assert 0 <= a["x"] and a["x"] + a["w"] <= 24
        for other in panels:
            if panel["id"] == other["id"]:
                continue
            b = other["gridPos"]
            assert (a["x"] + a["w"] <= b["x"] or b["x"] + b["w"] <= a["x"]
                    or a["y"] + a["h"] <= b["y"] or b["y"] + b["h"] <= a["y"]), (
                        panel["id"], other["id"])


def test_verbrauch_je_ticket_gl18_zeile_und_vier_felder():
    # Prueft nur die Dashboard-JSON; Darstellung in Grafana und Werte in Prometheus nicht.
    _, _, _, _, dashboard = load()
    panels = dashboard["panels"]
    ids = [p["id"] for p in panels]
    assert len(ids) == len(set(ids))
    by_id = {p["id"]: p for p in panels}
    row = by_id[59]
    assert row["title"] == "Verbrauch je Ticket (GL-18)"
    assert row["type"] == "row" and not row["collapsed"]
    assert "datasource" not in row
    assert row["gridPos"] == {"x": 0, "y": 196, "w": 24, "h": 1}
    assert row["gridPos"]["y"] == max(p["gridPos"]["y"] + p["gridPos"]["h"]
                                      for p in panels if p["id"] != 59 and p["id"] < 59)
    expected = {
        60: ("timeseries", "CPU-Kerne je Ticket",
             "sum by (set) (rate(ks_cpu_sekunden_total[5m]))", "none",
             {"x": 0, "y": 197, "w": 12, "h": 8}),
        61: ("bargauge", "CPU-Sekunden je Ticket im gewählten Zeitraum",
             "sum by (set) (increase(ks_cpu_sekunden_total[$__range]))", "s",
             {"x": 12, "y": 197, "w": 12, "h": 8}),
        62: ("timeseries", "RAM je Ticket (nur frische Werte)",
             "sum by (set) (ks_ram_bytes and on(set,art) (time() - ks_ram_zuletzt_sekunden < 45))",
             "bytes", {"x": 0, "y": 205, "w": 12, "h": 8}),
        63: ("stat", "Deckung",
             'sum(increase(ks_cpu_sekunden_total[$__range])) / '
             'sum(increase(windows_cpu_time_total{mode!="idle"}[$__range]))',
             "percentunit", {"x": 12, "y": 205, "w": 12, "h": 6}),
    }
    assert {p["id"] for p in panels if 59 <= p["id"] < 70} == {59, *expected}
    for ident, (kind, title, expr, unit, grid) in expected.items():
        panel = by_id[ident]
        assert panel["type"] == kind
        assert panel["title"] == title
        assert [t["expr"] for t in panel["targets"]] == [expr]
        assert panel["datasource"] == {"type": "prometheus", "uid": "ks-prometheus"}
        assert panel["fieldConfig"]["defaults"]["unit"] == unit
        assert panel["gridPos"] == grid
    for ident in (60, 61, 62):
        assert by_id[ident]["targets"][0]["legendFormat"] == "{{set}}"
    for ident in (61, 63):
        assert by_id[ident]["targets"][0]["instant"] is True
    assert by_id[63]["description"].endswith(
        "Rest: Defender, WSL, Claude-App, nicht angeschlossene Werkzeuge")


def _alle_panels(panels):
    for panel in panels:
        yield panel
        yield from _alle_panels(panel.get("panels", []))


def test_set_phase_dashboard_form_gl23():
    """GL-23 E2a: Variable, drei Zeilen, Wertzuordnung, Set-Filter, erlaubte Reihen."""
    _, rules, _, _, dashboard = load()
    variable = next(v for v in dashboard["templating"]["list"] if v["name"] == "set")
    assert variable["type"] == "query" and variable["datasource"]["uid"] == "ks-prometheus"
    assert variable["multi"] is True and variable["includeAll"] is True
    assert variable["allValue"] == ".+"
    assert variable["query"] == "label_values(ks:set_bekannt, set)"

    panels = dashboard["panels"]
    alle = list(_alle_panels(panels))
    ids = [p["id"] for p in alle]
    assert len(ids) == len(set(ids))
    reihen = {p["title"]: p for p in panels if p["type"] == "row"}
    zeile_a = reihen["Phase je Set — jetzt und aktiv"]
    zeile_b = reihen["Wartet auf Hans"]
    zeile_c = reihen["Ruhend"]
    assert zeile_a["collapsed"] is False
    assert zeile_b["collapsed"] is True and zeile_b["panels"]
    assert zeile_c["collapsed"] is True and zeile_c["panels"]

    erlaubt = {"ks:set_phase_code", "ks:set_inaktiv_sekunden", "ks:set_bekannt", "ks:set_phase_jetzt",
               "ks_set_wartet_auf_hans", "ks_set_ci_laeuft", "ks_set_extern_stand_zeitpunkt_sekunden"}
    # IDs 70-99 gehören GL-23; ab 100 folgen spätere Zeilen (z. B. Mini-Last GL-25), Bereich nur abgegrenzt, Prüfung unverändert
    gl23 = [p for p in alle if 70 <= p["id"] < 100 and p["type"] != "row"]
    ohne_filter = {"Wartet auf Hans", "Stand der Wartet-Anzeige"}
    erwartete_map = {"0": ("Ruhend", "#808080"), "1": ("Graph-Rahmen", "#5794F2"),
                     "2": ("Modell-Lauf", "#B877D9"), "3": ("Prüfen/Audit", "#EAB839"),
                     "4": ("Bauen", "#FF9830"), "5": ("Landen", "#73BF69")}
    verlaeufe = []
    for panel in gl23:
        assert "timeFrom" not in panel and "timeShift" not in panel
        assert panel["datasource"]["uid"] == "ks-prometheus"
        for ziel in panel["targets"]:
            expr = ziel["expr"]
            namen = set(re.findall(r"\b(?:ks:set_\w+|ks_set_\w+)\b", expr))
            assert namen and namen <= erlaubt, expr
            if panel["title"] in ohne_filter:
                assert "$set" not in expr
            else:
                assert 'set=~"$set"' in expr, expr
        if panel["type"] == "state-timeline":
            verlaeufe.append(panel)
            assert "Prüfen und Audit sind eine Spur; Plan ist nicht messbar" in panel["description"] or \
                panel["title"] in ("Wartet auf Hans (je Set)", "CI läuft")
    assert len(verlaeufe) == 4
    for panel in verlaeufe:
        werte = panel["fieldConfig"]["defaults"]["mappings"][0]["options"]
        if panel["id"] in (71, 78):
            assert {k: (v["text"], v["color"]) for k, v in werte.items()} == erwartete_map
            assert "120 s" in panel["description"] and "3600 s" in panel["description"]
    tabelle = next(p for p in gl23 if p["type"] == "table")
    assert tabelle["targets"][0]["expr"].startswith("ks:set_phase_jetzt")
    assert all("ks:set_phase_code" not in z["expr"] for z in tabelle["targets"])
    phase = next(o for o in tabelle["fieldConfig"]["overrides"]
                 if o["matcher"]["options"] == "Phase")["properties"][0]["value"][0]["options"]
    assert phase["9"]["text"] == "Nicht gemessen"
    assert {k: (v["text"], v["color"]) for k, v in phase.items() if k != "9"} == erwartete_map
    stand = next(p for p in gl23 if p["title"] == "Stand der Wartet-Anzeige")
    schritte = stand["fieldConfig"]["defaults"]["thresholds"]["steps"]
    assert [s["value"] for s in schritte] == [None, 300, 600.001]

    # Reihenfolge und Lueckenlosigkeit: Panels 1-10, Zeilen A, B, C, dann "Lastsicht".
    folge = [p["title"] for p in panels if p["type"] == "row"][:4]
    assert folge == ["Phase je Set — jetzt und aktiv", "Wartet auf Hans", "Ruhend",
                     "Lastsicht – Engpässe, Prozessstarts"]
    for zeile in panels:
        if zeile["type"] != "row":
            continue
        davor = [p for p in panels[:panels.index(zeile)]]
        ende = max((p["gridPos"]["y"] + p["gridPos"]["h"] for p in davor), default=0)
        if zeile["title"] in ("Phase je Set — jetzt und aktiv", "Wartet auf Hans", "Ruhend") \
                or zeile["title"].startswith("Lastsicht"):
            assert zeile["gridPos"]["y"] == ende, zeile["title"]
    # Regeln: Gruppe ks_set_phase hat genau die vier Aufnahmen.
    gruppe = next(g for g in rules["groups"] if g["name"] == "ks_set_phase")
    assert [r["record"] for r in gruppe["rules"]] == [
        "ks:set_phase_code", "ks:set_inaktiv_sekunden", "ks:set_bekannt", "ks:set_phase_jetzt"]


# GL-23 (#3642): test_tor_panels_match_producer_and_share_dashboard_time mit den Tor-Panels (11-17) abgebaut.


def _relabel_anwenden(relabel, labels):
    """Prometheus-Semantik fuer die hier genutzten Aktionen: replace (voll verankert, $1 -> Gruppe 1) und labeldrop."""
    labels = dict(labels)
    for r in relabel:
        regex = re.compile("^(?:" + r["regex"] + ")$")
        if r.get("action") == "labeldrop":
            labels = {k: v for k, v in labels.items() if not regex.match(k)}
            continue
        assert r.get("action", "replace") == "replace"
        sep = r.get("separator", ";")
        quelle = sep.join(labels.get(n, "") for n in r["source_labels"])
        m = regex.match(quelle)
        if m:
            labels[r["target_label"]] = m.expand(r.get("replacement", "$1").replace("$1", r"\1"))
    return labels


def _mini_pruefen(prom):
    jobs = {job["job_name"]: job for job in prom["scrape_configs"]}
    assert "windows_mini" in jobs
    mini = jobs["windows_mini"]
    assert [t for sc in mini["static_configs"] for t in sc["targets"]] == ["hans-mini:9182"]
    relabel = mini["metric_relabel_configs"]
    drop = [i for i, r in enumerate(relabel) if r.get("action") == "labeldrop" and r.get("regex") == "cmdline"]
    rename = [i for i, r in enumerate(relabel) if r.get("target_label") == "__name__"]
    assert len(drop) == 1 and len(rename) == 1
    assert drop[0] < rename[0]
    for name in ("windows_cpu_time_total", "windows_memory_available_bytes",
                 "windows_logical_disk_free_bytes", "windows_process_info"):
        out = _relabel_anwenden(relabel, {"__name__": name})
        assert out["__name__"] == "windows_mini_" + name[len("windows_"):]
    fremd = _relabel_anwenden(relabel, {"__name__": "ks_testbaum_cpu_seconds_total"})
    assert fremd["__name__"] == "ks_testbaum_cpu_seconds_total"
    out = _relabel_anwenden(relabel, {"__name__": "windows_cpu_time_total",
                                      "cmdline": "x --token geheim", "mode": "idle"})
    assert "cmdline" not in out and out["mode"] == "idle"
    assert out["__name__"] == "windows_mini_cpu_time_total"
    assert [t for sc in jobs["windows"]["static_configs"] for t in sc["targets"]] == ["localhost:9182"]


def test_windows_mini_job_gl25_r7():
    """GL25-R7: Mini-Scrape-Job in der Vorlage, cmdline weg, Namen windows_ -> windows_mini_.

    Faengt: Job fehlt, falsches Ziel, Umbenennung vor dem cmdline-labeldrop, Umbenennung nur einzelner Namen,
    cmdline bleibt erhalten. Faengt nicht: Erreichbarkeit (Abnahme Beispiel 14).
    """
    prom, _, _, _, _ = load()
    _mini_pruefen(prom)


def test_testlauf_aktiv_zaehlt_nur_haupt_pc_gl25_r7():
    """Faengt: Mini-ks_testbaum_* (job=windows_mini) schalten ks:testlauf_aktiv ein und
    nehmen dem Haupt-PC die Ruhe-Last (ks:host_cpu_prozent_ruhe). Faengt nicht: Live-Werte."""
    prom, rules, _, _, _ = load()
    jobs = {j["job_name"] for j in prom["scrape_configs"]}
    assert {"windows", "windows_mini"} <= jobs
    gruppe = next(g for g in rules["groups"] if g["name"] == "ks_gesamtlast")
    expr = next(r["expr"] for r in gruppe["rules"] if r["record"] == "ks:testlauf_aktiv")
    assert 'ks:testbaum_cpu_kerne{job="windows"}' in expr
    assert "windows_mini" not in expr
    assert "sum(ks:testbaum_cpu_kerne)" not in expr  # ungefiltert = Mini zaehlt mit


def test_windows_mini_pruefung_wird_rot_bei_verdorbener_umbenennung():
    """Verdorbene Kopie (Regex nur windows_process_info): die Pruefung muss anschlagen."""
    prom, _, _, _, _ = load()
    for job in prom["scrape_configs"]:
        if job["job_name"] == "windows_mini":
            for r in job["metric_relabel_configs"]:
                if r.get("target_label") == "__name__":
                    r["regex"] = "windows_(process_info)"
    import pytest
    with pytest.raises(AssertionError):
        _mini_pruefen(prom)


def test_dashboard_mini_last_zeile():
    """GL-25 R7: Zeile Mini (hans-mini) nutzt nur den Job windows_mini (fängt falsche Namen/Job im JSON, nicht die Anzeige)."""
    _, _, _, _, dashboard = load()
    panels = dashboard["panels"]
    ids = [p["id"] for p in panels]
    assert len(ids) == len(set(ids))
    assert any(p["type"] == "row" and p["title"] == "Mini (hans-mini)" for p in panels)
    mini = [p for p in panels if p["title"].startswith("Mini:")]
    assert len(mini) == 14
    for p in mini:
        for t in p["targets"]:
            expr = t["expr"]
            if "ks_testbaum" in expr:
                assert 'job="windows_mini"' in expr, expr
            else:
                assert "windows_mini_" in expr, expr
            assert re.search(r'(?<![\w"])windows_(?!mini_)', expr) is None, expr
            if "ks:" in expr:  # Regeln nur mit Job-Filter auf den Mini
                assert all('{job="windows_mini"}' in m.group(0) for m in re.finditer(r"ks:\w+(\{[^}]*\})?", expr)), expr
                assert all("{" in m.group(0) for m in re.finditer(r"ks:\w+(\{[^}]*\})?", expr)), expr
    alle = " ".join(t["expr"] for p in mini for t in p["targets"])
    assert 'windows_mini_logical_disk_free_bytes{volume="C:"}' in alle
    # Gitter: Mini-Panels überlappen weder einander noch die übrigen
    for a in mini:
        for b in panels:
            if a is b or b["type"] == "row" and "gridPos" not in b:
                continue
            ga, gb = a["gridPos"], b["gridPos"]
            assert (ga["x"] + ga["w"] <= gb["x"] or gb["x"] + gb["w"] <= ga["x"]
                    or ga["y"] + ga["h"] <= gb["y"] or gb["y"] + gb["h"] <= ga["y"]), (a["id"], b["id"])

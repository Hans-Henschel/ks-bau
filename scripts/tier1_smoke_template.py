"""Tier-1-Pre-Live-Smoke Template fuer Persona-Schablonen-Wellen.

Pattern aus PROT_2026-05-05 W5.D / W6.D / W7.D abstrahiert.

Usage:
    python scripts/tier1_smoke_template.py SPECIALIST_ID [EXPECTED_TOOLS_CSV]
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

if len(sys.argv) < 2:
    print("Usage: tier1_smoke_template.py SPECIALIST_ID [EXPECTED_TOOLS_CSV]")
    sys.exit(1)

import yaml

SPECIALIST_ID = sys.argv[1]
EXPECTED_TOOLS = sys.argv[2].split(",") if len(sys.argv) > 2 else []
DELEGATE_TOOL = "delegate_to_" + SPECIALIST_ID

results = []

try:
    from regie_tools_schema import REGIE_TOOLS
    tool = next((t for t in REGIE_TOOLS if t.get("name") == DELEGATE_TOOL), None)
    req = tool["input_schema"].get("required", []) if tool else []
    results.append(("1.1 Tool-Schema " + DELEGATE_TOOL, tool is not None, "required=" + str(req)))
except Exception as e:
    results.append(("1.1 Tool-Schema", False, type(e).__name__ + ": " + str(e)))

yaml_data, body = None, ""
try:
    from regie_specialist import _load_specialist_persona
    yaml_data, body = _load_specialist_persona(SPECIALIST_ID)
    ok = len(body) > 5000
    results.append(("1.2 Spezialist-Persona Load", ok, "body=" + str(len(body)) + " chars"))
except Exception as e:
    results.append(("1.2 Spezialist-Persona Load", False, type(e).__name__ + ": " + str(e)))

try:
    from regie_specialist import _load_specialist_tool_set
    tools = _load_specialist_tool_set(yaml_data) if yaml_data else []
    found = [t.get("name") for t in tools if isinstance(t, dict)]
    has_all = all(e in found for e in EXPECTED_TOOLS) if EXPECTED_TOOLS else len(tools) > 0
    has_final = "final_report" in found
    results.append(("1.3 Tool-Set Loader", has_all and has_final, str(len(tools)) + " Tools"))
except Exception as e:
    results.append(("1.3 Tool-Set Loader", False, type(e).__name__ + ": " + str(e)))

try:
    from regie_specialist import _load_specialist_knowledge
    kn = _load_specialist_knowledge(yaml_data) if yaml_data else ""
    kn_str = str(kn) if not isinstance(kn, str) else kn
    ok = len(kn_str) > 1000
    results.append(("1.4 Knowledge-Loader", ok, str(len(kn_str)) + " chars"))
except Exception as e:
    results.append(("1.4 Knowledge-Loader", False, type(e).__name__ + ": " + str(e)))

try:
    pipelines = yaml.safe_load(Path("config/pipelines.yaml").read_text(encoding="utf-8"))
    p_def = None
    if isinstance(pipelines, dict):
        if "pipelines" in pipelines:
            p_def = pipelines["pipelines"].get(SPECIALIST_ID)
        if not p_def:
            p_def = pipelines.get(SPECIALIST_ID)
    if p_def is None:
        results.append(("1.5 pipelines.yaml", True, SPECIALIST_ID + " ist Tool-basiert"))
    else:
        results.append(("1.5 pipelines.yaml", True, "defined"))
except Exception as e:
    results.append(("1.5 pipelines.yaml", False, type(e).__name__ + ": " + str(e)))

results.append(("1.6 Test-Daten", None, "Domain-spezifisch - manuell pruefen"))

try:
    tf = yaml_data.get("tool_filters", {}) if yaml_data else None
    results.append(("1.7 tool_filters", True, "filters=" + str(tf)))
except Exception as e:
    results.append(("1.7 tool_filters", False, type(e).__name__ + ": " + str(e)))

# Check 1.8 Schema-Persona-Drift OHNE Backend-Imports (PERSONA_FILE per String-Suche)
try:
    persona_file = None
    for line in Path("regie_agent.py").read_text(encoding="utf-8").splitlines():
        s = line.strip()
        if s.startswith("PERSONA_FILE") and "=" in s:
            persona_file = s.split("=", 1)[1].strip().strip(chr(34)).strip(chr(39))
            break
    if not persona_file:
        raise RuntimeError("PERSONA_FILE nicht gefunden")
    persona_path = Path("prompts/" + persona_file)
    sp_path = Path("prompts/specialists/" + SPECIALIST_ID + "_v1.md")
    persona = persona_path.read_text(encoding="utf-8")
    sp = sp_path.read_text(encoding="utf-8")
    schema_required = set()
    try:
        from regie_tools_schema import REGIE_TOOLS
        tool = next((t for t in REGIE_TOOLS if t.get("name") == DELEGATE_TOOL), None)
        if tool:
            schema_required = set(tool["input_schema"].get("required", []))
    except Exception:
        pass
    persona_req = all(f in persona for f in schema_required)
    sp_req = all(f in sp for f in schema_required)
    results.append(("1.8 Schema-Persona-Drift", persona_req and sp_req, "persona_req=" + str(persona_req) + " sp_req=" + str(sp_req) + " required=" + str(schema_required)))
except Exception as e:
    results.append(("1.8 Schema-Persona-Drift", False, type(e).__name__ + ": " + str(e)))

green = sum(1 for _, ok, _ in results if ok is True)
yellow = sum(1 for _, ok, _ in results if ok is None)
red = sum(1 for _, ok, _ in results if ok is False)
print()
print("=" * 60)
print("Tier-1-Smoke " + SPECIALIST_ID + ": " + str(green) + " OK / " + str(yellow) + " WARN / " + str(red) + " FAIL")
print("=" * 60)
for name, ok, detail in results:
    icon = "OK" if ok is True else ("WARN" if ok is None else "FAIL")
    print("[" + icon + "] " + name + ": " + detail)
sys.exit(0 if red == 0 else 1)

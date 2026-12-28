"""Import/direct entry never grants permission; always runs outside pytest."""
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "scripts"))
import cli_adapter as ca  # noqa: E402
from mw9_e4_support import save  # noqa: E402

mode, folder, *args = sys.argv[1:]
if mode == "import":
    save(folder, "imported", {"allowed": getattr(ca, "_E4_DARF_BINDEN", False)})
    sys.exit(0)
if mode == "spawn":
    from sitecustomize import install
    install(vars(ca))
    ca._collector_sicherstellen()
    cli, token = args
    result = ca._spawn([sys.executable, str(Path(__file__).with_name("tree.py")),
        folder, token, "programm", cli, "0"], "Offline", 10, cli=cli)
    print(json.dumps({"stdout": result[0], "returncode": result[2]}), flush=True)
    sys.exit(result[2])
sys.exit(ca.main(args))

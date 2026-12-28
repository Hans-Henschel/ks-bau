"""Private Python children; events gate creation, normal end and teardown."""
import json
from pathlib import Path
import subprocess
import sys

from mw9_e4_support import Event, identity, save

HERE = Path(__file__).resolve()
sys.path.insert(0, str(HERE.parents[3] / "scripts"))
from start_hilfe import verborgen_kwargs  # noqa: E402


def main():
    folder, token, role, cli, rc = sys.argv[1:]
    save(folder, role, identity())
    if role == "programm":
        Event(token, "work").wait(None)
        subprocess.Popen([sys.executable, str(HERE), folder, token, "kind", cli, rc],
                         stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL, **verborgen_kwargs())
        Event(token, "kind_ready").wait(None)
        Event(token, "ready").set()
        Event(token, "finish").wait(None)
        fixture = HERE.parents[1] / "mw9_e1" / (cli + "_A.jsonl")
        if cli == "agy":
            print("fertige Attrappen-Antwort", flush=True)
        else:
            for row in fixture.read_text(encoding="utf-8").splitlines():
                print(json.dumps(json.loads(row)), flush=True)
        return int(rc)
    if role == "kind":
        subprocess.Popen([sys.executable, str(HERE), folder, token, "enkel", cli, rc],
                         stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL, **verborgen_kwargs())
        Event(token, "enkel_ready").wait(None)
    Event(token, role + "_ready").set()
    Event(token, "release").wait(None)
    return 0


if __name__ == "__main__":
    sys.exit(main())

#!/usr/bin/env python3
"""Local fail-closed signal for direct OpenCode startup (ticket #575 E3).

Run before a direct host start; a caller MUST respect the nonzero exit.
OpenCode 2.4.4 itself silently ignores a broken plugin import. This checks the
real production manifest, import and execute.before registration without a
model, network, credentials or message delivery. Public starters remain locked
until their E4 integration; this does not patch the upstream host.
"""
import argparse
from pathlib import Path
import sys


def pruefe_start(argv):
    """Guard legacy direct bench spawns; other runners remain untouched.

    Bench hosts discover this checkout's ancestor gate. Orca instead passes
    its explicit target worktree to main(). Never probe for `models`/version.
    """
    binary = str(argv[0]).replace('\\', '/').rsplit('/', 1)[-1].lower()
    if binary in ('opencode', 'opencode.cmd', 'opencode.exe', 'opencode.bat'):
        if main([]) != 0:
            raise RuntimeError('KS_GATE_CANARY_BLOCK: OpenCode-Start verweigert')


def main(argv=None):
    # Lazy: die Bench-Skripte importieren dieses Modul schon fuer `--help`;
    # cli_adapter -> wurzeln braucht git und darf dort nicht Importvoraussetzung sein.
    import cli_adapter
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path,
                        default=Path(__file__).resolve().parents[1],
                        help='Installation containing .opencode/plugins/ks_gate_hook')
    args = parser.parse_args(argv)
    try:
        cli_adapter._opencode_v2_gate(args.root)
    except cli_adapter.DienstSperreFehler as exc:
        print('KS_GATE_CANARY_BLOCK: %s' % exc, file=sys.stderr)
        return 1
    print('KS_GATE_CANARY_OK')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())

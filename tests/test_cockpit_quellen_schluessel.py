import re
import subprocess
from pathlib import Path

import pytest
import cockpit_quellen as cq
import start_hilfe

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="liest den echten Git-Diff seit Abzweig-Basis; eine Attrappe würde gerade die neu hinzugefügten Schlüssel nicht sehen",
    zustaendig="#4052",
)


def test_keine_schluessel_im_diff():
    # G Runde 4: gesamter Bau seit Abzweig-Basis plus Arbeitsbaum statt nur
    # uncommittet. Netto-Diff gegen Basis umfasst HEAD UND lokale Änderungen.
    # Nur hinzugefügter Inhalt: entfernte Altzeilen sind kein neuer Schlüssel.
    def git(*args):
        return subprocess.run(['git', *args], cwd=cq.ROOT,
                              capture_output=True, text=True, encoding='utf-8', timeout=10,
                              stdin=subprocess.DEVNULL, check=True,
                              **start_hilfe.verborgen_kwargs()).stdout
    basis = git('merge-base', 'origin/main', 'HEAD').strip()
    # Bau-Code und JSON-Belege vollständig; Plan-/Regelpapier ist keine
    # Suchfläche für Headernamen (es zitiert ausdrücklich die Suchmuster).
    patch = git('diff', basis, '--', 'scripts/cockpit_quellen.py',
                'scripts/cockpit_erzeuger.py', 'tools/cockpit',
                'tests/test_cockpit*.py', 'docs/belege/cockpit_w9/*.json')
    hinzu = '\n'.join(line[1:] for line in patch.splitlines()
                      if line.startswith('+') and not line.startswith('+++'))
    # V7 (Nachtrag Luecke 6 U1 #5029): die Fixture wird immer gelesen, der Papier-Beleg zusaetzlich, wo er liegt
    # (kalter-stern); die Suche wird damit breiter, nicht enger.
    belege = [Path(__file__).resolve().parent / 'fixtures/cockpit_w9/langfuse_probe.json']
    papier = cq.ROOT / 'docs/belege/cockpit_w9/langfuse_probe.json'
    if papier.exists():
        belege.append(papier)
    echtlauf = cq.ROOT / 'docs/belege/cockpit_w9/g_echtlauf.json'
    if echtlauf.exists():
        belege.append(echtlauf)
    probe = '\n'.join(p.read_text(encoding='utf-8') for p in belege)
    # Geteilte Literale verhindern, dass die Suchdefinition sich selbst trifft.
    muster = r'(?:sk|pk)-lf-[A-Za-z0-9-]+|' + 'Author' + 'ization' + r'|Basic [A-Za-z0-9+/]{12,}'
    assert not re.search(muster, hinzu + probe)

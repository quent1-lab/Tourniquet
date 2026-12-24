"""Le calcul des objectifs se fait dans le navigateur : ses essais tournent avec Node, s'il est installé."""

import shutil
import subprocess
from pathlib import Path

import pytest

JS = Path(__file__).parent.parent / "tourniquet" / "statique" / "js"


@pytest.mark.skipif(not shutil.which("node"), reason="Node n'est pas installé")
def test_regles_du_planning(tmp_path):
    for nom in ("api.js", "suivi.js", "objectifs.js"):
        shutil.copy(JS / nom, tmp_path)
    (tmp_path / "package.json").write_text('{"type": "module"}')
    essai = Path(__file__).with_name("objectifs.mjs")
    r = subprocess.run(["node", essai, tmp_path], capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stdout + r.stderr

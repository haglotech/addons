"""Die Oberfläche darf keinen JavaScript-Syntaxfehler haben – sonst bleibt die ganze App leer."""
import re
import shutil
import subprocess
from pathlib import Path

import pytest

INDEX = Path(__file__).resolve().parents[1] / "app" / "static" / "index.html"


@pytest.mark.skipif(not shutil.which("node"), reason="node nicht installiert")
def test_inline_scripts_parsen(tmp_path):
    blocks = re.findall(r"<script(?![^>]*src)[^>]*>(.*?)</script>", INDEX.read_text(), re.S)
    assert blocks
    f = tmp_path / "app.mjs"
    f.write_text("\n;\n".join(blocks))
    r = subprocess.run(["node", "--check", str(f)], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr

"""1.2.4: Antwortet Home Assistant statt der App (502/503/504, HTML statt JSON), stand bis 1.2.3 nur
„Das hat nicht geklappt: Ungültige Antwort“ da (Jonas 21.12.2026: „niemals wieder“). Prüft die Logik in index.html
mit Node: verständliche Meldung, und nur bei sofortigem 502/503 (App lief nicht) einmal wiederholen."""
import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

HTML = (Path(__file__).resolve().parent.parent / "app" / "static" / "index.html").read_text()


def _fn(name: str) -> str:
    start = HTML.index(f"function {name}(")
    depth, i = 0, HTML.index("{", start)
    while True:
        depth += {"{": 1, "}": -1}.get(HTML[i], 0)
        i += 1
        if depth == 0:
            return HTML[start:i]


def test_keine_ungueltige_antwort_mehr():
    assert '"Ungültige Antwort"' not in HTML


@pytest.mark.skipif(not shutil.which("node"), reason="node fehlt")
def test_fehlerseiten_von_home_assistant():
    const = re.search(r"const UNREACHABLE = .*?;\n", HTML).group(0)
    js = const + _fn("badResponse") + """
const cases = [[502, 400], [503, 800], [502, 5000], [504, 1000], [401, 100], [0, 100]];
console.log(JSON.stringify(cases.map(([st, ms]) => badResponse(st ? { status: st } : null, ms))));
"""
    out = json.loads(subprocess.run(["node", "-e", js], capture_output=True, text=True, check=True).stdout)
    assert [o["retry"] for o in out] == [True, True, False, False, False, False]
    assert all(o["data"]["ok"] is False and len(o["data"]["error"]) > 30 for o in out)
    assert "länger" in out[3]["data"]["error"] and "neu laden" in out[4]["data"]["error"]
    assert "Neustart" in out[0]["data"]["error"]

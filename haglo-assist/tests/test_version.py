"""Die App meldet dem Haglo-Server ihre echte Version (bis 1.2.3 stand fest "1.2.0" im Code)."""
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "app"))


def test_version_kommt_aus_config_yaml():
    import server
    want = re.search(r'^version:\s*"([^"]+)"', (ROOT / "config.yaml").read_text(), re.M).group(1)
    assert server.ADDON_VERSION == want


def test_dockerfile_legt_config_neben_die_app():
    assert "COPY config.yaml /app/addon-config.yaml" in (ROOT / "Dockerfile").read_text()


def test_changelog_hat_abschnitt_fuer_die_version():
    import server
    assert f"## {server.ADDON_VERSION}" in (ROOT / "CHANGELOG.md").read_text()

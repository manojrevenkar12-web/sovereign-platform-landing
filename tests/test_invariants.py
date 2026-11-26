"""The rules in AGENTS.md a reviewer would otherwise have to remember."""
import re

from tests.conftest import ROOT


def _py(d):
    return [p for p in (ROOT / d).rglob("*.py")]


def test_the_platform_never_reads_the_truth():
    for p in _py("landing") + _py("service"):
        src = p.read_text()
        assert "from world" not in src and "import world" not in src and "from lab" not in src, p


def test_the_world_does_not_read_the_platforms_settings():
    for p in _py("world"):
        src = p.read_text()
        assert "platform.json" not in src and "from landing" not in src and "import landing" not in src, p


def test_settings_live_in_config():
    for f in ("landing/preflight.py", "landing/readiness.py"):
        code = (ROOT / f).read_text().split('"""', 2)[2]
        assert "535" not in code and "14.4" not in code and "0.8" not in code, f


def test_the_console_uses_tokens_not_values():
    hexcol = re.compile(r"#[0-9a-fA-F]{3,8}\b")
    for name in ("app.js", "index.html"):
        assert not hexcol.search((ROOT / "console" / name).read_text()), name


def test_every_console_view_has_loading_error_and_empty_states():
    js = (ROOT / "console/app.js").read_text()
    for view in ("estate", "detail", "results"):
        block = js.split(f"// view: {view}")[1].split("// view:")[0]
        for state in ("renderLoading", "renderError", "renderEmpty"):
            assert state in block, (view, state)


def test_chart_is_restricted_pod_security():
    t = (ROOT / "deploy/helm/rag-service/templates/_helpers.tpl").read_text()
    for must in ("runAsNonRoot: true", "allowPrivilegeEscalation: false", "readOnlyRootFilesystem: true", 'drop: ["ALL"]', "RuntimeDefault"):
        assert must in t


def test_held_out_seeds_and_gates_unchanged_since_the_held_out_run():
    lock = ROOT / "reports/heldout.lock"
    if lock.exists():
        from lab.__main__ import config_hash
        assert f"on config {config_hash()}" in lock.read_text()

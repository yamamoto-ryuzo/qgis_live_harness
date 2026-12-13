import ast
import urllib.parse
from pathlib import Path

from geo_webview.canvas_embed_host import _wants_collapsed_panel


def _load_url_helper():
    path = Path(__file__).resolve().parents[2] / "qgis-plugin" / "geo_webview" / "canvas_embedded.py"
    tree = ast.parse(path.read_text(encoding="utf-8"))
    node = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "_collapse_canvas_panel_url")
    module = ast.Module(body=[node], type_ignores=[])
    ns = {"urllib": urllib}
    exec(compile(module, str(path), "exec"), ns)
    return ns["_collapse_canvas_panel_url"]


def test_collapse_canvas_panel_url_appends_panel_parameter():
    helper = _load_url_helper()
    url = helper("http://127.0.0.1:8089/cesium/?kasc=http%3A%2F%2F127.0.0.1%3A8089%2Flive%2Fkasc")
    assert urllib.parse.parse_qs(urllib.parse.urlsplit(url).query)["panel"] == ["collapsed"]


def test_collapse_canvas_panel_url_preserves_existing_panel_and_fragment():
    helper = _load_url_helper()
    url = helper("https://example.test/cesium/?panel=expanded&kasc=x#latitude=1")
    parts = urllib.parse.urlsplit(url)
    assert urllib.parse.parse_qs(parts.query)["panel"] == ["expanded"]
    assert parts.fragment == "latitude=1"


def test_embedded_controller_does_not_hide_qgis_docks():
    path = Path(__file__).resolve().parents[2] / "qgis-plugin" / "geo_webview" / "canvas_embedded.py"
    source = path.read_text(encoding="utf-8")
    assert "_hide_main_docks" not in source
    assert "dock.hide()" not in source


def test_embed_host_detects_collapsed_panel_url():
    assert _wants_collapsed_panel("https://example.test/cesium/?panel=collapsed")
    assert _wants_collapsed_panel("https://example.test/cesium/?kasc=x&panel=minimized")
    assert not _wants_collapsed_panel("https://example.test/cesium/?panel=expanded")
    assert not _wants_collapsed_panel("https://example.test/cesium/?kasc=x")


def test_embed_host_applies_panel_collapse_fallback():
    path = Path(__file__).resolve().parents[2] / "qgis-plugin" / "geo_webview" / "canvas_embed_host.py"
    source = path.read_text(encoding="utf-8")
    assert "collapse_canvas_panel" in source
    assert "classList.add('collapsed')" in source
    assert "panelCollapsed" in source


def test_embed_host_monitors_parent_process():
    path = Path(__file__).resolve().parents[2] / "qgis-plugin" / "geo_webview" / "canvas_embed_host.py"
    source = path.read_text(encoding="utf-8")
    assert '"--parent-pid"' in source
    assert "WaitForSingleObject" in source
    assert 'state="parent-exited"' in source


def test_embed_host_reports_webgl_renderer():
    path = Path(__file__).resolve().parents[2] / "qgis-plugin" / "geo_webview" / "canvas_embed_host.py"
    source = path.read_text(encoding="utf-8")
    assert "WEBGL_debug_renderer_info" in source
    assert "webglRenderer" in source


def test_embed_host_has_no_fixed_startup_probe_delays():
    path = Path(__file__).resolve().parents[2] / "qgis-plugin" / "geo_webview" / "canvas_embed_host.py"
    source = path.read_text(encoding="utf-8")
    assert "singleShot(600" not in source
    assert "singleShot(350" not in source
    assert "singleShot(1200" not in source


def test_embedded_controller_reuses_active_matching_process():
    path = Path(__file__).resolve().parents[2] / "qgis-plugin" / "geo_webview" / "canvas_embedded.py"
    source = path.read_text(encoding="utf-8")
    assert 'self.state in ("starting", "active")' in source
    assert "self.engine == requested_engine" in source
    assert "self.mode == requested_mode" in source


def test_embedded_controller_close_does_not_use_command_file_polling():
    root = Path(__file__).resolve().parents[2] / "qgis-plugin" / "geo_webview"
    embedded = (root / "canvas_embedded.py").read_text(encoding="utf-8")
    host = (root / "canvas_embed_host.py").read_text(encoding="utf-8")
    assert "command_path" not in embedded
    assert "--command-file" not in embedded
    assert "command_file" not in host
    assert "process.kill()" in embedded

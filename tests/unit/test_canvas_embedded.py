import ast
import json
import os
import urllib.parse
from pathlib import Path

from geo_webview.canvas_embed_host import (
    _sanitize_chromium_flags,
    _wants_collapsed_panel,
    _write_json,
)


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


def test_embed_host_sanitizes_inherited_remote_debugging_and_gpu_blocks(monkeypatch):
    monkeypatch.setenv("QTWEBENGINE_REMOTE_DEBUGGING", "9222")
    monkeypatch.setenv(
        "QTWEBENGINE_CHROMIUM_FLAGS",
        "--disable-gpu --no-sandbox --disable-gpu-compositing --use-gl=disabled --safe-flag")
    _sanitize_chromium_flags()
    assert "QTWEBENGINE_REMOTE_DEBUGGING" not in os.environ
    assert os.environ["QTWEBENGINE_CHROMIUM_FLAGS"] == "--no-sandbox --safe-flag"


def test_embed_host_report_write_uses_unique_tmp_and_cleans_up(tmp_path):
    report = tmp_path / "report.json"
    _write_json(str(report), {"state": "loaded", "pid": 123})
    assert json.loads(report.read_text(encoding="utf-8"))["state"] == "loaded"
    leftovers = list(tmp_path.glob("*.tmp"))
    assert leftovers == []


def test_embed_host_persistent_profile_uses_numbered_mutexes_after_show():
    path = Path(__file__).resolve().parents[2] / "qgis-plugin" / "geo_webview" / "canvas_embed_host.py"
    source = path.read_text(encoding="utf-8")
    assert ('"Local' + chr(92) * 2 + '" + name') in source
    assert "for index in range(4)" in source
    assert source.index("win.show()") < source.index("profile = install_persistent_profile()") < source.index("win.view.load(QUrl(args.url))")
    assert "HttpCacheType.DiskHttpCache" in source or "QWebEngineProfile" in source


def test_embedded_controller_clears_transient_embed_error_after_success():
    path = Path(__file__).resolve().parents[2] / "qgis-plugin" / "geo_webview" / "canvas_embedded.py"
    source = path.read_text(encoding="utf-8")
    reparent = source.index("self._win32_reparent(int(win_id), host_hwnd)")
    assigned = source.index("self.child_hwnd = int(win_id)")
    cleared = source.index('self.last_error = ""', assigned)
    assert reparent < assigned < cleared


def _load_live_file_allowed_with_rules():
    path = Path(__file__).resolve().parents[2] / "qgis-plugin" / "geo_webview" / "server_manager.py"
    tree = ast.parse(path.read_text(encoding="utf-8"))
    cls = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == "GeoWebViewServerManager")
    node = next(n for n in cls.body if isinstance(n, ast.FunctionDef) and n.name == "_live_file_allowed_with_rules")
    module = ast.Module(body=[node], type_ignores=[])
    ns = {"os": os}
    exec(compile(module, str(path), "exec"), ns)
    return ns["_live_file_allowed_with_rules"]


def test_live_file_allowed_with_rules_accepts_sources_sidecars_and_assets(tmp_path):
    func = _load_live_file_allowed_with_rules()

    class Dummy:
        _SHP_SIDECAR_EXTS = {
            ".shp", ".dbf", ".shx", ".prj", ".cpg", ".qix", ".sbn", ".sbx",
            ".fix", ".aih", ".ain", ".qpj", ".lyr", ".avl",
        }

    source = tmp_path / "layer.shp"
    gpkg = tmp_path / "data.gpkg"
    asset_dir = tmp_path / "assets"
    norm = lambda p: os.path.normcase(os.path.abspath(str(p)))
    rules = (frozenset({norm(source), norm(gpkg)}), (norm(asset_dir),))
    dummy = Dummy()

    assert func(dummy, str(source), rules)
    assert func(dummy, str(tmp_path / "layer.shx"), rules)
    assert func(dummy, str(tmp_path / "layer.shp.xml"), rules)
    assert func(dummy, str(tmp_path / "data.gpkg-wal"), rules)
    assert func(dummy, str(asset_dir / "symbol.svg"), rules)
    assert not func(dummy, str(tmp_path / "outside.txt"), rules)


def test_live_file_handler_uses_cached_rules_not_per_request_gui_call():
    path = Path(__file__).resolve().parents[2] / "qgis-plugin" / "geo_webview" / "server_manager.py"
    source = path.read_text(encoding="utf-8")
    handler = source[source.index("    def _handle_live_file"):source.index("    def _handle_live_file") + 2200]
    assert "_live_file_rules_cached()" in handler
    assert "_main_invoker.call" not in handler
    assert "_LIVE_FILE_RULES_TTL = 2.0" in source

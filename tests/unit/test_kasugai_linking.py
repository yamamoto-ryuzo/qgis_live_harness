"""kasugai_export.py の link_files / 完全ネイティブ参照テスト。"""

import inspect
import urllib.parse

from geo_webview import kasugai_export as ke


def _set_link_state(root, full=False, enabled=True):
    ke._LINK_FILES = enabled
    ke._LINK_ROOT = str(root)
    ke._LINK_FULL = full


def teardown_function():
    _set_link_state(None, False, False)


def test_link_ref_default_depth_limit(tmp_path):
    root = tmp_path / "out"
    source = tmp_path.parent / "deep" / "shared.gpkg"
    _set_link_state(root)

    assert ke._link_ref(str(source)) is None


def test_link_ref_qgis_mode_allows_deep_relative_path(tmp_path):
    root = tmp_path / "out"
    source = tmp_path.parent / "deep" / "shared data.gpkg"
    _set_link_state(root, full=True)

    ref = ke._link_ref(str(source))

    assert ref is not None
    assert ref.endswith("/deep/shared%20data.gpkg")
    assert urllib.parse.unquote(ref).endswith("/deep/shared data.gpkg")
    assert ".." in ref


def test_link_ref_qgis_mode_cross_drive_falls_back_to_file_url(monkeypatch, tmp_path):
    root = tmp_path / "out"
    source = tmp_path / "shared.gpkg"
    _set_link_state(root, full=True)

    def raise_cross_drive(*_args):
        raise ValueError("path is on another drive")

    monkeypatch.setattr(ke.os.path, "relpath", raise_cross_drive)

    ref = ke._link_ref(str(source))

    assert ref is not None
    assert ref.startswith("file:///")
    assert "shared.gpkg" in ref


def test_link_ref_default_cross_drive_returns_none(monkeypatch, tmp_path):
    root = tmp_path / "out"
    source = tmp_path / "shared.gpkg"
    _set_link_state(root)

    def raise_cross_drive(*_args):
        raise ValueError("path is on another drive")

    monkeypatch.setattr(ke.os.path, "relpath", raise_cross_drive)

    assert ke._link_ref(str(source)) is None


class _FakeSettings:
    def __init__(self, values):
        self._values = values

    def value(self, key, default=None):
        return self._values.get(key, default)


def _patch_output_env(monkeypatch, tmp_path, settings=None, project_dir=None):
    default_dir = tmp_path / 'canvas-default'
    monkeypatch.setattr(
        ke, '_qsettings', lambda: _FakeSettings(settings or {}))
    monkeypatch.setattr(
        ke, '_qgis_project_file_dir', lambda: project_dir)
    monkeypatch.setattr(
        ke, 'preferred_output_dir', lambda: str(default_dir))
    return default_dir


def test_effective_output_dir_qgis_mode_uses_project_dir(monkeypatch, tmp_path):
    project_dir = tmp_path / 'qgis-project'
    default_dir = _patch_output_env(
        monkeypatch, tmp_path,
        settings={ke.SETTINGS_KEY_VECTOR_FORMAT: 'qgis'},
        project_dir=str(project_dir))

    assert ke.effective_output_dir(link_files=False) == str(project_dir)
    assert ke.effective_output_dir(
        link_files=False, vector_format='qgis') == str(project_dir)
    assert ke.effective_output_dir(
        link_files=False, vector_format='recommended') == str(default_dir)


def test_effective_output_dir_explicit_setting_wins(monkeypatch, tmp_path):
    project_dir = tmp_path / 'qgis-project'
    custom_dir = tmp_path / 'custom-out'
    _patch_output_env(
        monkeypatch, tmp_path,
        settings={
            ke.SETTINGS_KEY_VECTOR_FORMAT: 'qgis',
            ke.SETTINGS_KEY_OUTPUT: str(custom_dir),
        },
        project_dir=str(project_dir))

    assert ke.effective_output_dir(link_files=False) == str(custom_dir)


def test_effective_output_dir_link_mode_uses_project_dir(monkeypatch, tmp_path):
    project_dir = tmp_path / 'qgis-project'
    _patch_output_env(
        monkeypatch, tmp_path,
        settings={ke.SETTINGS_KEY_VECTOR_FORMAT: 'native'},
        project_dir=str(project_dir))

    assert ke.effective_output_dir(link_files=True) == str(project_dir)


def test_effective_output_dir_native_default_uses_canvas_default(monkeypatch, tmp_path):
    project_dir = tmp_path / 'qgis-project'
    default_dir = _patch_output_env(
        monkeypatch, tmp_path,
        settings={ke.SETTINGS_KEY_VECTOR_FORMAT: 'native'},
        project_dir=str(project_dir))

    assert ke.effective_output_dir() == str(default_dir)
    assert ke.effective_output_dir(link_files=False) == str(default_dir)


def test_link_files_default_is_copy_mode():
    assert inspect.signature(
        ke.effective_output_dir).parameters['link_files'].default is False
    assert inspect.signature(
        ke.export_kasugai_project).parameters['link_files'].default is False

    from geo_webview.bridge import GeoWebViewBridge
    bridge_params = inspect.signature(GeoWebViewBridge.kasugaiExport).parameters
    assert bridge_params['link_files'].default is False
    assert bridge_params['emit_developer_workspace'].default is None
    assert 'emit_developer_workspace' in inspect.signature(
        ke.export_kasugai_project).parameters

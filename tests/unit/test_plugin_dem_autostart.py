from pathlib import Path


def _source():
    path = (
        Path(__file__).parents[2] / "qgis-plugin" / "geo_webview" /
        "plugin.py")
    return path.read_text(encoding="utf-8")


def test_dem_autostart_uses_completed_project_events():
    source = _source()
    assert "for signal_name in ('projectRead', 'newProjectCreated'):" in source
    assert "'initializationCompleted'" in source
    assert "getattr(project, 'readProject'" not in source
    assert "getattr(project, 'layersAdded'" not in source
    assert "_schedule_dem_preset_ensure(1500)" not in source


def test_dem_autostart_holds_dirty_guard_until_next_event_loop():
    source = _source()
    assert "_defer_dem_dirty_guard_release" in source
    assert "QTimer.singleShot(0, _release)" in source
    assert "dirty_guard.__enter__()" in source

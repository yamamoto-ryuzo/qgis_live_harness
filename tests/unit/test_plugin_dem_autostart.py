from pathlib import Path


def _source(name):
    path = (
        Path(__file__).parents[2] / "qgis-plugin" / "geo_webview" / name)
    return path.read_text(encoding="utf-8")


def test_dem_autostart_signals_are_removed():
    source = _source("plugin.py")
    assert "_connect_dem_autostart" not in source
    assert "_on_dem_project_event" not in source
    assert "_schedule_dem_preset_ensure" not in source
    assert "_dem_dirty_guard" not in source
    assert "projectRead" not in source
    assert "newProjectCreated" not in source
    assert "initializationCompleted" not in source


def test_manual_dem_button_is_wired_to_force_completion():
    source = _source("plugin.py")
    assert "pushButton_dem_add" in source
    assert "self.on_dem_add_clicked" in source
    assert "ensure_dem_preset_layers(force=True)" in source
    assert "_set_dem_status" in source


def test_panel_builds_manual_dem_group_before_kasc_import():
    source = _source("panel.py")
    assert "def _build_dem_group" in source
    assert "pushButton_dem_add" in source
    assert "label_dem_status" in source
    assert source.index("self._build_dem_group()") < source.index(
        "self._build_kasc_import_group()")
    assert "def set_dem_status" in source


def test_canvas_tab_checkbox_options_use_two_column_grids():
    source = _source("panel.py")
    assert "checks = QGridLayout()" in source
    assert "checks.addWidget(self.checkBox_live_follow, 0, 0)" in source
    assert "checks.addWidget(self.checkBox_live_selection, 0, 1)" in source
    assert "checks.addWidget(self.checkBox_live_qgis_follow, 1, 0)" in source
    assert "opts = QGridLayout()" in source
    assert "opts.addWidget(self.checkBox_kasc_import_replace, 0, 0)" in source
    assert "opts.addWidget(self.checkBox_kasc_import_only_visible, 0, 1)" in source
    assert "opts.addWidget(self.checkBox_kasc_import_camera, 1, 0)" in source


def test_canvas_tab_empty_status_rows_are_hidden_until_needed():
    source = _source("panel.py")
    assert "self.label_live_status.setVisible(False)" in source
    assert "self.label_dem_status.setVisible(False)" in source
    assert "self.label_kasc_import_status.setVisible(False)" in source
    assert source.count("setVisible(bool(text))") >= 3

"""kasugai_export.py の tiled scene/quantized-mesh 参照テスト。"""

import os

from geo_webview import kasugai_export as ke


class _FakeTiledSceneLayer:
    def __init__(self, source, provider="quantizedmesh", name="qm"):
        self._source = source
        self._provider = provider
        self._name = name

    def source(self):
        return self._source

    def providerType(self):
        return self._provider

    def name(self):
        return self._name


def test_tiledscene_index_name_quantizedmesh():
    lyr = _FakeTiledSceneLayer("/tmp/qm/layer.json")
    assert ke._tiledscene_provider(lyr) == "quantizedmesh"
    assert ke._tiledscene_index_name(lyr, "") == "layer.json"
    cesium = _FakeTiledSceneLayer("/tmp/tiles/tileset.json", "cesiumtiles")
    assert ke._tiledscene_index_name(cesium, "") == "tileset.json"


def test_tiledscene_ref_local_quantizedmesh_tree(tmp_path):
    src = tmp_path / "terrain-src"
    out = tmp_path / "out" / "canvas_data"
    src.mkdir()
    out.mkdir(parents=True)
    (src / "layer.json").write_text('{"tiles":[]}', encoding="utf-8")
    (src / "0.tile").write_text("x", encoding="utf-8")
    lyr = _FakeTiledSceneLayer(str(src / "layer.json"))
    warnings = []
    ref = ke._tiledscene_ref(lyr, "terrain", str(out), {}, warnings)
    assert ref == "canvas_data/terrain/layer.json"
    assert os.path.isfile(out / "terrain" / "layer.json")
    assert os.path.isfile(out / "terrain" / "0.tile")
    assert warnings == []


def test_tiledscene_ref_remote_layer_json():
    url = "https://example.com/terrain/layer.json"
    lyr = _FakeTiledSceneLayer("url=" + url.replace(":", "%3A").replace("/", "%2F"))
    warnings = []
    ref = ke._tiledscene_ref(lyr, "terrain", "canvas_data", {}, warnings)
    assert ref == url


def test_tiledscene_ref_remote_quantizedmesh_endpoint():
    url = "https://example.com/terrain/"
    lyr = _FakeTiledSceneLayer("url=" + url.replace(":", "%3A").replace("/", "%2F"))
    warnings = []
    ref = ke._tiledscene_ref(lyr, "terrain", "canvas_data", {}, warnings)
    assert ref == url


def test_quantizedmesh_endpoint_ref_strips_layer_json():
    endpoint = "https://example.com/terrain"
    assert ke._quantizedmesh_endpoint_ref(
        endpoint + "/layer.json") == endpoint
    assert ke._quantizedmesh_endpoint_ref(
        endpoint + "/layer.json?token=abc") == endpoint + "?token=abc"
    assert ke._quantizedmesh_endpoint_ref(
        "canvas_data/terrain/layer.json") == "canvas_data/terrain"
    assert ke._quantizedmesh_endpoint_ref(endpoint) == endpoint


def test_dem_group_quantizedmesh_is_terrain_source():
    lyr = _FakeTiledSceneLayer(
        "https://example.com/terrain/layer.json", "quantizedmesh")
    assert ke._is_dem_terrain_source(lyr, ["DEM"]) is True
    assert ke._is_dem_terrain_source(lyr, ["group", "DEM"]) is False
    assert ke._is_dem_terrain_source(lyr, ["3D"]) is False
    cesium = _FakeTiledSceneLayer(
        "https://example.com/tileset.json", "cesiumtiles")
    assert ke._is_dem_terrain_source(cesium, ["DEM"]) is False


def test_tiledscene_remote_ref_quantizedmesh_endpoint():
    endpoint = "https://example.com/terrain/"
    lyr = _FakeTiledSceneLayer(
        "url=" + endpoint.replace(":", "%3A").replace("/", "%2F"),
        "quantizedmesh")
    assert ke._tiledscene_remote_ref(lyr) == endpoint
    scene = _FakeTiledSceneLayer(
        "https://example.com/SceneServer", "esrii3s")
    assert ke._tiledscene_remote_ref(scene) is None


def test_dem_terrain_fallback_line_outputs_terrain_not_3dtiles():
    endpoint = "https://example.com/terrain"
    lyr = _FakeTiledSceneLayer(
        "url=" + (endpoint + "/layer.json").replace(":", "%3A").replace("/", "%2F"),
        "quantizedmesh", name="Re:Earth Terrain")
    line = ke._dem_terrain_fallback_line(
        [(lyr, ["DEM"], False, None)], data_dir=None, warnings=[])

    assert line is not None
    assert line.startswith("terrain: qgis | generator=quantizedmesh")
    assert "elevation=DEM%2FRe%3AEarth%20Terrain" in line
    assert "url=" + endpoint in line
    assert "layer.json" not in line
    assert not line.startswith("3dtiles:")


def test_dem_terrain_fallback_line_prefers_visible_candidate():
    a = _FakeTiledSceneLayer(
        "https://example.com/a/layer.json", "quantizedmesh", name="A")
    b = _FakeTiledSceneLayer(
        "https://example.com/b/layer.json", "quantizedmesh", name="B")
    line = ke._dem_terrain_fallback_line(
        [(a, ["DEM"], False, None), (b, ["DEM"], True, None)],
        data_dir=None, warnings=[])

    assert "elevation=DEM%2FB" in line
    assert "url=https://example.com/b" in line


def test_dem_terrain_fallback_line_ignores_non_dem_or_cesium():
    cesium = _FakeTiledSceneLayer(
        "https://example.com/tileset.json", "cesiumtiles", name="Buildings")
    assert ke._dem_terrain_fallback_line(
        [(cesium, ["DEM"], True, None)], data_dir=None, warnings=[]) is None

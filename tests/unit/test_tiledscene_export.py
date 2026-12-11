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

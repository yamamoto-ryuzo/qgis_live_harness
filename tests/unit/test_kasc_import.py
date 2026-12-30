"""kasc_import.py のテスト。

parse_kasc/inspect_kasc は stdlib のみで動くため実QGIS不要。
QGIS依存の import_kasc(レイヤ構築)は対象外。
"""

import os

from geo_webview import kasc_import as ki
from geo_webview import kasugai_export as ke


SAMPLE = """\
# comment
base: GSI/std | https://cyberjapandata.gsi.go.jp/xyz/std/{z}/{x}/{y}.png | 出典：国土地理院 | maxZoom=18 | minZoom=2
base: none | transparent
xyz: tiles/foo | https://example.com/{z}/{x}/{y}.png | on | maxZoom=17 | opacity=0.7 | bbox=130,30,140,40 | attr=xyz出典
geojson: grp/sub/道路 | canvas_data/road.geojson | on | style=canvas_data/road.qml | minScale=25000 | maxScale=2500
gpkg: grp/筆 | canvas_data/fude.gpkg | on | table=parcel | where="city"='X' | attr=筆出典
geoparquet: 全件 | canvas_data/all.parquet | on
duckdb: 地点 | canvas_data/pt.csv | on | format=csv | lon=lon | lat=lat
wms: オルソ | https://example.com/wms | on | layers=ortho | styles= | format=image/jpeg
3dtiles: 建物 | https://example.com/tiles/tileset.json | on | minScale=5000
fly_geojson: Atlas: A | canvas_data/atlas_a.geojson | speed=10
theme: 概況図 | 道路 | 筆
legendnode: grp/sub/道路 | order=1,0 | label0=規格 | title=道路凡例
group: grp/sub | collapsed
group: grp | expanded
bookmark: bookmarks.xml
cam:QGIS|35.685278|139.778045|h=3010|p=-90
cam:QGIS3D view|35.0|139.0|h=100|p=-30|d=45|dist=500|crs=EPSG%3A3857
title: サンプルプロジェクト
live: http://localhost:8089 | follow
plugin: custom-layer | name=レイヤ | url=canvas_data/custom-layer.js
terrain: 地形 | exaggeration=1.5
scene3d: 3D | skybox=on | shadows=on
light: 光 | az=180 | el=45
sql: SELECT * FROM t | foo
unknown_type: x | y
"""


def test_parse_layers_and_types():
    doc = ki.parse_kasc(SAMPLE)
    types = [it["type"] for it in doc["layers"]]
    assert types == ["xyz", "geojson", "gpkg", "geoparquet",
                     "duckdb", "wms", "3dtiles", "fly_geojson", "sql"]
    # レイヤ行でも base/theme/group/cam/title 等でもない未知行は unsupported
    unsupported_types = [it["type"] for it in doc["unsupported"]]
    assert "unknown_type" in unsupported_types
    assert "sql" in types  # sql: は layers へ入り呼出側で skipped 扱い
    # 順序保持
    idxs = [it["_idx"] for it in doc["layers"]]
    assert idxs == sorted(idxs)


def test_parse_opts_and_flags():
    doc = ki.parse_kasc(SAMPLE)
    xyz = doc["layers"][0]
    assert xyz["opts"]["maxzoom"] == "17"
    assert xyz["opts"]["opacity"] == "0.7"
    assert xyz["opts"]["bbox"] == "130,30,140,40"
    assert xyz["opts"]["attr"] == "xyz出典"  # attr= は opts へ(裸トークンは .attr)
    gj = doc["layers"][1]
    assert gj["opts"]["style"] == "canvas_data/road.qml"
    assert gj["opts"]["minscale"] == "25000"
    assert gj["opts"]["maxscale"] == "2500"
    gk = doc["layers"][2]
    assert gk["opts"]["table"] == "parcel"
    assert gk["opts"]["where"].startswith('"city"')
    db = doc["layers"][4]
    assert db["opts"]["lon"] == "lon" and db["opts"]["lat"] == "lat"
    wms = doc["layers"][5]
    assert wms["opts"]["layers"] == "ortho"
    assert wms["opts"]["format"] == "image/jpeg"


def test_parse_bases_modes():
    doc = ki.parse_kasc(SAMPLE)
    assert len(doc["bases"]) == 2
    assert doc["bases"][0]["opts"]["maxzoom"] == "18"
    assert doc["bases"][0]["attr"] == "出典：国土地理院"
    assert doc["bases"][1].get("mode") == "transparent"


def test_parse_meta_lines():
    doc = ki.parse_kasc(SAMPLE)
    assert doc["cams"][0]["latitude"] == 35.685278
    assert doc["cams"][0]["height"] == 3010.0
    assert doc["cams"][1]["dist"] == 500.0
    assert doc["cams"][1]["crs"] == "EPSG:3857"
    assert doc["title"] == "サンプルプロジェクト"
    assert doc["live"]["url"] == "http://localhost:8089"
    assert doc["live"]["follow"] is True
    assert doc["terrain"]["opts"]["exaggeration"] == "1.5"
    assert doc["scene3d"]["opts"]["skybox"] == "on"
    assert doc["lights"][0]["opts"]["az"] == "180"
    assert doc["bookmarks"] == [
        {"title": None, "url": "bookmarks.xml"}]
    collapsed = {g["path"]: g["collapsed"] for g in doc["groups"]}
    assert collapsed["grp/sub"] is True
    assert collapsed["grp"] is False
    themes = doc["themes"]
    assert themes[0]["name"] == "概況図"
    assert "道路" in themes[0]["layers"]
    assert doc["legendnodes"][0]["title"] == "grp/sub/道路"
    assert doc["legendnodes"][0]["opts"]["order"] == "1,0"
    assert doc["legendnodes"][0]["opts"]["label0"] == "規格"
    assert doc["legendnodes"][0]["opts"]["title"] == "道路凡例"
    assert doc["plugins"][0]["title"] == "custom-layer"
    assert doc["plugins"][0]["opts"]["name"] == "レイヤ"


def test_resolve_ref(tmp_path):
    assert ki.resolve_ref("canvas_data/x.gpkg", "/out") == \
        os.path.normpath("/out/canvas_data/x.gpkg")
    assert ki.resolve_ref(
        "data/OpenData/%E8%A1%8C%E6%94%BF%E5%8C%BA%E5%9F%9F.gpkg",
        "/out") == os.path.normpath(
            os.path.join("/out", "data", "OpenData", "行政区域.gpkg"))
    assert ki.resolve_ref("canvas_data/x.gpkg", "https://h/p/") == \
        "https://h/p/canvas_data/x.gpkg"
    assert ki.resolve_ref(
        "data/%E8%A1%8C.gpkg", "https://h/p/") == \
        "https://h/p/data/%E8%A1%8C.gpkg"
    assert ki.resolve_ref("https://a/b.geojson", "/out") == \
        "https://a/b.geojson"
    assert ki.resolve_ref("file:///c:/d/x.geojson", "/out") == \
        "c:/d/x.geojson"
    # pmtiles:// は Canvas/MapLibre 側スキーム。QGIS/GDAL 用に剥がして解決する
    assert ki.resolve_ref("pmtiles://https://a/b.pmtiles", "/out") == \
        "https://a/b.pmtiles"
    assert ki.resolve_ref(
        "pmtiles://canvas_data/b.pmtiles", "https://h/p/") == \
        "https://h/p/canvas_data/b.pmtiles"


def _write_fake_pmtiles(path, tile_type, internal_compression=0,
                        tile_compression=0):
    data = bytearray(127)
    data[:7] = b"PMTiles"
    data[7] = 3
    data[97] = internal_compression
    data[98] = tile_compression
    data[99] = tile_type
    path.write_bytes(bytes(data))


def test_read_pmtiles_tile_type(tmp_path):
    for tile_type in (1, 2, 5, 6):
        p = tmp_path / "t{0}.pmtiles".format(tile_type)
        _write_fake_pmtiles(p, tile_type)
        assert ki._read_pmtiles_tile_type(str(p)) == tile_type
    bad = tmp_path / "bad.pmtiles"
    bad.write_bytes(b"not pmtiles")
    assert ki._read_pmtiles_tile_type(str(bad)) is None
    assert ki._read_pmtiles_tile_type(
        str(tmp_path / "missing.pmtiles")) is None


def test_read_pmtiles_header_info(tmp_path):
    p = tmp_path / "compressed.pmtiles"
    _write_fake_pmtiles(p, 1, internal_compression=2, tile_compression=4)
    assert ki._read_pmtiles_header_info(str(p)) == {
        "internal_compression": 2,
        "tile_compression": 4,
        "tile_type": 1,
        "min_zoom": 0,
        "max_zoom": 0,
    }


def test_inspect_kasc_local(tmp_path):
    d = tmp_path / "proj"
    (d / "canvas_data").mkdir(parents=True)
    (d / "canvas_data" / "a.geojson").write_text("{}", encoding="utf-8")
    (d / "p.kasc").write_text(
        "geojson: A | canvas_data/a.geojson | on\n"
        "cam:QGIS|35.0|139.0|h=1000\n", encoding="utf-8")
    rep = ki.inspect_kasc(str(d / "p.kasc"))
    assert rep["ok"] is True
    assert rep["counts"]["geojson"] == 1
    assert rep["layers"][0]["ref"].endswith("a.geojson")
    assert rep["cams"][0]["height"] == 1000.0


def test_title_helpers():
    assert ki._title_leaf("a/b/c") == "c"
    assert ki._title_leaf("a//b/c") == "c"
    assert ki._title_groups("a/b/c") == ["a", "b"]
    assert ki._exclusive_groups("a/b//c") == ["b"]
    assert ki._exclusive_groups("a/b/c") == []
    assert ki._title_group_specs("a/b//c") == [("a", False), ("b", True)]


def test_norm_title():
    # NFKC正規化: 全角→半角・連続空白の畳込み・前後空白除去
    assert ki._norm_title("  国土数値情報  ") == "国土数値情報"
    assert ki._norm_title("ＡＢＣ　１２３") == "ABC 123"
    assert ki._norm_title("a  b") == "a b"
    assert ki._norm_title("") == ""


def test_tiledscene_source_uri(tmp_path):
    # QGIS cesiumtiles は remote を url=<percent-encoded> で受ける
    remote = ki._tiledscene_source_uri(
        "https://example.com/tiles/tileset.json?key=a&x=1")
    assert remote.startswith("url=")
    assert "https%3A%2F%2Fexample.com" in remote
    assert "%26" in remote  # query の & が URI パラメータを壊さない
    # ローカル tileset.json は生パス、ディレクトリなら tileset.json へ解決
    ts = tmp_path / "tiles" / "tileset.json"
    ts.parent.mkdir()
    ts.write_text("{}", encoding="utf-8")
    assert ki._tiledscene_source_uri(str(ts)) == str(ts)
    assert ki._tiledscene_source_uri(str(ts.parent)) == str(ts)
    assert ki._tiledscene_source_uri("ion://?assetId=1") == "ion://?assetId=1"


def test_decode_3d_list_and_prepare_qml(tmp_path):
    assert ki._decode_3d_list(
        "DEM%2Fgt,%E5%9C%B0%E5%BD%A2%2Fdem") == ["DEM/gt", "地形/dem"]
    qml = tmp_path / "a.qml"
    (tmp_path / "sym.svg").write_text("<svg/>", encoding="utf-8")
    qml.write_text(
        '<qgis><Option name="name" type="QString" value="sym.svg" /></qgis>',
        encoding="utf-8")
    tmp_files = []
    fixed = ki._prepare_qml_for_load(str(qml), tmp_files)
    assert fixed != str(qml)
    assert str(tmp_path / "sym.svg").replace(os.sep, "/") in open(fixed, encoding="utf-8").read()
    for x in tmp_files:
        os.unlink(x)


def test_source_key(tmp_path):
    p = tmp_path / "x.kasc"
    p.write_text("", encoding="utf-8")
    # ローカルは normcase+abspath で同一ファイルを一意に
    assert ki._source_key(str(p)) == ki._source_key(
        os.path.join(str(tmp_path), ".", "x.kasc"))
    # URL はそのまま
    assert ki._source_key("https://h/p.kasc") == "https://h/p.kasc"


def test_stop_map_rendering_fake():
    events = []

    class Canvas:
        def __init__(self, drawing):
            self.drawing = drawing

        def isDrawing(self):
            return self.drawing

        def stopRendering(self):
            events.append("stop")
            self.drawing = False

    class Iface:
        def __init__(self, canvases):
            self._canvases = canvases

        def mapCanvases(self):
            return self._canvases

    c1 = Canvas(True)
    c2 = Canvas(False)
    warnings = []
    assert ki._stop_map_rendering(Iface([c1, c2]), warnings) == 1
    assert events == ["stop"]
    assert warnings == []
    assert ki._stop_map_rendering(None, warnings) == 0


def test_tiledscene_provider_quantizedmesh(tmp_path):
    # layer.json は quantized-mesh、tileset.json は cesiumtiles と推定
    assert ki._tiledscene_provider(
        "https://example.com/terrain/layer.json") == "quantizedmesh"
    assert ki._tiledscene_provider(
        "https://example.com/tiles/tileset.json") == "cesiumtiles"
    # 明示指定を最優先(layer.json 以外でも quantizedmesh にできる)
    assert ki._tiledscene_provider(
        "https://example.com/terrain/",
        {"provider": "quantizedmesh"}) == "quantizedmesh"
    assert ki._tiledscene_provider(
        "https://example.com/tiles/tileset.json",
        {"provider": "cesiumtiles"}) == "cesiumtiles"
    # ローカル quantized-mesh ディレクトリは layer.json へ解決する
    qdir = tmp_path / "qm"
    qdir.mkdir()
    (qdir / "layer.json").write_text("{}", encoding="utf-8")
    assert ki._tiledscene_source_uri(
        str(qdir), "quantizedmesh") == str(qdir / "layer.json")


def test_terrain_generator_alias():
    class Q3D:
        class QgsQuantizedMeshTerrainSettings:
            pass

        class QgsFlatTerrainSettings:
            pass

        class QgsDemTerrainSettings:
            pass

        class QgsOnlineDemTerrainSettings:
            pass

        class QgsMeshTerrainSettings:
            pass

    ts = ki._terrain_settings_object(Q3D, "quantized-mesh")
    assert isinstance(ts, Q3D.QgsQuantizedMeshTerrainSettings)


def test_kasugai_qgis_launch_detection():
    assert ki.is_kasugai_qgis_launch({"KASUGAI_QGIS_LAUNCH": "1"})
    assert ki.is_kasugai_qgis_launch({"PORTAL_USERROLE": "Viewer"})
    assert not ki.is_kasugai_qgis_launch({})
    assert not ki.is_kasugai_qgis_launch({"KASUGAI_QGIS_LAUNCH": "0"})
    assert not ki.is_kasugai_qgis_launch({
        "KASUGAI_QGIS_LAUNCH": "0", "PORTAL_USERROLE": "Viewer"})
    assert not ki.is_kasugai_qgis_launch({"PORTAL_USERROLE": ""})


def test_dem_auto_backfill_skips_empty_untitled_startup_project():
    class _Project:
        def __init__(self, file_name="", layers=None):
            self._file_name = file_name
            self._layers = layers or {}

        def fileName(self):
            return self._file_name

        def mapLayers(self):
            return self._layers

    assert not ki.should_auto_backfill_dem_presets(_Project())
    assert ki.should_auto_backfill_dem_presets(
        _Project(layers={"layer-id": object()}))
    assert ki.should_auto_backfill_dem_presets(
        _Project(file_name=r"C:\work\project.qgz"))


def test_canvas_dem_preset_catalog():
    specs = ki._DEM_PRESET_SPECS
    keys = [s["key"] for s in specs]
    assert keys[:2] == ["reearth-ellipsoid", "reearth"]
    assert "gsi5m-dem5a" in keys and "gsi1m" in keys
    qm = [s for s in specs if s["kind"] == "quantizedmesh"]
    xyz = [s for s in specs if s["kind"] == "xyz"]
    assert len(qm) == 2
    assert len(xyz) == 5
    assert all(s["terrain"] for s in qm)
    assert all(not s["terrain"] for s in xyz)
    assert any("dem5a_png" in s["url"] for s in xyz)
    assert any("dem1a_png" in s["url"] for s in xyz)
    # ASCII slash は .kasc のグループ区切りになるため、登録表示名は全角スラッシュ
    assert all("/" not in s["title"] for s in specs)
    assert all("/" not in s.get("group", "") for s in specs)
    # 自動登録の冪等化キーは7プリセット全てで一意(DEM5A/B/Cの誤統合防止)
    url_keys = [ki._normalized_url_key(s["url"]) for s in specs]
    assert len(url_keys) == len(set(url_keys)) == len(specs)


def test_dem_layer_matches_spec_by_key_and_url():
    spec = next(s for s in ki._DEM_PRESET_SPECS if s["key"] == "gsi5m-dem5b")

    class Layer:
        def __init__(self, props=None, source=""):
            self.props = props or {}
            self._source = source

        def customProperty(self, key):
            return self.props.get(key)

        def source(self):
            return self._source

    assert ki._dem_layer_matches_spec(
        Layer({"kasc_dem_key": "gsi5m-dem5b"}), spec)
    xyz_url = "url=" + spec["url"].replace(":", "%3A").replace("/", "%2F")
    assert ki._dem_layer_matches_spec(Layer(source=xyz_url), spec)
    other = next(s for s in ki._DEM_PRESET_SPECS if s["key"] == "gsi5m-dem5c")
    assert not ki._dem_layer_matches_spec(Layer(source=xyz_url), other)


def test_quantizedmesh_url_normalization():
    endpoint = "https://terrain.reearth.land/cesium-mesh/ellipsoid"
    index = endpoint + "/layer.json"
    assert ki._quantizedmesh_index_ref(endpoint) == index
    assert ki._quantizedmesh_index_ref(index) == index
    assert ki._quantizedmesh_index_ref(
        endpoint + "?token=abc") == index + "?token=abc"
    assert ki._normalized_url_key(endpoint) == ki._normalized_url_key(index)
    assert ki._normalized_url_key(
        endpoint + "?token=abc") == ki._normalized_url_key(
        index + "?token=abc")


def test_terrain_generator_defaults_url_to_quantizedmesh():
    assert ki._terrain_generator_name({}) == "flat"
    assert ki._terrain_generator_name(
        {"url": "https://example.com/terrain"}) == "quantizedmesh"
    assert ki._terrain_generator_name(
        {"generator": "dem", "url": "https://example.com/terrain"}) == "dem"


class _FakeTreeGroup:
    def __init__(self, name):
        self._name = name
        self._children = []
        self._props = {}
        self.exclusive = False

    def name(self):
        return self._name

    def children(self):
        return list(self._children)

    def addGroup(self, name):
        child = _FakeTreeGroup(name)
        self._children.append(child)
        return child

    def insertChildNode(self, index, node):
        if index < 0:
            index = len(self._children)
        self._children.insert(index, node)

    def removeChildNode(self, node):
        self._children.remove(node)

    def clone(self):
        copied = _FakeTreeGroup(self._name)
        copied._children = list(self._children)
        copied._props = dict(self._props)
        copied.exclusive = self.exclusive
        return copied

    def setCustomProperty(self, key, value):
        self._props[key] = value

    def customProperty(self, key):
        return self._props.get(key)

    def setIsMutuallyExclusive(self, enabled):
        self.exclusive = bool(enabled)

    def isMutuallyExclusive(self):
        return self.exclusive


class _FakeTreeLayer:
    def __init__(self, name):
        self._name = name

    def name(self):
        return self._name


def _fake_tree_names(root):
    return [child.name() for child in root.children()]


def test_fixed_bottom_group_order_dem_created_before_basemap(monkeypatch):
    monkeypatch.setattr(
        ki, "_is_group_node", lambda node: isinstance(node, _FakeTreeGroup))
    root = _FakeTreeGroup("root")
    root.addGroup("通常レイヤ")

    ki._ensure_fixed_bottom_group(root, ki._DEM_GROUP_NAME, tag="auto")
    base = ki._ensure_basemap_group(root, tag="import")

    assert _fake_tree_names(root) == ["通常レイヤ", "背景図", "DEM"]
    assert base.name() == "背景図"
    assert base.customProperty(ki._TAG) == "import"
    dem = ki._direct_child_group(root, ki._DEM_GROUP_NAME)
    assert dem.customProperty(ki._TAG) == "auto"


def test_fixed_bottom_group_order_normalizes_existing(monkeypatch):
    monkeypatch.setattr(
        ki, "_is_group_node", lambda node: isinstance(node, _FakeTreeGroup))
    root = _FakeTreeGroup("root")
    root.addGroup("DEM")
    root.addGroup("A")
    basemap = root.addGroup("背景図")
    basemap.setIsMutuallyExclusive(True)
    root._children.append(_FakeTreeLayer("B"))

    ki._normalize_fixed_bottom_groups(root)

    assert _fake_tree_names(root) == ["A", "B", "背景図", "DEM"]


def test_basemap_subgroup_uses_normalized_existing_base(monkeypatch):
    monkeypatch.setattr(
        ki, "_is_group_node", lambda node: isinstance(node, _FakeTreeGroup))
    root = _FakeTreeGroup("root")
    root.addGroup("DEM")
    basemap = root.addGroup("背景図")
    basemap.setIsMutuallyExclusive(True)

    leaf = ki._ensure_basemap_group(root, ["GSI"], tag="import")

    assert _fake_tree_names(root) == ["背景図", "DEM"]
    base = ki._direct_child_group(root, ki._BASEMAP_GROUP_NAME)
    assert leaf.name() == "GSI"
    assert leaf in base.children()
    assert base.exclusive is True
    assert leaf.exclusive is True


def test_existing_dem_skip_still_normalizes_bottom_order(monkeypatch):
    monkeypatch.setattr(
        ki, "_is_group_node", lambda node: isinstance(node, _FakeTreeGroup))
    root = _FakeTreeGroup("root")
    root.addGroup("DEM")
    root.addGroup("A")
    root.addGroup("背景図")

    class _Project:
        def layerTreeRoot(self):
            return root

    monkeypatch.setattr(
        ki, "dem_preset_state",
        lambda project: {"has_dem": True, "layer_count": 1})

    def _unexpected_register(*args):
        raise AssertionError("existing DEM must not be re-registered")

    monkeypatch.setattr(
        ki, "_register_canvas_dem_layers", _unexpected_register)

    rep = ki.ensure_dem_preset_layers(project=_Project(), force=False)

    assert rep["skipped"] is True
    assert rep["reason"] == "dem_exists"
    assert rep["added"] == 0
    assert _fake_tree_names(root) == ["A", "背景図", "DEM"]


def test_ensure_group_separates_same_named_regular_and_exclusive(monkeypatch):
    monkeypatch.setattr(
        ki, "_is_group_node", lambda node: isinstance(node, _FakeTreeGroup))
    root = _FakeTreeGroup("root")

    regular = ki._ensure_group(
        root, ki._title_group_specs("A/B/通常レイヤ"), tag="import")
    exclusive = ki._ensure_group(
        root, ki._title_group_specs("A/B//排他レイヤ"), tag="import")

    assert regular is not exclusive
    parent = ki._direct_child_group(root, "A", False)
    same_named = [
        child for child in parent.children()
        if isinstance(child, _FakeTreeGroup) and child.name() == "B"]
    assert len(same_named) == 2
    assert regular in same_named and exclusive in same_named
    assert regular.isMutuallyExclusive() is False
    assert exclusive.isMutuallyExclusive() is True
    assert regular.customProperty(ki._GROUP_KIND) == "regular"
    assert exclusive.customProperty(ki._GROUP_KIND) == "exclusive"


def test_ensure_group_reuses_matching_kind_only(monkeypatch):
    monkeypatch.setattr(
        ki, "_is_group_node", lambda node: isinstance(node, _FakeTreeGroup))
    root = _FakeTreeGroup("root")

    first = ki._ensure_group(root, [("A", True)], tag="import")
    again = ki._ensure_group(root, [("A", True)], tag="import")
    regular = ki._ensure_group(root, [("A", False)], tag="import")

    assert again is first
    assert regular is not first
    assert [child.name() for child in root.children()] == ["A", "A"]
    assert first.isMutuallyExclusive() is True
    assert regular.isMutuallyExclusive() is False


def test_dem_group_quantizedmesh_rows_become_terrain_source():
    doc = ki.parse_kasc(
        "3dtiles: DEM/Re:Earth Terrain | "
        "https://example.com/terrain/layer.json | on | "
        "provider=quantizedmesh\n"
        "3dtiles: DEM/Other Terrain | "
        "https://example.com/other/layer.json | off | "
        "provider=quantizedmesh\n"
        "xyz: DEM/Reference | https://example.com/{z}/{x}/{y}.png | on\n")

    count = ki._prepare_dem_terrain_rows(doc)

    assert count == 2
    qm_rows = [it for it in doc["layers"] if it["type"] == "3dtiles"]
    assert all(it["visible"] is False for it in qm_rows)
    assert doc["terrain"]["opts"]["generator"] == "quantizedmesh"
    assert doc["terrain"]["opts"]["elevation"] == "DEM/Re:Earth Terrain"
    assert doc["terrain"]["opts"]["url"] == \
        "https://example.com/terrain/layer.json"
    xyz = next(it for it in doc["layers"] if it["type"] == "xyz")
    assert xyz["visible"] is True


def test_dem_group_quantizedmesh_prefers_visible_candidate():
    doc = ki.parse_kasc(
        "3dtiles: DEM/Inactive | https://example.com/a/layer.json | off\n"
        "3dtiles: DEM/Active | https://example.com/b/layer.json | on\n")

    ki._prepare_dem_terrain_rows(doc)

    assert doc["terrain"]["opts"]["elevation"] == "DEM/Active"
    assert doc["terrain"]["opts"]["url"] == \
        "https://example.com/b/layer.json"


def test_dem_group_quantizedmesh_does_not_override_explicit_terrain():
    doc = ki.parse_kasc(
        "terrain: qgis | generator=flat\n"
        "3dtiles: DEM/Re:Earth Terrain | "
        "https://example.com/terrain/layer.json | on | "
        "provider=quantizedmesh\n")

    ki._prepare_dem_terrain_rows(doc)

    assert doc["terrain"]["opts"]["generator"] == "flat"
    assert "elevation" not in doc["terrain"]["opts"]


def test_dem_terrain_detection_is_root_dem_group_only():
    dem = ki.parse_kasc(
        "3dtiles: DEM/Terrain | https://example.com/terrain/layer.json\n"
    )["layers"][0]
    nested = ki.parse_kasc(
        "3dtiles: group/DEM/Terrain | "
        "https://example.com/terrain/layer.json\n"
    )["layers"][0]
    cesium = ki.parse_kasc(
        "3dtiles: DEM/Buildings | https://example.com/tileset.json\n"
    )["layers"][0]

    assert ki._is_dem_terrain_item(dem) is True
    assert ki._is_dem_terrain_item(nested) is False
    assert ki._is_dem_terrain_item(cesium) is False


def test_register_dem_reuses_registered_terrain_url(monkeypatch):
    endpoint = "https://example.com/terrain"
    monkeypatch.setattr(ki, "_DEM_PRESET_SPECS", [])
    monkeypatch.setattr(
        ki, "_is_group_node", lambda node: isinstance(node, _FakeTreeGroup))
    root = _FakeTreeGroup("root")

    class _QmLayer:
        def __init__(self, registered):
            self._props = {
                "kasc_dem_url": endpoint,
                "kasc_dem_custom": "1" if registered else ""}
            self._id = "qm-1"

        def id(self):
            return self._id

        def providerType(self):
            return "quantizedmesh"

        def customProperty(self, key):
            return self._props.get(key)

        def source(self):
            return "url=" + endpoint + "%2Flayer.json"

    class _Project:
        def __init__(self, layer):
            self._layer = layer

        def mapLayers(self):
            return {self._layer.id(): self._layer}

    warnings = []
    report = {"added": []}
    imported = []
    layer = _QmLayer(registered=True)
    ki._register_canvas_dem_layers(
        _Project(layer), root, "import",
        {"terrain": {"title": "qgis",
                     "opts": {"url": endpoint, "generator": "quantizedmesh"}}},
        "", warnings, report, imported, iface=None)

    assert report["added"] == []
    assert report["reused"][0]["layer_id"] == layer.id()
    assert imported == [("qgis", layer, False)]

    unregistered = _QmLayer(registered=False)
    assert ki._find_registered_dem_terrain_by_url(
        endpoint, [], _Project(unregistered), root, iface=None) is None


class _FakeMapLayer:
    """_apply_common / _canvas_layer_opts が呼ぶ最小メソッドだけ持つレイヤ。"""

    def __init__(self):
        self._props = {}
        self.attribution = None
        self.subset = None
        self.opacity = None

    def setCustomProperty(self, key, value):
        self._props[key] = value

    def customProperty(self, key, default=None):
        return self._props.get(key, default)

    def setAttribution(self, value):
        self.attribution = value

    def setSubsetString(self, value):
        self.subset = value

    def setOpacity(self, value):
        self.opacity = value


def test_apply_common_preserves_canvas_only_aliases():
    """Canvas 側エイリアス名で書かれたオプションも kasugai_opts へ保持する。

    cesium/app.js が受け付ける別名(vectorgj / vectorclassificationonly /
    vectorkeepdecodedpositions / featurelayershow / featurelayerhide /
    pointsize / heatmap / timeend / timespan)と shared/mvt.js の circle は、
    書かれた綴りのまま保持して再エクスポートで復元する。
    """
    layer = _FakeMapLayer()
    warnings = []
    item = {
        "type": "3dtiles", "title": "grp/tiles", "attr": "",
        "visible": True,
        "opts": {
            "vectorgj": "on",
            "vectorclassificationonly": "on",
            "vectorkeepdecodedpositions": "on",
            "featurelayershow": "a,b",
            "featurelayerhide": "c",
            "pointsize": "8",
            "heatmap": "on",
            "timeend": "end_f",
            "timespan": "1h",
            "circle": "#ff0000",
        },
    }

    ki._apply_common(layer, item, "", warnings, [])

    kept = set((layer.customProperty("kasugai_opts") or "").split())
    for tok in ("vectorgj=on", "vectorclassificationonly=on",
                "vectorkeepdecodedpositions=on", "featurelayershow=a,b",
                "featurelayerhide=c", "pointsize=8", "heatmap=on",
                "timeend=end_f", "timespan=1h", "circle=#ff0000"):
        assert tok in kept, tok
    # エイリアスも「Canvas専用(未適用)」警告の対象になる
    warned = " ".join(warnings)
    for key in ("vectorgj", "vectorclassificationonly",
                "vectorkeepdecodedpositions", "featurelayershow",
                "featurelayerhide", "circle"):
        assert "{0}= はCanvas専用".format(key) in warned


def test_apply_common_preserves_canvas_only_canonical_keys():
    """Canvas 側パーサの正規オプション名も kasugai_opts へ保持する。

    cesium/app.js・shared/mvt.js が受け付ける正規キー(エイリアスではない
    名前自体)も _canvas_only_keys 経由で保持し、import→再エクスポートで
    欠落しないようにする。
    """
    layer = _FakeMapLayer()
    warnings = []
    item = {
        "type": "3dtiles", "title": "grp/tiles", "attr": "",
        "visible": True,
        "opts": {
            "ionkey": "tok",
            "clippoly": "1,2,3,4",
            "clipinverse": "on",
            "customshader": "s.json",
            "colorblend": "mix",
            "blendamount": "0.5",
            "debug": "wireframe",
            "foveated": "on",
            "foveatedcone": "0.3",
            "foveatedmin": "0.2",
            "foveateddelay": "0.1",
            "pcshade": "{\"attenuation\":true}",
            "tiletime": "2020-01-01T00:00:00Z",
        },
    }

    ki._apply_common(layer, item, "", warnings, [])

    kept = set((layer.customProperty("kasugai_opts") or "").split())
    for key in ("ionkey", "clippoly", "clipinverse", "customshader",
                "colorblend", "blendamount", "debug", "foveated",
                "foveatedcone", "foveatedmin", "foveateddelay",
                "pcshade", "tiletime"):
        tok = "{0}={1}".format(key, item["opts"][key])
        assert tok in kept, tok
        assert "{0}= はCanvas専用".format(key) in " ".join(warnings)


def test_apply_common_preserves_wms_option_keys():
    """WMS 任意パラメータと dim_* 次元も kasugai_opts へ保持する。

    QGIS の WMS プロバイダURIへは適用しないが、Canvas 側の
    GetMap/GetFeatureInfo/GetLegendGraphic パススルーオプションを
    import→再エクスポートで欠落させない。
    """
    layer = _FakeMapLayer()
    warnings = []
    opts = {
        "querylayers": "osm",
        "featurecount": "4",
        "legendformat": "image/png",
        "bgcolor": "0x112233",
        "elevation": "5",
        "exceptions": "XML",
        "sld": "https://example.com/style.sld",
        "sld_body": "<StyledLayerDescriptor/>",
        "dim_depth": "12",
    }
    ki._apply_common(
        layer,
        {"type": "wms", "title": "wms", "attr": "", "visible": True,
         "opts": opts},
        "", warnings, [])

    kept_raw = layer.customProperty("kasugai_opts") or ""
    kept = set(kept_raw.split())
    for key in ("querylayers", "featurecount", "legendformat", "bgcolor",
                "elevation", "exceptions", "sld", "dim_depth"):
        assert "{0}={1}".format(key, opts[key]) in kept, key
    assert "sld_body=<StyledLayerDescriptor/>" in kept
    assert "dim_depth=12" in kept
    warned = " ".join(warnings)
    for key in ("querylayers", "featurecount", "legendformat", "bgcolor",
                "elevation", "exceptions", "sld", "sld_body", "dim_depth"):
        assert "{0}= はCanvas専用".format(key) in warned


def test_apply_common_preserves_query_and_style_keys():
    """gpkg/fgb/duckdb/mvt 系の未適用オプションも kasugai_opts へ保持する。"""
    layer = _FakeMapLayer()
    ki._apply_common(
        layer,
        {"type": "gpkg", "title": "l", "attr": "", "visible": True,
         "opts": {"limit": "100", "columns": "a,b", "cols": "c",
                  "covering": "x1,x2,y1,y2", "gpkgstyle": "s",
                  "proxy": "on", "nocache": "on", "key": "k",
                  "fgx": "idx.fgx", "sidecar": "idx2.fgx",
                  "render": "primitive"}},
        "", [], [])
    kept = set((layer.customProperty("kasugai_opts") or "").split())
    for tok in ("limit=100", "columns=a,b", "cols=c",
                "covering=x1,x2,y1,y2", "gpkgstyle=s",
                "proxy=on", "nocache=on", "key=k",
                "fgx=idx.fgx", "sidecar=idx2.fgx",
                "render=primitive"):
        assert tok in kept, tok

    layer2 = _FakeMapLayer()
    ki._apply_common(
        layer2,
        {"type": "mvt", "title": "l", "attr": "", "visible": True,
         "opts": {"fill": "#fff", "stroke": "#000", "color": "#123456",
                  "width": "2", "linewidth": "3", "radius": "4",
                  "pointradius": "5"}},
        "", [], [])
    kept2 = set((layer2.customProperty("kasugai_opts") or "").split())
    for tok in ("fill=#fff", "stroke=#000", "color=#123456",
                "width=2", "linewidth=3", "radius=4", "pointradius=5"):
        assert tok in kept2, tok


def test_apply_common_mvt_layers_kept_only_for_mvt():
    """layers= は wms/wmts/pmtiles で適用済みのため mvt 行のみ保持する。"""
    layer = _FakeMapLayer()
    warnings = []
    ki._apply_common(
        layer,
        {"type": "mvt", "title": "l", "attr": "", "visible": True,
         "opts": {"layers": "a,b", "filter_kind": "road"}},
        "", warnings, [])
    kept = set((layer.customProperty("kasugai_opts") or "").split())
    assert "layers=a,b" in kept
    assert "filter_kind=road" in kept
    assert "layers= はCanvas専用" in " ".join(warnings)
    assert "filter_kind= はCanvas専用" in " ".join(warnings)

    # pmtiles では layers= が適用済み → kasugai_opts へ保持しない
    # (再エクスポートでの二重送出防止)
    layer2 = _FakeMapLayer()
    ki._apply_common(
        layer2,
        {"type": "pmtiles", "title": "l", "attr": "", "visible": True,
         "opts": {"layers": "a,b"}},
        "", [], [])
    kept2 = (layer2.customProperty("kasugai_opts") or "").split()
    assert "layers=a,b" not in kept2


def test_apply_common_preserves_wfs_and_encoding_keys():
    """wfs:/gml:/polyline: 行の Canvas 側オプションの保持規則。

    shared/vector-load.js が受け付ける WFS GetFeature クエリのうち、
    typename= 系(typename/typenames/name 別名)・version=・srsname= は
    QGIS WFS プロバイダURIへ適用済みで _wfs_ref が再送出するため
    保持しない(二重送出防止)。それ以外のクエリオプション
    (count=/maxfeatures=/paging=/startindex=/cql_filter=/
    propertyname=/outputformat= 等)は QGIS 側で未適用のため
    保持対象。polyline: の factor=/geometrylayout=/layout=・
    gml: の axisorder= も保持対象。
    """
    layer = _FakeMapLayer()
    ki._apply_common(
        layer,
        {"type": "wfs", "title": "l", "attr": "", "visible": True,
         "opts": {"typename": "ns:road", "typenames": "ns:a",
                  "name": "ns:b", "count": "10", "maxfeatures": "20",
                  "paging": "auto", "startindex": "5",
                  "srsname": "EPSG:3857", "cql_filter": "a=1",
                  "cqlfilter": "b=2", "propertyname": "x,y",
                  "propertynames": "z", "props": "w",
                  "outputformat": "geojson"}},
        "", [], [])
    kept = set((layer.customProperty("kasugai_opts") or "").split())
    for tok in ("count=10", "maxfeatures=20", "paging=auto",
                "startindex=5", "cql_filter=a=1",
                "cqlfilter=b=2", "propertyname=x,y",
                "propertynames=z", "props=w", "outputformat=geojson"):
        assert tok in kept, tok
    for tok in ("typename=ns:road", "typenames=ns:a", "name=ns:b",
                "srsname=EPSG:3857"):
        assert tok not in kept, tok

    layer = _FakeMapLayer()
    ki._apply_common(
        layer,
        {"type": "polyline", "title": "l", "attr": "", "visible": True,
         "opts": {"factor": "1e6", "precision": "6", "geometrylayout": "XYZ",
                  "layout": "XYM"}},
        "", [], [])
    kept = set((layer.customProperty("kasugai_opts") or "").split())
    for tok in ("factor=1e6", "precision=6", "geometrylayout=XYZ", "layout=XYM"):
        assert tok in kept, tok

    layer = _FakeMapLayer()
    ki._apply_common(
        layer,
        {"type": "gml", "title": "l", "attr": "", "visible": True,
         "opts": {"axisorder": "lonlat"}},
        "", [], [])
    assert "axisorder=lonlat" in (
        layer.customProperty("kasugai_opts") or "").split()


def test_apply_common_preserves_leaflet_tile_and_path_keys():
    """Leaflet 系エンジンのタイル/ベクターオプションも保持する。

    leaflet/app.js の GridLayer/TileLayer パススルー(tms/subdomains/
    crossorigin/errortileurl/referrerpolicy/classname/interactive/
    zoomoffset/updateinterval/keepbuffer/zindex/zoomreverse/detectretina/
    nowrap/updatewhenidle/updatewhenzooming)と WMS の uppercase=/crs=、
    ベクターの fillrule/smoothfactor/noclip/renderer。
    """
    layer = _FakeMapLayer()
    ki._apply_common(
        layer,
        {"type": "xyz", "title": "l", "attr": "", "visible": True,
         "opts": {"tms": "on", "subdomains": "a,b,c",
                  "crossorigin": "use-credentials",
                  "errortileurl": "e.png", "referrerpolicy": "no-referrer",
                  "classname": "cls", "interactive": "off",
                  "zoomoffset": "1", "updateinterval": "100",
                  "keepbuffer": "4", "zindex": "2",
                  "zoomreverse": "on", "detectretina": "on",
                  "nowrap": "on", "updatewhenidle": "on",
                  "updatewhenzooming": "on"}},
        "", [], [])
    kept = set((layer.customProperty("kasugai_opts") or "").split())
    for tok in ("tms=on", "subdomains=a,b,c",
                "crossorigin=use-credentials", "errortileurl=e.png",
                "referrerpolicy=no-referrer", "classname=cls",
                "interactive=off", "zoomoffset=1",
                "updateinterval=100", "keepbuffer=4", "zindex=2",
                "zoomreverse=on", "detectretina=on", "nowrap=on",
                "updatewhenidle=on", "updatewhenzooming=on"):
        assert tok in kept, tok

    layer = _FakeMapLayer()
    ki._apply_common(
        layer,
        {"type": "geojson", "title": "l", "attr": "", "visible": True,
         "opts": {"fillrule": "evenodd", "smoothfactor": "1.5",
                  "noclip": "on", "renderer": "canvas",
                  "uppercase": "on", "crs": "EPSG4326"}},
        "", [], [])
    kept = set((layer.customProperty("kasugai_opts") or "").split())
    for tok in ("fillrule=evenodd", "smoothfactor=1.5", "noclip=on",
                "renderer=canvas", "uppercase=on", "crs=EPSG4326"):
        assert tok in kept, tok


def test_apply_common_preserves_leaflet_plugin_suboptions():
    """Leaflet プラグイン/オーバーレイ系のサブオプションも保持する。

    leaflet/app.js が L.MarkerClusterGroup へ受け渡す clusterradius/
    clusterdisableat/clustercoverage/clusterzoomonclick/clusterspiderfy/
    clustersingle/clusterchunked、L.heatLayer へ受け渡す heatradius/
    heatblur/heatminopacity/heatmaxzoom/heatmax/heatgradient、L.marker の
    zindexoffset/riseonhover/markeropacity、L.imageOverlay の
    alt/erroroverlayurl、renderer=canvas 時の L.canvas tolerance である
    rendertolerance を kasugai_opts へ保持し、import→再エクスポートで
    欠落しないようにする。
    """
    layer = _FakeMapLayer()
    warnings = []
    ki._apply_common(
        layer,
        {"type": "geojson", "title": "l", "attr": "", "visible": True,
         "opts": {"cluster": "on", "clusterradius": "80",
                  "clusterdisableat": "18", "clustercoverage": "off",
                  "clusterzoomonclick": "off", "clusterspiderfy": "off",
                  "clustersingle": "on", "clusterchunked": "on",
                  "heatradius": "30", "heatblur": "20",
                  "heatminopacity": "0.4", "heatmaxzoom": "15",
                  "heatmax": "2.5", "heatgradient": "0.4:#00f,1:#f00",
                  "zindexoffset": "100", "riseonhover": "on",
                  "markeropacity": "0.7",
                  "renderer": "canvas", "rendertolerance": "5"}},
        "", warnings, [])
    kept = set((layer.customProperty("kasugai_opts") or "").split())
    for tok in ("cluster=on", "clusterradius=80", "clusterdisableat=18",
                "clustercoverage=off", "clusterzoomonclick=off",
                "clusterspiderfy=off", "clustersingle=on",
                "clusterchunked=on", "heatradius=30", "heatblur=20",
                "heatminopacity=0.4", "heatmaxzoom=15", "heatmax=2.5",
                "heatgradient=0.4:#00f,1:#f00", "zindexoffset=100",
                "riseonhover=on", "markeropacity=0.7",
                "rendertolerance=5"):
        assert tok in kept, tok
    # 「Canvas専用(未適用)」警告の対象にもなる
    warned = " ".join(warnings)
    for key in ("clusterradius", "heatradius", "zindexoffset",
                "rendertolerance"):
        assert "{0}= はCanvas専用".format(key) in warned

    # image: 行の L.imageOverlay オプション alt=/erroroverlayurl=
    layer = _FakeMapLayer()
    ki._apply_common(
        layer,
        {"type": "image", "title": "l", "attr": "", "visible": True,
         "opts": {"alt": "写真", "erroroverlayurl": "e.png"}},
        "", [], [])
    kept = set((layer.customProperty("kasugai_opts") or "").split())
    for tok in ("alt=写真", "erroroverlayurl=e.png"):
        assert tok in kept, tok


def test_apply_common_preserves_maplibre_navara_suboptions():
    """MapLibre/Navara 固有サブオプションも保持する。

    maplibre/app.js rasterPaintOpts が raster-* paint へ写像する
    brightness/brightness-min(bmin)/brightness-max(bmax)/contrast/
    hue-rotate(hue)/saturation/fade-duration/resampling、ベクターの
    mlfilter(MapLibre expression JSON)/mlround(fill 角丸距離)、
    fill-extrusion の roofcolor/roofheight と ambient occlusion の
    aoground/aogroundradius/aowall/aowallradius、navara/app.js の
    ベクター不透明度 fill_opacity/stroke_opacity と marker_color を
    kasugai_opts へ保持し、import→再エクスポートで欠落しないようにする。
    """
    # xyz: ラスタ色調整オプション
    layer = _FakeMapLayer()
    warnings = []
    ki._apply_common(
        layer,
        {"type": "xyz", "title": "l", "attr": "", "visible": True,
         "opts": {"brightness": "0.2", "brightness-min": "-0.1",
                  "brightness-max": "0.9", "bmin": "-0.2", "bmax": "0.8",
                  "contrast": "0.3", "hue-rotate": "90", "hue": "45",
                  "saturation": "-0.5", "fade-duration": "300",
                  "resampling": "nearest"}},
        "", warnings, [])
    kept = set((layer.customProperty("kasugai_opts") or "").split())
    for tok in ("brightness=0.2", "brightness-min=-0.1",
                "brightness-max=0.9", "bmin=-0.2", "bmax=0.8",
                "contrast=0.3", "hue-rotate=90", "hue=45",
                "saturation=-0.5", "fade-duration=300",
                "resampling=nearest"):
        assert tok in kept, tok
    warned = " ".join(warnings)
    for key in ("brightness", "contrast", "resampling"):
        assert "{0}= はCanvas専用".format(key) in warned

    # geojson: mlfilter/mlround + fill-extrusion + Navara 不透明度
    layer = _FakeMapLayer()
    warnings = []
    ki._apply_common(
        layer,
        {"type": "geojson", "title": "l", "attr": "", "visible": True,
         "opts": {"mlfilter": "[\"==\",[\"get\",\"a\"],1]",
                  "mlround": "2.5", "extrude": "30",
                  "roofcolor": "#884411", "roofheight": "5",
                  "aoground": "0.6", "aogroundradius": "12",
                  "aowall": "0.4", "aowallradius": "8",
                  "fill_opacity": "0.5", "stroke_opacity": "0.8",
                  "marker_color": "#ff6600"}},
        "", warnings, [])
    kept = set((layer.customProperty("kasugai_opts") or "").split())
    for tok in ('mlfilter=["==",["get","a"],1]', "mlround=2.5",
                "roofcolor=#884411", "roofheight=5",
                "aoground=0.6", "aogroundradius=12",
                "aowall=0.4", "aowallradius=8",
                "fill_opacity=0.5", "stroke_opacity=0.8",
                "marker_color=#ff6600"):
        assert tok in kept, tok
    warned = " ".join(warnings)
    for key in ("mlfilter", "mlround", "roofcolor", "aowall",
                "fill_opacity", "marker_color"):
        assert "{0}= はCanvas専用".format(key) in warned


def test_apply_common_conditional_keep_keys():
    """適用済みの型では二重送出防止のため保持しない条件付きキー。"""
    # wmts: tilesize=/layer= は tileDimensions/layers として適用済み
    layer = _FakeMapLayer()
    ki._apply_common(
        layer,
        {"type": "wmts", "title": "l", "attr": "", "visible": True,
         "opts": {"tilesize": "512", "layer": "L1"}},
        "", [], [])
    kept = (layer.customProperty("kasugai_opts") or "").split()
    assert "tilesize=512" not in kept
    assert "layer=L1" not in kept

    # wms: version= は適用済みだが tilesize=/layer=/minzoom=/maxzoom= は保持
    layer = _FakeMapLayer()
    ki._apply_common(
        layer,
        {"type": "wms", "title": "l", "attr": "", "visible": True,
         "opts": {"version": "1.3.0", "tilesize": "512",
                  "minzoom": "3", "maxzoom": "18"}},
        "", [], [])
    kept = set((layer.customProperty("kasugai_opts") or "").split())
    assert "version=1.3.0" not in kept
    assert "tilesize=512" in kept
    # Cesium のタイル系パーサは key === "maxZoom" のように大小文字を
    # 区別するため、保持キーは正規綴り(camelCase)で出す
    assert "minZoom=3" in kept
    assert "maxZoom=18" in kept

    # maximumLevel=/minimumLevel= も Cesium 正規綴りで保持する
    layer = _FakeMapLayer()
    ki._apply_common(
        layer,
        {"type": "xyz", "title": "l", "attr": "", "visible": True,
         "opts": {"maximumlevel": "14", "minimumlevel": "2"}},
        "", [], [])
    kept = set((layer.customProperty("kasugai_opts") or "").split())
    assert "maximumLevel=14" in kept
    assert "minimumLevel=2" in kept

    # xyz: minzoom=/maxzoom= は zmin/zmax として適用済み → 保持しない
    layer = _FakeMapLayer()
    ki._apply_common(
        layer,
        {"type": "xyz", "title": "l", "attr": "", "visible": True,
         "opts": {"minzoom": "3", "maxzoom": "18"}},
        "", [], [])
    kept = (layer.customProperty("kasugai_opts") or "").split()
    assert "minZoom=3" not in kept
    assert "maxZoom=18" not in kept

    # gpkg: table= は layername として適用・再送出済み → 保持しない
    layer = _FakeMapLayer()
    ki._apply_common(
        layer,
        {"type": "gpkg", "title": "l", "attr": "", "visible": True,
         "opts": {"table": "t1"}},
        "", [], [])
    assert "table=t1" not in (
        layer.customProperty("kasugai_opts") or "").split()

    # duckdb: table= は QGIS 側未適用 → 保持する
    layer = _FakeMapLayer()
    ki._apply_common(
        layer,
        {"type": "duckdb", "title": "l", "attr": "", "visible": True,
         "opts": {"table": "t1"}},
        "", [], [])
    assert "table=t1" in (
        layer.customProperty("kasugai_opts") or "").split()

    # wfs: version= は URI 適用・再送出済み、layer= は typename= の
    # 別名として適用・再送出済み → 保持しない
    layer = _FakeMapLayer()
    ki._apply_common(
        layer,
        {"type": "wfs", "title": "l", "attr": "", "visible": True,
         "opts": {"version": "2.0.0", "layer": "ns:x"}},
        "", [], [])
    kept = set((layer.customProperty("kasugai_opts") or "").split())
    assert "version=2.0.0" not in kept
    assert "layer=ns:x" not in kept


def test_apply_common_canvas_only_opts_survive_reexport():
    """kasugai_opts へ保持した別名は _canvas_layer_opts で再送出される。"""
    from geo_webview import kasugai_export

    layer = _FakeMapLayer()
    ki._apply_common(
        layer,
        {"type": "3dtiles", "title": "tiles", "attr": "", "visible": True,
         "opts": {"vectorgj": "on", "featurelayerhide": "x"}},
        "", [], [])

    res = kasugai_export._canvas_layer_opts(layer, [], None, False)

    assert "vectorgj=on" in res["opts"]
    assert "featurelayerhide=x" in res["opts"]


def test_apply_common_attribution_alias_sets_attribution():
    """Canvas の attr(?:ibution)? エイリアスを attr と同じく適用する。"""
    layer = _FakeMapLayer()
    ki._apply_common(
        layer,
        {"type": "geojson", "title": "l", "attr": "", "visible": True,
         "opts": {"attribution": "出典X"}},
        "", [], [])

    assert layer.attribution == "出典X"


def test_parse_kasc_encodedpolyline_alias_normalizes_to_polyline():
    """encodedpolyline: は polyline: の明示別名(Canvas shared/kasc.js と同一規則)。

    内部型は正規形 polyline へ揃え、行文字列は line に原文を保持する。
    """
    doc = ki.parse_kasc(
        "encodedpolyline: ライン | encoded.txt\n"
        "polyline: ライン2 | encoded2.txt\n")
    types = [l["type"] for l in doc["layers"]]
    assert types == ["polyline", "polyline"]
    assert doc["layers"][0]["line"].startswith("encodedpolyline:")


def test_parse_kasc_project_variables_preserve_pipe_in_value():
    """var:/projectvar: は最初の | だけを区切り、値中の | を保持する。"""
    doc = ki.parse_kasc(
        "var: alpha | 42\n"
        "projectvar: note | left | right\n"
        "var: empty |\n")
    assert doc["project_variables"] == {
        "alpha": "42", "note": "left | right", "empty": ""}


def test_project_variable_lines_roundtrip_shape():
    """export 側の var: 生成は import 側パースで値の | を保ったまま戻る。"""
    class FakeProject:
        def customVariables(self):
            return {"z": "last", "a": "x | y",
                    "multi": "line1\nline2", "": "skip"}

    lines = ke._project_variable_lines(FakeProject())
    assert lines == ["var: a | x | y", "var: multi | line1 line2",
                     "var: z | last"]
    parsed = ki.parse_kasc("\n".join(lines))["project_variables"]
    assert parsed == {"a": "x | y", "multi": "line1 line2", "z": "last"}


def test_parse_kasc_meta_lines_collects_raw_meta():
    """meta_lines はレイヤ行/base: 以外の全行の元文字列を出現順に保持。"""
    doc = ki.parse_kasc(SAMPLE)
    meta = doc["meta_lines"]
    # base: /レイヤ行は含まない
    assert not any(l.startswith("base:") for l in meta)
    assert not any(l.startswith("xyz:") for l in meta)
    # 純メタ行と未対応行が元文字列のまま並ぶ
    for expected in ("theme: 概況図 | 道路 | 筆",
                     "cam:QGIS|35.685278|139.778045|h=3010|p=-90",
                     "title: サンプルプロジェクト",
                     "live: http://localhost:8089 | follow",
                     "plugin: custom-layer | name=レイヤ | "
                     "url=canvas_data/custom-layer.js",
                     "terrain: 地形 | exaggeration=1.5",
                     "unknown_type: x | y"):
        assert expected in meta
    # 出現順を保持
    assert meta.index("title: サンプルプロジェクト") < \
        meta.index("live: http://localhost:8089 | follow")


class _FakeProjectEntry:
    """readEntry/customProperty のスタブ(QGIS 非依存)。"""

    def __init__(self, payload):
        self._payload = payload

    def readEntry(self, scope, key, default=""):
        if (scope, key) == ("kasc", "meta"):
            return self._payload, bool(self._payload)
        return default, False

    def customProperty(self, name, default=None):
        return default


def test_preserved_kasc_meta_lines_filters_and_dedupes():
    """再送出は再導出済み行を除き、純メタ行だけを出す。"""
    import json

    from geo_webview import kasugai_export

    payload = json.dumps({"meta_lines": [
        "background: #112233",
        "info: タイトル | 説明文",
        "legend: 凡例 | canvas_data/legend.png",
        "live: http://localhost:8089 | follow",
        "default_style: point | fillColor=#ff0000 | radius=6",
        "plugin: custom-layer | name=レイヤ | "
        "url=canvas_data/custom-layer.js",
        "plugin: notice | url=https://example.com/n.js",
        "searchtab: 地番 | layers=筆 | fields=地番",
        "terrain: qgis | generator=quantizedmesh",
        "scene3d: 3D | skybox=on",
        "light: 光 | az=180 | el=45",
        "cam:QGIS|35.0|139.0|h=100|p=-90",
        "theme: 概況図 | 道路",
        "group: grp | collapsed",
        "bookmark: bookmarks.xml",
        "fly_geojson: A | canvas_data/a.geojson",
        "title: サンプル",
    ]})
    proj = _FakeProjectEntry(payload)

    out = kasugai_export._preserved_kasc_meta_lines(proj)

    # 再導出済みの行は出ない
    for t in ("terrain:", "scene3d:", "light:", "cam:", "theme:",
              "group:", "bookmark:", "fly_geojson:"):
        assert not any(l.startswith(t) for l in out)
    # 純メタ行は元文字列のまま出る
    for expected in ("background: #112233",
                     "info: タイトル | 説明文",
                     "legend: 凡例 | canvas_data/legend.png",
                     "live: http://localhost:8089 | follow",
                     "default_style: point | fillColor=#ff0000 "
                     "| radius=6",
                     "plugin: notice | url=https://example.com/n.js",
                     "searchtab: 地番 | layers=筆 | fields=地番",
                     "title: サンプル"):
        assert expected in out

    # 既に出力済みの行(同一文字列・同名 plugin:)は重複送出しない
    emitted = [
        "plugin: custom-layer | name=レイヤ | "
        "url=canvas_data/custom-layer.js | before=layers-panel | "
        "filter_field=地番",
        "info: タイトル | 説明文",
    ]
    out2 = kasugai_export._preserved_kasc_meta_lines(
        proj, emitted=emitted)
    assert not any(
        l.startswith("plugin: custom-layer") for l in out2)
    assert "info: タイトル | 説明文" not in out2
    # 同名でない plugin: は残る
    assert "plugin: notice | url=https://example.com/n.js" in out2

    # skip_types で呼出側出力分を除外できる(live kasc 用)
    out3 = kasugai_export._preserved_kasc_meta_lines(
        proj, skip_types=("live", "title"))
    assert not any(l.startswith("live:") for l in out3)
    assert not any(l.startswith("title:") for l in out3)


def test_preserved_kasc_meta_lines_legacy_fallback():
    """meta_lines 未保持の旧形式は live/plugin/unsupported の行で復元。"""
    import json

    from geo_webview import kasugai_export

    payload = json.dumps({
        "live": {"url": "http://x:1", "follow": True,
                 "line": "live: http://x:1 | follow"},
        "plugins": [{"type": "plugin", "title": "custom-layer",
                     "line": "plugin: custom-layer | name=レイヤ"}],
        "unsupported": [
            {"type": "searchtab", "reason": "未知",
             "line": "searchtab: 地番 | layers=筆"},
            {"type": "terrain", "reason": "メタ",
             "line": "terrain: qgis | generator=quantizedmesh"}],
    })
    proj = _FakeProjectEntry(payload)

    out = kasugai_export._preserved_kasc_meta_lines(proj)
    assert "live: http://x:1 | follow" in out
    assert "plugin: custom-layer | name=レイヤ" in out
    assert "searchtab: 地番 | layers=筆" in out
    # 再導出済みは旧形式でも除外
    assert not any(l.startswith("terrain:") for l in out)


def test_store_kasc_metadata_saves_meta_lines():
    """_store_kasc_metadata が meta_lines を kasc/meta へ保存する。"""
    import json

    class _P(_FakeProjectEntry):
        def __init__(self):
            self.saved = None

        def writeEntry(self, scope, key, value):
            if (scope, key) == ("kasc", "meta"):
                self.saved = value
            return True

    doc = ki.parse_kasc(SAMPLE)
    proj = _P()
    report = {"warnings": []}
    ki._store_kasc_metadata(doc, proj, report)
    meta = json.loads(proj.saved)
    assert "plugin: custom-layer | name=レイヤ | " \
        "url=canvas_data/custom-layer.js" in meta["meta_lines"]
    assert "searchtab" not in " ".join(meta["meta_lines"])


def test_wms_proxy_opt_preserved_for_reexport():
    """wms:/wmts: の proxy=on は QGIS 描画へは適用せず kasugai_opts で往復する。"""
    for typ in ("wms", "wmts"):
        layer = _FakeMapLayer()
        ki._apply_common(
            layer,
            {"type": typ, "title": "l", "attr": "", "visible": True,
             "opts": {"proxy": "on"}},
            "", [], [])
        kept = set((layer.customProperty("kasugai_opts") or "").split())
        assert "proxy=on" in kept


def test_lizmap_tile_proxy_opt_default_and_override():
    """Lizmap WMS/WMTS 送出は既定 proxy=on、明示 proxy= がある行は尊重する。"""
    layer = _FakeMapLayer()
    url = "https://example.com/lizmap/index.php/lizmap/service/?repository=r&project=p"
    assert ke._lizmap_tile_proxy_opt(layer, url) == " | proxy=on"
    assert ke._lizmap_tile_proxy_opt(layer, "https://example.com/ows") == ""

    layer.setCustomProperty("kasugai_opts", "opacity=0.8 proxy=off")
    assert ke._lizmap_tile_proxy_opt(layer, url) == ""

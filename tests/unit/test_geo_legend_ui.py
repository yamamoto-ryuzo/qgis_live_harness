"""geo_legend の Qt Designer UI 静的検査。"""

import xml.etree.ElementTree as ET
from pathlib import Path


def _prop_text(prop):
    return "".join(prop.itertext()).strip()


def test_layer_combo_size_does_not_follow_longest_layer_name():
    """長いレイヤ名でドック幅が広がらないよう、対象コンボは最長項目に合わせない。"""
    ui = (
        Path(__file__).resolve().parents[2]
        / "qgis-plugin"
        / "geo_legend"
        / "legend_view_dockwidget_base.ui"
    )
    root = ET.parse(ui).getroot()
    combo = root.find(".//widget[@class='QComboBox'][@name='comboBox']")
    assert combo is not None
    props = {
        prop.attrib.get("name"): _prop_text(prop)
        for prop in combo.findall("property")
    }
    assert props.get("sizeAdjustPolicy") == (
        "QComboBox::AdjustToMinimumContentsLengthWithIcon"
    )
    # Qt6 では minimumContentsLength の既定が 0 になり、幅が必要以上に
    # 詰まるため、レイヤ名の一部が見える最小桁数を明示する。
    assert props.get("minimumContentsLength") == "12"

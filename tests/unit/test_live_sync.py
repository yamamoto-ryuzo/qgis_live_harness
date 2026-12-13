from pathlib import Path


def _source():
    path = Path(__file__).resolve().parents[2] / "qgis-plugin" / "geo_webview" / "live_sync.py"
    return path.read_text(encoding="utf-8")


def test_kasugai_push_is_asynchronous_and_nonblocking():
    source = _source()
    assert "threading.Thread" in source
    assert "_PUSH_LOCK.acquire(blocking=False)" in source
    assert "detect_kasugai(port)" in source
    assert "if kasugai_export.detect_kasugai():" not in source


def test_live_flush_and_selection_use_async_push():
    source = _source()
    assert "_push_kasugai_async({" in source
    assert "_push_kasugai_async({'selection': payload})" in source

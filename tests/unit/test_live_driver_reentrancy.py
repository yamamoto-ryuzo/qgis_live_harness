import importlib
import queue
import sys
import threading
import types
from pathlib import Path


def _load_live_driver(monkeypatch):
    qgis = types.ModuleType("qgis")
    qgis.__path__ = []
    pyqt = types.ModuleType("qgis.PyQt")
    pyqt.__path__ = []
    qtcore = types.ModuleType("qgis.PyQt.QtCore")
    qtcore.QTimer = object
    qgis.PyQt = pyqt
    pyqt.QtCore = qtcore
    monkeypatch.setitem(sys.modules, "qgis", qgis)
    monkeypatch.setitem(sys.modules, "qgis.PyQt", pyqt)
    monkeypatch.setitem(sys.modules, "qgis.PyQt.QtCore", qtcore)
    path = (Path(__file__).resolve().parents[2] / "qgis-plugin"
            / "geo_driver" / "live_driver.py")
    spec = importlib.util.spec_from_file_location(
        "_live_driver_reentrancy_test", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _poll_driver(live_driver, modal=None, ready=True):
    """_poll_once テスト用の最小ドライバを作る(コンストラクタ迂回)。"""
    driver = live_driver.LiveDriver.__new__(live_driver.LiveDriver)
    driver._polling = False
    driver._running = None
    driver._ready = ready
    driver._deferred = []
    driver._queue = queue.Queue()
    driver.cmd_path = "__nonexistent_commands__.jsonl"
    driver.offset = 0
    driver._modal_active = lambda: modal
    driver._app_ready = lambda: ready
    driver.dispatched = []

    def handle(cmd, reply=None):
        driver.dispatched.append(cmd)
        if reply is not None:
            reply({"id": cmd.get("id"), "result": "ok"})
        return None

    driver._handle = handle
    return driver


def _enqueue(driver, cmd):
    box, done = {}, threading.Event()
    driver._queue.put((cmd, box, done))
    return box, done


def test_poll_skips_nested_timer_tick(monkeypatch):
    live_driver = _load_live_driver(monkeypatch)
    driver = live_driver.LiveDriver.__new__(live_driver.LiveDriver)
    driver._polling = False
    calls = []

    def poll_once():
        calls.append("outer")
        driver._poll()

    driver._poll_once = poll_once
    driver._poll()

    assert calls == ["outer"]
    assert driver._polling is False


def test_poll_resets_reentrancy_guard_after_error(monkeypatch):
    live_driver = _load_live_driver(monkeypatch)
    driver = live_driver.LiveDriver.__new__(live_driver.LiveDriver)
    driver._polling = False

    def poll_once():
        raise RuntimeError("dispatch failed")

    driver._poll_once = poll_once
    try:
        driver._poll()
    except RuntimeError:
        pass
    else:
        raise AssertionError("poll error should propagate")

    assert driver._polling is False


# ---- readiness: isVisible() だけでは ctor 内の不安定区間を検出できない ----

def test_app_ready_requires_init_completed(monkeypatch):
    """可視でも初期化未完了(signal未到達+非遅生成)ならreadyにならない。"""
    live_driver = _load_live_driver(monkeypatch)
    driver = live_driver.LiveDriver.__new__(live_driver.LiveDriver)
    driver._win_visible = lambda: True
    driver._init_completed = False
    driver._late_created = False
    assert driver._app_ready() is False
    # QgisApp::completeInitialization からのシグナルでreadyになる
    driver._on_initialization_completed()
    assert driver._init_completed is True
    assert driver._ready is True
    assert driver._app_ready() is True


def test_app_ready_late_created_driver(monkeypatch):
    """生成時点で既に可視だった遅生成ドライバはsignal待ちしない。"""
    live_driver = _load_live_driver(monkeypatch)
    driver = live_driver.LiveDriver.__new__(live_driver.LiveDriver)
    driver._win_visible = lambda: True
    driver._init_completed = False
    driver._late_created = True
    assert driver._app_ready() is True


def test_app_ready_invisible_window(monkeypatch):
    live_driver = _load_live_driver(monkeypatch)
    driver = live_driver.LiveDriver.__new__(live_driver.LiveDriver)
    driver._win_visible = lambda: False
    driver._init_completed = True
    driver._late_created = False
    assert driver._app_ready() is False


# ---- modal: 外部由来モーダル表示中は安全系だけ応答し他は遅延 ----

def test_modal_defers_non_status_commands(monkeypatch):
    """モーダル中はpyevalを遅延しstatusだけ応答する。"""
    live_driver = _load_live_driver(monkeypatch)
    driver = _poll_driver(live_driver, modal="QMessageBox")
    pyeval_box, pyeval_done = _enqueue(
        driver, {"id": 1, "type": "pyeval", "code": "1+1"})
    status_box, status_done = _enqueue(
        driver, {"id": 2, "type": "status"})
    driver._poll_once()
    assert [c["id"] for c in driver.dispatched] == [2]
    assert status_done.is_set() and status_box["reply"]["result"] == "ok"
    assert not pyeval_done.is_set() and "reply" not in pyeval_box
    # 遅延コマンドは保持され喪失しない
    assert len(driver._deferred) == 1
    assert driver._deferred[0][0]["id"] == 1


def test_deferred_commands_run_after_modal_closes(monkeypatch):
    """モーダルが閉じた後のtickで遅延コマンドが滞留順に実行される。"""
    live_driver = _load_live_driver(monkeypatch)
    driver = _poll_driver(live_driver, modal="QMessageBox")
    _enqueue(driver, {"id": 1, "type": "pyeval", "code": "1"})
    _enqueue(driver, {"id": 2, "type": "pyeval", "code": "2"})
    driver._poll_once()
    assert driver.dispatched == []
    driver._modal_active = lambda: None
    driver._poll_once()
    assert [c["id"] for c in driver.dispatched] == [1, 2]
    assert driver._deferred == []


def test_modal_deferred_processed_before_new_queue_items(monkeypatch):
    """モーダル中に滞留したコマンドは新規投入分より先に処理される。"""
    live_driver = _load_live_driver(monkeypatch)
    driver = _poll_driver(live_driver, modal="QMessageBox")
    _enqueue(driver, {"id": 1, "type": "pyeval", "code": "1"})
    driver._poll_once()
    _enqueue(driver, {"id": 2, "type": "pyeval", "code": "2"})
    driver._modal_active = lambda: None
    driver._poll_once()
    assert [c["id"] for c in driver.dispatched] == [1, 2]


def test_modal_safe_command_types_dispatch(monkeypatch):
    """status/devin_*/copilot_*/allow_modal はモーダル中も実行される。"""
    live_driver = _load_live_driver(monkeypatch)
    driver = _poll_driver(live_driver, modal="QMessageBox")
    for i, cmd in enumerate([
            {"type": "status"},
            {"type": "devin_status", "task_id": "t"},
            {"type": "copilot_status", "task_id": "t"},
            {"type": "pyeval", "code": "x", "allow_modal": True},
            {"type": "pyeval", "code": "y"}]):
        cmd["id"] = i
        _enqueue(driver, cmd)
    driver._poll_once()
    assert [c["id"] for c in driver.dispatched] == [0, 1, 2, 3]
    assert len(driver._deferred) == 1
    assert driver._deferred[0][0]["id"] == 4


def test_not_ready_responds_to_status_only(monkeypatch):
    """初期化未完了でもstatusは応答し、pyeval等は遅延する。"""
    live_driver = _load_live_driver(monkeypatch)
    driver = _poll_driver(live_driver, ready=False)
    pyeval_box, pyeval_done = _enqueue(
        driver, {"id": 1, "type": "pyeval", "code": "1+1"})
    status_box, status_done = _enqueue(
        driver, {"id": 2, "type": "status"})
    driver._poll_once()
    assert [c["id"] for c in driver.dispatched] == [2]
    assert status_done.is_set()
    assert not pyeval_done.is_set() and "reply" not in pyeval_box
    assert len(driver._deferred) == 1


def test_not_ready_keeps_file_commands_unread(monkeypatch):
    """初期化未完了ではファイル経由コマンドを消費しない。"""
    live_driver = _load_live_driver(monkeypatch)
    driver = _poll_driver(live_driver, ready=False)
    driver._poll_once()  # cmd_path が存在しない→読まないだけで消費もしない
    assert driver.dispatched == []


def test_status_reports_ready_and_modal(monkeypatch):
    """status応答にready/modalフィールドが含まれる。"""
    live_driver = _load_live_driver(monkeypatch)
    driver = _poll_driver(live_driver, modal="QMessageBox", ready=False)
    driver.dir = "live-dir"
    driver.http_port = 1234
    driver.view = None
    st = driver._status()
    assert st["ready"] is False
    assert st["modal"] == "QMessageBox"
    driver._modal_active = lambda: None
    driver._ready = True
    st = driver._status()
    assert st["ready"] is True
    assert st["modal"] is None


# ---- _modal_active: 表示中モーダルウィジェットの検出 ----

def _stub_qtwidgets(monkeypatch, widgets):
    qtwidgets = types.ModuleType("qgis.PyQt.QtWidgets")

    class QApplication:
        @staticmethod
        def topLevelWidgets():
            return list(widgets)

    qtwidgets.QApplication = QApplication
    monkeypatch.setitem(sys.modules, "qgis.PyQt.QtWidgets", qtwidgets)
    monkeypatch.setattr(sys.modules["qgis.PyQt"], "QtWidgets", qtwidgets,
                        raising=False)


class _FakeWidget:
    def __init__(self, modal, visible):
        self._modal = modal
        self._visible = visible

    def isModal(self):
        return self._modal

    def isVisible(self):
        return self._visible


def test_modal_active_detects_visible_modal(monkeypatch):
    live_driver = _load_live_driver(monkeypatch)
    _stub_qtwidgets(monkeypatch, [
        _FakeWidget(modal=False, visible=True),
        _FakeWidget(modal=True, visible=True),
    ])
    driver = live_driver.LiveDriver.__new__(live_driver.LiveDriver)
    assert driver._modal_active() == "_FakeWidget"


def test_modal_active_ignores_hidden_or_nonmodal(monkeypatch):
    live_driver = _load_live_driver(monkeypatch)
    _stub_qtwidgets(monkeypatch, [
        _FakeWidget(modal=True, visible=False),
        _FakeWidget(modal=False, visible=True),
    ])
    driver = live_driver.LiveDriver.__new__(live_driver.LiveDriver)
    assert driver._modal_active() is None


def test_modal_active_without_qtwidgets(monkeypatch):
    """QtWidgetsをimportできない環境では非modal扱い(従来動作)。"""
    live_driver = _load_live_driver(monkeypatch)
    driver = live_driver.LiveDriver.__new__(live_driver.LiveDriver)
    assert driver._modal_active() is None

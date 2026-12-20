"""scripts/live-drive.mjs の live dir 選定ロジック(node:test)を走らせる。

qgis-mcp.mjs の dispatchPage が使う selector の stale-dir 耐性
(pid生存確認・positive/negativeキャッシュ・最新グループ優先の早期終了)
をカバーする。テスト本体は live-dispatch.test.mjs。
"""
import shutil
import subprocess
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]


def test_live_dispatch_node():
    node = shutil.which("node")
    if not node:
        pytest.skip("node が見つからない")
    r = subprocess.run(
        [node, "--test", str(REPO / "tests" / "unit" / "live-dispatch.test.mjs")],
        cwd=REPO,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=180,
    )
    assert r.returncode == 0, r.stdout + r.stderr

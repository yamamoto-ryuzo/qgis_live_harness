#!/usr/bin/env python3
"""feature-verify inventory updater for qgis-plugin/*.

Scans the current plugin source and merges additions/removals into each
verify/features.json without discarding human-written verification notes.
"""
import ast
import json
import re
from datetime import datetime, timezone, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
JST = timezone(timedelta(hours=9))
NOW = datetime.now(JST).replace(microsecond=0).isoformat()
UI_NAME_RE = re.compile(r"^(on_|_on_|.*(_clicked|_changed|_toggled|_activated|_accepted|_rejected|_finished|_timeout)$)")
ACTION_NAMES = {"initGui", "unload", "run", "open_dialog"}
SKIP_LOGIC_FILES = {"bridge.py"}


def read_version(plugin_dir: Path) -> str:
    meta = plugin_dir / "metadata.txt"
    if not meta.exists():
        return ""
    for line in meta.read_text(encoding="utf-8", errors="replace").splitlines():
        m = re.match(r"\s*version\s*=\s*(.+?)\s*$", line, re.I)
        if m:
            return m.group(1)
    return ""


def parse_file(path: Path):
    try:
        return ast.parse(path.read_text(encoding="utf-8", errors="replace"))
    except Exception:
        return None


def sig(node):
    args = []
    pos = list(node.args.args)
    defaults = [None] * (len(pos) - len(node.args.defaults)) + list(node.args.defaults)
    for a, d in zip(pos, defaults):
        if a.arg == "self":
            continue
        s = a.arg
        if d is not None:
            try:
                s += "=" + ast.unparse(d)
            except Exception:
                s += "=…"
        args.append(s)
    if node.args.vararg:
        args.append("*" + node.args.vararg.arg)
    for a, d in zip(node.args.kwonlyargs, node.args.kw_defaults):
        s = a.arg
        if d is not None:
            try:
                s += "=" + ast.unparse(d)
            except Exception:
                s += "=…"
        args.append(s)
    if node.args.kwarg:
        args.append("**" + node.args.kwarg.arg)
    return f"{node.name}({', '.join(args)})"


def scan_plugin(plugin_dir: Path):
    out = {"logic": {}, "bridge": {}, "ui": {}, "action": {}}
    for path in sorted(plugin_dir.glob("*.py")):
        tree = parse_file(path)
        if tree is None:
            continue
        if path.name not in SKIP_LOGIC_FILES:
            for n in tree.body:
                if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and not n.name.startswith("_"):
                    out["logic"][f"logic_fn.{path.name}:{n.name}"] = {
                        "source": f"{path.name}:{n.lineno}", "signature": sig(n),
                        "name": n.name,
                    }
        for c in tree.body:
            if not isinstance(c, ast.ClassDef):
                continue
            for n in c.body:
                if not isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    continue
                if path.name == "bridge.py" and not n.name.startswith("_"):
                    out["bridge"][f"bridge.{n.name}"] = {
                        "source": f"{path.name}:{n.lineno}", "signature": sig(n),
                        "name": n.name,
                    }
                if UI_NAME_RE.match(n.name):
                    out["ui"][f"ui.{c.name}.{n.name}"] = {
                        "source": f"{path.name}:{n.lineno}", "signature": sig(n),
                        "name": n.name,
                    }
                if n.name in ACTION_NAMES:
                    out["action"][f"action.{c.name}.{n.name}"] = {
                        "source": f"{path.name}:{n.lineno}", "signature": sig(n),
                        "name": n.name,
                    }
    return out


def merge(plugin_dir: Path):
    vf = plugin_dir / "verify" / "features.json"
    if not vf.exists():
        return None
    data = json.loads(vf.read_text(encoding="utf-8"))
    scan = scan_plugin(plugin_dir)
    stats = {"added": 0, "removed": 0, "updated": 0}
    byid = {x.get("id"): x for x in data.get("features", [])}

    def add_or_update(kind, scanned, default_verify):
        nonlocal stats
        current_ids = set(scanned)
        for fid, meta in scanned.items():
            x = byid.get(fid)
            if x is None:
                x = {
                    "id": fid,
                    "kind": kind,
                    "name": meta["name"],
                    "source": meta["source"],
                    "signature": meta["signature"],
                    "summary": "",
                    "needs_runtime": True,
                    "standalone_ok": False,
                    "depends": ["QGISプラグインロード", "geo_driver"],
                    "verify": dict(default_verify),
                    "last_result": "untested",
                    "last_verified": "",
                    "note": "auto-added",
                }
                data["features"].append(x)
                byid[fid] = x
                stats["added"] += 1
            else:
                changed = False
                for k in ("source", "signature"):
                    if x.get(k) != meta[k]:
                        x[k] = meta[k]
                        changed = True
                if changed:
                    stats["updated"] += 1
        return current_ids

    logic_ids = add_or_update("logic_fn", scan["logic"], {
        "standalone": "", "integrated": "runtime import/inspect + 呼出経路または代表動作で検証"})
    bridge_ids = add_or_update("bridge_method", scan["bridge"], {
        "standalone": "", "integrated": "bridge_call method → 応答構造と副作用assert"})
    ui_ids = add_or_update("ui_control", scan["ui"], {
        "standalone": "", "integrated": "親dialog/panel経由で操作・状態assert"})
    action_ids = add_or_update("action", scan["action"], {
        "standalone": "", "integrated": "bridge_call/generic trigger→実在確認"})

    valid = {
        "logic_fn": logic_ids,
        "bridge_method": bridge_ids,
        "ui_control": ui_ids,
        "action": action_ids,
    }
    for x in data.get("features", []):
        kind = x.get("kind")
        fid = x.get("id")
        if kind in valid and fid not in valid[kind] and x.get("last_result") != "removed":
            x["last_result"] = "removed"
            x["note"] = (x.get("note", "") + " / " if x.get("note") else "") + "removed in current source"
            stats["removed"] += 1

    data["version"] = read_version(plugin_dir) or data.get("version", "")
    data["updated"] = NOW
    data.setdefault("driver", {
        "type": "qgis_live_harness",
        "detect": "~/.qgis-live/<pid>-geo_driver.json",
        "launch": "npm run live:ensure",
        "ready": "geo_driver live dir/token が存在し status に応答",
        "control": "file JSONL bridge_call/pyeval または POST /api/cmd",
        "detected_from": "AGENTS.md",
    })
    vf.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return stats


def main():
    total = {"added": 0, "removed": 0, "updated": 0}
    for plugin_dir in sorted((ROOT / "qgis-plugin").glob("geo_*")):
        if not plugin_dir.is_dir():
            continue
        st = merge(plugin_dir)
        if st:
            print(f"{plugin_dir.name}: added={st['added']} removed={st['removed']} updated={st['updated']}")
            for k in total:
                total[k] += st[k]
    print(f"TOTAL added={total['added']} removed={total['removed']} updated={total['updated']}")

if __name__ == "__main__":
    main()

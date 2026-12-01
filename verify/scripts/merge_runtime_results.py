#!/usr/bin/env python3
"""Merge deep runtime bridge verification results into plugin verify/features.json.

The generic feature_verify runner deliberately avoids destructive/argument-heavy
methods. full_runtime_verify.mjs exercises those methods with controlled data;
this script overlays those results (later probe files win) onto bridge.* entries.
"""
import json
import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
NOW = datetime.datetime.now().astimezone().isoformat(timespec="seconds")
SOURCES = [
    ROOT / "verify/results/full-runtime-latest.json",
    ROOT / "verify/results/full-runtime-repair/results.json",
    ROOT / "verify/results/focused-probes.json",
]
# pseudo/infra checks that are evidence but not bridge methods
IGNORE = {"liveView(open)"}
# persistence failure is caused by addServer's serialized shape, not removeServer
ALIASES = {"addServer.persistenceAfterReload": "addServer"}

def load_entries():
    entries = []
    for path in SOURCES:
        if not path.exists():
            continue
        data = json.loads(path.read_text(encoding="utf-8"))
        for e in data.get("results", []):
            e = dict(e)
            e["__source"] = path.name
            entries.append(e)
    return entries

def main():
    by_key = {}
    for e in load_entries():
        method = e.get("method") or ""
        if method in IGNORE or method.startswith("http."):
            continue
        method = ALIASES.get(method, method)
        # later probes win for the same method; this intentionally lets repair
        # probes supersede harness mistakes in the first full-runtime pass.
        by_key[(e.get("plugin"), method)] = e

    changed = {}
    for (pid, method), e in sorted(by_key.items()):
        fp = ROOT / "qgis-plugin" / pid / "verify" / "features.json"
        if not fp.exists():
            continue
        data = json.loads(fp.read_text(encoding="utf-8"))
        fid = "bridge." + method
        hit = None
        for f in data.get("features", []):
            if f.get("id") == fid:
                hit = f
                break
        if hit is None or hit.get("last_result") == "removed":
            continue
        status = e.get("status")
        if status not in ("pass", "fail", "skip"):
            continue
        hit["last_result"] = status
        hit["last_verified"] = NOW
        if status == "pass":
            note = e.get("note") or "実機 bridge_call 検証 pass"
        elif status == "skip":
            note = e.get("reason") or e.get("note") or "実機検証 skip"
        else:
            note = "実機 bridge_call 検証 fail: " + str(e.get("error") or "")[:500]
        src = e.get("__source")
        hit["note"] = note + (" [%s]" % src if src else "")
        fp.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        changed.setdefault(pid, []).append((method, status))

    for pid, rows in sorted(changed.items()):
        c = {}
        for _, st in rows:
            c[st] = c.get(st, 0) + 1
        print(pid, len(rows), c)

if __name__ == "__main__":
    main()

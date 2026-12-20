// live-drive.mjs の live dir 選定ロジック単体テスト(node --test)。
// qgis-mcp.mjs の dispatchPage が使う selector の stale-dir 耐性
// (pid生存確認・positive/negativeキャッシュ・最新グループ優先の早期終了)
// をカバーする。実QGISは使わず probe/isPidAlive/now を差し替えて検証する。
import { test } from "node:test";
import assert from "node:assert/strict";
import { spawn } from "node:child_process";
import { readFileSync } from "node:fs";
import { mkdtemp, mkdir, writeFile } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { fileURLToPath } from "node:url";

import {
  createLiveDirSelector, liveDirPid, pidAlive, pickDispatchDir,
  probeLiveDirs, resolveLiveDirs,
} from "../../scripts/live-drive.mjs";

const REPO = fileURLToPath(new URL("../../", import.meta.url));
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

// spec: [{pid, plugins:[ids]} or {pid, legacy:true}] を先頭から順に作成する
// (先頭ほど古い。resolveLiveDirsはbirthtime降順=新しい順で返すため、
//  作成間にgapを入れて順序を確定させる)
async function mkLiveTree(spec, { gapMs = 25 } = {}) {
  const base = await mkdtemp(join(tmpdir(), "live-dispatch-"));
  for (const s of spec) {
    const pidDir = join(base, `qgis-${s.pid}`);
    if (s.legacy) {
      await mkdir(pidDir, { recursive: true });
      await writeFile(join(pidDir, "results.jsonl"), "");
    } else {
      for (const p of s.plugins) {
        await mkdir(join(pidDir, p), { recursive: true });
      }
    }
    if (gapMs) await sleep(gapMs);
  }
  return base;
}

test("liveDirPid: qgis-<pid>セグメントのpidを返す", () => {
  assert.equal(liveDirPid(join("base", "qgis-1234", "geo_driver")), 1234);
  assert.equal(liveDirPid(join("base", "qgis-1234")), 1234);
  assert.equal(liveDirPid(join("base", "qgis-1", "qgis-2", "x")), 2);
  assert.equal(liveDirPid(join("base", "other", "dir")), null);
});

test("pidAlive: 自プロセスはalive、終了済みプロセスはdead", async () => {
  assert.equal(pidAlive(process.pid), true);
  const child = spawn(process.execPath, ["-e", "0"]);
  await new Promise((r) => child.on("exit", r));
  assert.equal(pidAlive(child.pid), false);
});

test("resolveLiveDirs: qgis-<pid>/<pluginId>を新しいpid順で返す", async () => {
  const base = await mkLiveTree([
    { pid: 1001, plugins: ["geo_driver"] },
    { pid: 1002, plugins: ["geo_driver", "geo_search"] },
    { pid: 1003, legacy: true },
  ]);
  const dirs = await resolveLiveDirs(base);
  // 新しいpid順。旧レイアウト(dir直下にjsonl)はpluginId=nullで出る
  assert.deepEqual(
    dirs.map((d) => `${liveDirPid(d.dir)}:${d.pluginId}`),
    ["1003:null", "1002:geo_driver", "1002:geo_search", "1001:geo_driver"]
  );
});

test("probeLiveDirs: 死んだpidのdirはプローブしない", async () => {
  const base = await mkLiveTree([
    { pid: 2001, plugins: ["geo_driver"] },
    { pid: 2002, plugins: ["geo_driver"] },
    { pid: 2003, plugins: ["geo_driver"] },
  ]);
  const probed = [];
  const live = await probeLiveDirs(base, {
    allGroups: true,
    isPidAlive: (p) => p === 2002, // 2001/2003は死んでいる
    probe: async (d) => { probed.push(d.dir); },
  });
  assert.deepEqual(probed.length, 1);
  assert.ok(probed[0].includes("qgis-2002"));
  assert.equal(live.length, 1);
});

test("probeLiveDirs: 最新グループが応答すれば古いグループはプローブしない(早期終了)", async () => {
  const base = await mkLiveTree([
    { pid: 3001, plugins: ["geo_driver"] },
    { pid: 3002, plugins: ["geo_driver", "geo_search"] },
  ]);
  const probed = [];
  const live = await probeLiveDirs(base, {
    isPidAlive: () => true,
    probe: async (d) => { probed.push(d.dir); },
  });
  assert.equal(live.length, 2);
  assert.ok(live.every((d) => d.dir.includes("qgis-3002")));
  assert.ok(probed.every((p) => p.includes("qgis-3002")));
});

test("probeLiveDirs: 最新グループが全滅なら古いグループへフォールスルー", async () => {
  const base = await mkLiveTree([
    { pid: 3101, plugins: ["geo_driver"] },
    { pid: 3102, plugins: ["geo_driver"] },
  ]);
  const live = await probeLiveDirs(base, {
    isPidAlive: () => true,
    probe: async (d) => {
      if (d.dir.includes("qgis-3102")) throw new Error("driver down");
    },
  });
  assert.equal(live.length, 1);
  assert.ok(live[0].dir.includes("qgis-3101"));
});

test("probeLiveDirs: skip条件とonProbeResult通知", async () => {
  const base = await mkLiveTree([{ pid: 3201, plugins: ["a", "b", "c"] }]);
  const results = [];
  const live = await probeLiveDirs(base, {
    isPidAlive: () => true,
    skip: (d) => d.pluginId === "c",
    onProbeResult: (d, ok) => results.push(`${d.pluginId}:${ok}`),
    probe: async (d) => {
      if (d.pluginId === "a") throw new Error("fail");
    },
  });
  assert.deepEqual(live.map((d) => d.pluginId), ["b"]);
  assert.deepEqual(results.sort(), ["a:false", "b:true"]);
});

test("selector: positive cache で2回目以降はプローブしない", async () => {
  const base = await mkLiveTree([{ pid: 4001, plugins: ["geo_driver"] }]);
  let t = 100000;
  const calls = [];
  const sel = createLiveDirSelector({
    liveDir: base,
    now: () => t,
    isPidAlive: () => true,
    probe: async (d) => { calls.push(d.dir); },
  });
  await sel.dirs();
  assert.equal(calls.length, 1);
  await sel.dirs();                       // posCacheMs内 → 再走査なし
  assert.equal(calls.length, 1);
  t += 16000;                             // posCacheMs(15s)超過 → 再走査
  await sel.dirs();
  assert.equal(calls.length, 2);
});

test("selector: negative cache は失敗dirをTTL内スキップ・期限後に再試行", async () => {
  const base = await mkLiveTree([
    { pid: 5001, plugins: ["old_plugin"] }, // 古・常に応答
    { pid: 5002, plugins: ["geo_driver"] }, // 新・プローブ失敗
  ]);
  let t = 0;
  const calls = [];
  const sel = createLiveDirSelector({
    liveDir: base,
    now: () => t,
    isPidAlive: () => true,
    probe: async (d) => {
      calls.push(d.dir);
      if (d.dir.includes("qgis-5002")) throw new Error("hung");
    },
  });
  // 1回目: 新group失敗→旧group応答で解決
  const d1 = await sel.dirs();
  assert.deepEqual(d1.map((d) => d.pluginId), ["old_plugin"]);
  assert.ok(calls.some((c) => c.includes("qgis-5002")));
  // 2回目(pos失効・neg有効): 5002はスキップされプローブされない
  t = 20000;
  calls.length = 0;
  const d2 = await sel.dirs();
  assert.deepEqual(d2.map((d) => d.pluginId), ["old_plugin"]);
  assert.ok(!calls.some((c) => c.includes("qgis-5002")));
  // 3回目(neg失効): 5002も再プローブされる
  t = 60000;
  calls.length = 0;
  await sel.dirs();
  assert.ok(calls.some((c) => c.includes("qgis-5002")));
});

test("selector: 122個のstale dirがあっても dirs() が高速に解決する", async () => {
  // 死んだpidの残骸121個 + 応答する最新プロセス1個。
  // 実環境(2026-12-20)で観測された122件のstale dirを再現する。
  const base = await mkdtemp(join(tmpdir(), "live-stale-"));
  for (let i = 0; i < 121; i++) {
    await mkdir(join(base, `qgis-${800000 + i}`, "geo_driver"), { recursive: true });
  }
  await sleep(50); // 最新dirのbirthtimeを確実に分ける
  await mkdir(join(base, "qgis-900001", "geo_driver"), { recursive: true });
  const calls = [];
  const sel = createLiveDirSelector({
    liveDir: base,
    isPidAlive: (p) => p === 900001,
    probe: async (d) => { calls.push(d.dir); await sleep(5); },
  });
  const t0 = Date.now();
  const dirs = await sel.dirs();
  const elapsed = Date.now() - t0;
  assert.ok(dirs[0].dir.includes("qgis-900001"));
  assert.equal(calls.length, 1); // 死んだpidのdirはプローブ自体をしない
  assert.ok(elapsed < 2000, `dirs() too slow: ${elapsed}ms`);
  // 2回目はpositive cacheで即応答
  const t1 = Date.now();
  await sel.dirs();
  assert.ok(Date.now() - t1 < 500);
  assert.equal(calls.length, 1);
});

test("selector: 旧プロセスのハングしたドライバを待たない(早期終了)", async () => {
  const base = await mkLiveTree([
    { pid: 6001, plugins: ["geo_driver"] }, // 古・pidはaliveだがドライバ無応答
    { pid: 6002, plugins: ["geo_driver"] }, // 新・応答
  ]);
  const sel = createLiveDirSelector({
    liveDir: base,
    isPidAlive: () => true,
    probe: async (d) => {
      // 永遠に応答しない(ハング)。早期終了が効いていなければdirs()が止まる
      if (d.dir.includes("qgis-6001")) await new Promise(() => {});
    },
  });
  const r = await Promise.race([
    sel.dirs(),
    sleep(3000).then(() => "TIMEOUT"),
  ]);
  assert.notEqual(r, "TIMEOUT");
  assert.ok(r[0].dir.includes("qgis-6002"));
});

test("selector: 全滅時はensureにフォールバックし結果をキャッシュする", async () => {
  const base = await mkLiveTree([{ pid: 7001, plugins: ["geo_driver"] }]);
  let ensured = 0;
  let probes = 0;
  const sel = createLiveDirSelector({
    liveDir: base,
    isPidAlive: () => true,
    probe: async () => { probes++; throw new Error("down"); },
    ensure: async () => {
      ensured++;
      return [{ dir: join(base, "qgis-1", "geo_driver"), pluginId: "geo_driver" }];
    },
  });
  const dirs = await sel.dirs();
  assert.equal(ensured, 1);
  assert.equal(dirs.length, 1);
  await sel.dirs(); // ensure結果もpositive cacheされる
  assert.equal(ensured, 1);
  assert.equal(probes, 1);
});

test("selector: 同時呼出しは走査を共有する", async () => {
  const base = await mkLiveTree([{ pid: 8001, plugins: ["geo_driver"] }]);
  let probes = 0;
  const sel = createLiveDirSelector({
    liveDir: base,
    isPidAlive: () => true,
    probe: async () => { probes++; await sleep(30); },
  });
  const [a, b] = await Promise.all([sel.dirs(), sel.dirs()]);
  assert.equal(probes, 1);
  assert.deepEqual(a, b);
});

test("selector: invalidate() で次回呼出しが即再スキャンされる", async () => {
  const base = await mkLiveTree([{ pid: 9001, plugins: ["geo_driver"] }]);
  let probes = 0;
  const sel = createLiveDirSelector({
    liveDir: base,
    isPidAlive: () => true,
    probe: async () => { probes++; },
  });
  await sel.dirs();
  sel.invalidate();
  await sel.dirs();
  assert.equal(probes, 2);
});

test("pickDispatchDir: geo_driver hub優先・pluginId一致・既定・先頭", () => {
  const dirs = [
    { dir: "/l/qgis-1/geo_search", pluginId: "geo_search" },
    { dir: "/l/qgis-1/geo_driver", pluginId: "geo_driver" },
  ];
  // hubが居ればplugin_idルーティング
  assert.deepEqual(
    pickDispatchDir(dirs, "geo_search", "geo_search"),
    { dir: "/l/qgis-1/geo_driver", routed: true }
  );
  // hub無しならpluginId一致
  const noHub = [{ dir: "/l/qgis-1/geo_search", pluginId: "geo_search" }];
  assert.deepEqual(
    pickDispatchDir(noHub, "geo_search", "geo_webview"),
    { dir: "/l/qgis-1/geo_search", routed: false }
  );
  // hub:null指定でhubを無視(directPage相当)
  assert.deepEqual(
    pickDispatchDir(dirs, "geo_search", "geo_webview", { hub: null }),
    { dir: "/l/qgis-1/geo_search", routed: false }
  );
  // 一致無し→defaultPluginId→先頭
  const other = [{ dir: "/l/qgis-1/geo_webview", pluginId: "geo_webview" }];
  assert.deepEqual(
    pickDispatchDir(other, "geo_search", "geo_webview"),
    { dir: "/l/qgis-1/geo_webview", routed: false }
  );
  assert.deepEqual(
    pickDispatchDir(other, "geo_search", "geo_report"),
    { dir: "/l/qgis-1/geo_webview", routed: false }
  );
});

test("qgis-mcp.mjs / qgis-session.mjs: selector/probeLiveDirs経由で直列プローブしない", () => {
  const mcp = readFileSync(join(REPO, "scripts", "qgis-mcp.mjs"), "utf8");
  assert.match(mcp, /createLiveDirSelector\(/);
  assert.match(mcp, /pickDispatchDir\(/);
  // 旧実装の「全dir直列pyevalプローブ」が残っていないこと
  assert.doesNotMatch(mcp, /for \(const d of dirs\)/);
  const sess = readFileSync(join(REPO, "scripts", "qgis-session.mjs"), "utf8");
  assert.match(sess, /probeLiveDirs\(/);
});

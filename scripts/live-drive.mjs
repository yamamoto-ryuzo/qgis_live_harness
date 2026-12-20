// ファイル経由ライブドライバのクライアント側。
// プラグイン側 live_driver.py が commands.jsonl をポーリングし、
// 結果を results.jsonl に追記する。QtWebEngineのCDPが使えない環境でも
// 実QGIS内のUIをJSで検証できる(Playwrightのevaluate相当+スクリーンショット)。

import { appendFile, mkdir, readFile } from "node:fs/promises";
import { existsSync } from "node:fs";
import { dirname, join } from "node:path";

import { readdir, stat } from "node:fs/promises";

/**
 * liveDirを解決し、live plugin dirの一覧を返す。
 * プラグイン側は liveDir/qgis-<pid>/<pluginId>/ に分離して書き込む。
 * 新しいpidディレクトリ順に [{dir, pluginId}] を返す。
 * qgis-* が無い場合は渡されたdir自身を1件として返す(単一dir指定の後方互換)。
 */
export async function resolveLiveDirs(liveDir) {
  try {
    const entries = await readdir(liveDir, { withFileTypes: true });
    const pids = [];
    for (const e of entries) {
      if (!e.isDirectory() || !e.name.startsWith("qgis-")) continue;
      const p = join(liveDir, e.name);
      // クライアントのcommands.jsonl書き込みでmtimeが更新されてしまうためbirthtimeで判定
      pids.push({ path: p, birth: (await stat(p)).birthtimeMs });
    }
    pids.sort((a, b) => b.birth - a.birth);
    const out = [];
    for (const { path } of pids) {
      const subs = (await readdir(path, { withFileTypes: true }))
        .filter((x) => x.isDirectory());
      if (!subs.length) {
        // 旧レイアウト(qgis-<pid>直下にjsonlを置く)で動く既存インスタンス向け
        if (existsSync(join(path, "results.jsonl")) ||
            existsSync(join(path, "commands.jsonl"))) {
          out.push({ dir: path, pluginId: null });
        }
        continue;
      }
      for (const s of subs) out.push({ dir: join(path, s.name), pluginId: s.name });
    }
    if (out.length) return out;
  } catch {}
  return [{ dir: liveDir, pluginId: null }];
}

/**
 * 単一のlive plugin dirを返す(後方互換)。pluginId指定でそのプラグインを選ぶ。
 */
export async function resolveLiveDir(liveDir, pluginId) {
  const dirs = await resolveLiveDirs(liveDir);
  const match = pluginId
    ? dirs.find((d) => d.pluginId === pluginId)
    : dirs[0];
  return match ? match.dir : liveDir;
}

/**
 * 制御プラグイン geo_driver のLivePageを返す。見つからなければnull。
 * 存在すれば plugin_id ルーティングで全プラグインを制御できる統一窓口になる。
 */
export async function getControlPage(liveDir) {
  const dirs = await resolveLiveDirs(liveDir);
  const c = dirs.find((d) => d.pluginId === "geo_driver");
  return c ? new LivePage(c.dir) : null;
}

// プロセス生存確認(EPERM=他ユーザーの生存プロセスなので alive 扱い)
export function pidAlive(pid) {
  try {
    process.kill(pid, 0);
    return true;
  } catch (e) {
    return e.code === "EPERM";
  }
}

// live dir パス中の最後の qgis-<pid> セグメントからpidを取り出す。
// qgis-<pid>/<pluginId>/ でも qgis-<pid>(旧レイアウト)でも、そのdirが
// 属するQGISプロセスのpidになる。見つからなければnull。
export function liveDirPid(dir) {
  let pid = null;
  for (const m of dir.matchAll(/qgis-(\d+)/g)) pid = Number(m[1]);
  return pid;
}

/**
 * 応答するlive plugin dirだけを返す(プローブ付き列挙)。
 *
 * 死んだQGISプロセスの残骸dirが大量に残っている環境でも速いのが要件:
 * - qgis-<pid> のpidが死んでいるdirはプローブ自体を行わずスキップする
 *   (残骸へのpyevalは必ずタイムアウトまで待つだけなので直列だと
 *    dir数×timeout 分止まる)
 * - qgis-<pid> 単位にグループ化し、新しいpidのグループから順に処理。
 *   グループ内は並列プローブ。allGroups=false(既定)なら応答があった
 *   最新グループだけを返して早期終了する(旧プロセスのハングした
 *   ドライバを待たない)。allGroups=trueなら全グループを走査して
 *   応答したdirを全て返す(ensure/reload等「全インスタンス対象」の用途)
 *
 * @param probe 応答確認 (d, timeoutMs) => Promise<void>。
 *   既定は reset()+pyeval("1")(resetで過去セッションの結果誤読を防ぐ)。
 * @param skip (d) => bool。trueを返すdirはプローブ前に除外(negative cache等)。
 * @param onProbeResult (d, ok) => void。プローブしたdirの成否通知。
 * @param isPidAlive (pid) => bool。テスト用の差し替え口。
 */
export async function probeLiveDirs(liveDir, {
  timeoutMs = 5000,
  allGroups = false,
  probe,
  isPidAlive = pidAlive,
  skip = null,
  onProbeResult = null,
} = {}) {
  const doProbe = probe || (async (d, ms) => {
    const page = new LivePage(d.dir);
    // 過去セッションの古いresultsによる誤検知を防ぐため一度空にする
    try { await page.reset(); } catch {}
    await page.pyeval("1", { timeoutMs: ms });
  });
  const tryProbe = async (d) => {
    try {
      await doProbe(d, timeoutMs);
      if (onProbeResult) onProbeResult(d, true);
      return d;
    } catch {
      if (onProbeResult) onProbeResult(d, false);
      return null;
    }
  };
  const dirs = await resolveLiveDirs(liveDir);
  const candidates = dirs.filter((d) => {
    const pid = liveDirPid(d.dir);
    if (pid !== null && !isPidAlive(pid)) return false;
    return !(skip && skip(d));
  });
  if (allGroups) {
    const results = await Promise.all(candidates.map(tryProbe));
    return results.filter(Boolean);
  }
  // qgis-<pid> 単位にグループ化(resolveLiveDirsは新しいpid順で
  // 同一pidのdirが連続して並ぶ)。旧レイアウト/単一dirは自分自身をキーにする。
  const groups = new Map();
  for (const d of candidates) {
    const key = d.pluginId === null ? d.dir : dirname(d.dir);
    let g = groups.get(key);
    if (!g) groups.set(key, (g = []));
    g.push(d);
  }
  for (const group of groups.values()) {
    const live = (await Promise.all(group.map(tryProbe))).filter(Boolean);
    if (live.length) return live;
  }
  return [];
}

/**
 * コマンド送信先のlive dirを選ぶ(dispatchPageの選択ロジック)。
 * hubプラグイン(既定geo_driver)が居ればそれを返し routed=true
 * (呼び出し側のpluginIdは plugin_id ルーティングとしてコマンドに載せる)。
 * 居なければ 対象pluginId → defaultPluginId → 先頭 の順で選び
 * routed=false(自身への送信にルーティングは不要)。
 */
export function pickDispatchDir(dirs, pluginId, defaultPluginId, { hub = "geo_driver" } = {}) {
  const ctrl = hub ? dirs.find((d) => d.pluginId === hub) : null;
  if (ctrl) return { dir: ctrl.dir, routed: true };
  const t = dirs.find((d) => d.pluginId === pluginId)
    || dirs.find((d) => d.pluginId === defaultPluginId)
    || dirs[0];
  return { dir: t.dir, routed: false };
}

/**
 * live dir選定のキャッシュ付きラッパ。
 * qgis-mcpのように「呼び出し毎にdispatch先を解決する」クライアントが、
 * staleなlive dirを毎回プローブして止まらないようにするためのもの:
 * - positive cache: 直近で応答したdir一覧をposCacheMsの間そのまま返す
 * - negative cache: 直近のプローブに失敗したdirをnegCacheMsの間スキップ
 *   (pidは生きているがドライバが無応答、の繰り返し待ちを避ける)。
 *   全滅した時だけnegative cacheを外して再確認してからensureへ落ちる
 *   (起動直後のドライバを誤って見逃さない)
 * - 早期終了: probeLiveDirs が最新qgis-<pid>グループで打ち切る
 * - 同時呼出しは走査を共有する(MCPはツール呼出しを並行処理し得る)
 *
 * @param ensure 全滅時のフォールバック(deploy済みQGISの起動等)。
 *   省略時は空配列を返す。
 */
export function createLiveDirSelector({
  liveDir,
  ensure,
  probe,
  isPidAlive,
  probeTimeoutMs = 4000,
  posCacheMs = 15000,
  negCacheMs = 30000,
  now = () => Date.now(),
} = {}) {
  let positive = null;        // { at:number, dirs:Array }
  const negative = new Map(); // dir -> 最終失敗時刻
  let inflight = null;        // 走査中のPromise(同時呼出しの共有)
  const scan = async (useNegative) => {
    let negSkipped = false;
    const live = await probeLiveDirs(liveDir, {
      timeoutMs: probeTimeoutMs,
      probe,
      isPidAlive,
      skip: useNegative
        ? (d) => {
          const ts = negative.get(d.dir);
          if (ts === undefined || now() - ts >= negCacheMs) return false;
          negSkipped = true;
          return true;
        }
        : null,
      onProbeResult: (d, ok) => {
        if (ok) negative.delete(d.dir);
        else negative.set(d.dir, now());
      },
    });
    return { live, negSkipped };
  };
  const doScan = async () => {
    let { live, negSkipped } = await scan(true);
    // negative cacheに頼って全滅した場合だけ、それを外して再確認する
    // (起動直後のドライバ等を誤って見逃さない。skipが無かったなら
    //  同じdirを打ち直すだけなので再スキャンしない)
    if (!live.length && negSkipped) live = (await scan(false)).live;
    if (!live.length && ensure) live = await ensure();
    if (live.length) positive = { at: now(), dirs: live };
    return live;
  };
  return {
    async dirs() {
      if (positive && now() - positive.at < posCacheMs) return positive.dirs;
      if (!inflight) inflight = doScan().finally(() => { inflight = null; });
      return inflight;
    },
    // キャッシュ済みのdirが死んだ等でコマンドがtimeoutした時に呼ぶ。
    // 次回呼出しで即再スキャンさせる。
    invalidate() {
      positive = null;
    },
  };
}

export class LivePage {
  /**
   * @param liveDir プラグイン側 WEBENGINE_LIVE_DIR と同じディレクトリ
   */
  constructor(liveDir) {
    this.dir = liveDir;
    this.cmdPath = join(liveDir, "commands.jsonl");
    this.resPath = join(liveDir, "results.jsonl");
    this.resOffset = 0;
    this.seq = 0;
    // 別クライアントや前セッションが残した同id結果を誤読しないよう、
    // インスタンスごとに一意なprefixをidに付ける(ドライバはidをそのままエコーする)
    this.session = `s${Date.now().toString(36)}${Math.random().toString(36).slice(2, 8)}`;
    this.pending = new Map();
    // ドライバが live_dir/token を書き出す場合、コマンドへの付与に使う。
    // undefined=未読 / null=ファイル無し(旧ドライバ)
    this._token = undefined;
  }

  async _readToken() {
    this._token = await readFile(join(this.dir, "token"), "ascii")
      .then((t) => t.trim() || null)
      .catch(() => null);
    return this._token;
  }

  /**
   * 以前のセッションの結果が残っているとid衝突で誤読するため初期化する。
   * commands.jsonl は切り詰めない: ドライバは読み取りoffsetを保持しており、
   * 切り詰め後にファイルが旧offsetを超えて再成長すると「縮小」と判定できず
   * コマンド行の途中から読み出してJSONDecodeError+コマンド喪失を起こす。
   * append-only にすればoffsetは常に行頭を指す。results側は追記専用で
   * offsetを持たないため、切り詰めても破壊的にならない。
   */
  async reset() {
    await mkdir(this.dir, { recursive: true });
    const { writeFile } = await import("node:fs/promises");
    await writeFile(this.resPath, "");
  }

  async _nextResult(id, timeoutMs = 45000) {
    const start = Date.now();
    while (Date.now() - start < timeoutMs) {
      if (existsSync(this.resPath)) {
        const text = await readFile(this.resPath, "utf8");
        const lines = text.split("\n").filter(Boolean);
        for (const line of lines) {
          try {
            const obj = JSON.parse(line);
            if (obj.id === id) {
              if (obj.error) throw new Error(obj.error);
              return obj.result;
            }
          } catch (e) {
            if (e instanceof SyntaxError) continue; // 書き込み途中の行
            throw e;
          }
        }
      }
      await new Promise((r) => setTimeout(r, 200));
    }
    throw new Error(`timeout waiting result id=${id}`);
  }

  _nextId() {
    return `${this.session}-${++this.seq}`;
  }

  async _send(cmd, timeoutMs = 45000) {
    await mkdir(this.dir, { recursive: true });
    if (this._token === undefined) await this._readToken();
    if (this._token) cmd.token = this._token;
    await appendFile(this.cmdPath, JSON.stringify(cmd) + "\n");
    try {
      return await this._nextResult(cmd.id, timeoutMs);
    } catch (e) {
      // ドライバreloadでトークンが変わった場合は読み直して1回だけ再送
      if (!String(e.message).includes("unauthorized")) throw e;
      await this._readToken();
      if (!this._token) throw e;
      const id = this._nextId();
      const retry = { ...cmd, id, token: this._token };
      await appendFile(this.cmdPath, JSON.stringify(retry) + "\n");
      return this._nextResult(id, timeoutMs);
    }
  }

  /**
   * JSを評価。Promiseはawaitされる。JSON化可能な値が返る。
   * ナビゲーション中などでrunJavaScriptのコールバックが捨てられると
   * プラグイン側がeval timeoutを返すため、その場合は新しいidでリトライする。
   * pluginId指定時はplugin_idルーティングで他プラグインへ転送される
   * (このpageが指すlive dirがgeo_driver等のハブである場合に有効)。
   */
  async evaluate(expression, { retries = 4, timeoutMs = 45000, pluginId } = {}) {
    for (let attempt = 0; attempt <= retries; attempt++) {
      const id = this._nextId();
      try {
        return await this._send(
          { id, type: "eval", expression, plugin_id: pluginId }, timeoutMs);
      } catch (e) {
        // "eval timeout"(ドライバ側宣言)と "timeout waiting result"(GUI飢餓で
        // 結果が返らない)はどちらも一過性なので新idで再送する。
        // コマンドはid単位で無害(古い結果は誰も拾わない)
        if (!String(e.message).includes("timeout") || attempt === retries) throw e;
        await new Promise((r) => setTimeout(r, 1000));
      }
    }
  }

  /**
   * QGISプロセス内でPythonを実行する(任意コード実行。検証モード専用)。
   * 式ならevalの結果、文なら `result` 変数の値が返る。
   * 名前空間には iface/view/driver が持続する。
   * pluginId指定時はそのプラグインのドライバ名前空間で実行される。
   * 例: pyeval("iface.activeLayer().name() if iface.activeLayer() else None")
   */
  async pyeval(code, { timeoutMs = 120000, pluginId } = {}) {
    return this._send(
      { id: this._nextId(), type: "pyeval", code, plugin_id: pluginId },
      timeoutMs);
  }

  async waitFor(selector, timeoutMs = 15000, { pluginId } = {}) {
    const start = Date.now();
    let lastErr;
    while (Date.now() - start < timeoutMs) {
      try {
        const found = await this.evaluate(
          `!!document.querySelector(${JSON.stringify(selector)})`,
          { timeoutMs: 5000, pluginId }
        );
        if (found) return;
      } catch (e) {
        // GUI/レンダラー飢餓中はevalが無応答になる。窓内では粘る
        lastErr = e;
      }
      await new Promise((r) => setTimeout(r, 250));
    }
    throw new Error(
      `waitFor timeout: ${selector}` +
      (lastErr ? ` (last error: ${lastErr.message})` : "")
    );
  }

  async click(selector) {
    return this.evaluate(
      `(()=>{const el=document.querySelector(${JSON.stringify(selector)});` +
        `if(!el)throw new Error("not found: ${selector}");el.click();return true})()`
    );
  }

  /**
   * リポジトリ側のbridge等を再importしてページを再読み込みさせる。
   * deploy/reloadPlugin不要。WEBENGINE_DEV_SRC 必須(未設定ならエラー返る)。
   */
  async devreload({ timeoutMs = 30000, pluginId } = {}) {
    return this._send(
      { id: this._nextId(), type: "devreload", plugin_id: pluginId },
      timeoutMs);
  }

  /**
   * PNG保存。pathはQGIS側から見える絶対パス。
   * target: view(既定)|window|canvas|mainwindow。
   */
  async screenshot(path, { pluginId, target } = {}) {
    return this._send(
      { id: this._nextId(), type: "screenshot", path, plugin_id: pluginId,
        target });
  }

  /** ドライバ状態(pid/プラグイン一覧/view有無/http_port)を返す。 */
  async status() {
    return this._send({ id: this._nextId(), type: "status" });
  }

  /** プラグインをload/startしてopen_dialogする(未ロードでも使える)。 */
  async openPlugin(pluginId, { timeoutMs = 60000 } = {}) {
    return this._send(
      { id: this._nextId(), type: "open_plugin", plugin_id: pluginId },
      timeoutMs);
  }

  /**
   * プラグインをホットリロード(sys.modules掃除+reloadPlugin+open_dialog)。
   * deploy済みコードの器側変更を反映する。QGIS再起動不要。
   */
  async reloadPlugin(pluginId, { timeoutMs = 120000 } = {}) {
    return this._send(
      { id: this._nextId(), type: "reload_plugin", plugin_id: pluginId },
      timeoutMs);
  }

  /**
   * プラグインのbridgeメソッドをプロセス内で直接呼ぶ。
   * JS経由のBridgeClient.callJsonと違いWebChannelを通らないため、
   * レンダラー飢餓中でも使える。JSON文字列の結果は構造化して返る。
   */
  async bridgeCall(method, args = [], { pluginId, timeoutMs = 120000 } = {}) {
    return this._send(
      { id: this._nextId(), type: "bridge_call", plugin_id: pluginId,
        method, args },
      timeoutMs);
  }

  /**
   * AIから利用可能なプラグインのカタログを返す。
   * bridgeを持つプラグインは pluginInfo() の自己記述
   * (summary/when_to_use/methods)を含む。利用プラグインの発見用。
   */
  async describePlugins({ timeoutMs = 45000 } = {}) {
    return this._send(
      { id: this._nextId(), type: "describe_plugins" }, timeoutMs);
  }

  close() {}
}

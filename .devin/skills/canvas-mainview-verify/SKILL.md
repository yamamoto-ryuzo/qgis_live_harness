---
name: canvas-mainview-verify
description: geo_webview の Open Canvas Main View（別プロセス埋め込み Canvas）の起動性能・二重起動・孤児プロセス・閉鎖後始末・機能回帰を実 QGIS で確認する標準手順。速度低下報告や canvas_embedded.py/canvas_embed_host.py 変更後の検証に使う
---

# Open Canvas Main View 動作確認手順

対象: `C:\devin\qgis_live_harness\qgis-plugin\geo_webview` の
`canvas_embedded.py` / `canvas_embed_host.py` / `plugin.py` / `bridge.py`。

この手順は実 QGIS 上で次を確認する。

1. Canvas Main View が二重起動していないか
2. QGIS 再起動・クラッシュ・プラグイン hot reload 後に孤児 `canvas_embed_host.py` が残っていないか
3. open/close/open の所要時間と status 遷移
4. WebGL・panel collapsed・compass-only・Live 連携・terrain など既存機能の喪失がないか
5. close 後に QGIS 2D 描画状態と外部プロセスが正しく復帰/終了するか

## 前提

- 作業ディレクトリ: `C:\devin\qgis_live_harness`
- 実 QGIS は dev deploy / junction 経由でリポジトリ内容を参照していること
- QGIS を変えたときは原則 `npm run live:devreload` で反映し、必要時のみ QGIS 再起動

## 1. 実 QGIS の準備

```sh
cd /c/devin/qgis_live_harness
npm run live:ensure
```

出力例:

```text
live dir: C:\devin\qgis_live_harness\test-results\live\qgis-32416\geo_driver (geo_driver)
```

以後 `<LIVE>` はこの live dir。bash では例えば:

```sh
LIVE=test-results/live/qgis-32416/geo_driver
```

既に QGIS が起動済みでもよい。複数 QGIS がある場合は、ユーザーが使っているプロファイル/プロセスの live dir を使う。

## 2. bridge/status の基本確認

`canvasMainView` bridge で状態を確認する。

```sh
node --input-type=module -e "import {LivePage} from './scripts/live-drive.mjs'; const p=new LivePage(process.argv[1]); console.log(await p.bridgeCall('canvasMainView',['status'],{pluginId:'geo_webview'}));" "$LIVE"
```

または plugin object 直接:

```sh
node --input-type=module -e "import {LivePage} from './scripts/live-drive.mjs'; const p=new LivePage(process.argv[1]); console.log(await p.pyeval('import qgis.utils\np=qgis.utils.plugins.get(\"geo_webview\")\nresult=p.embedded_live_status() if p else None'));" "$LIVE"
```

期待フィールド:

- `state`: `closed` / `starting` / `active` / `error`
- `pid`: 外部 `pythonw.exe` の PID
- `winId`: 埋め込んだ Win32 HWND
- `webgl`: `true`
- `webglRenderer`: 4.42.1以降は hardware/software 判定用の renderer 文字列(SwiftShader なら描画性能低下を疑う)
- `panelCollapsed`: `true`
- `mapCanvasRenderingPaused`: overlay 表示中は `true`、close 後は `false`

## 3. プロセス二重起動・孤児プロセス確認

Windows PowerShell で `canvas_embed_host.py` を列挙する。

```powershell
Get-CimInstance Win32_Process |
  Where-Object {$_.CommandLine -match 'canvas_embed_host.py'} |
  Select-Object ProcessId,ParentProcessId,Name,CommandLine
```

bash からは例:

```sh
powershell -NoProfile -Command 'Get-CimInstance Win32_Process | Where-Object {$_.CommandLine -match "canvas_embed_host.py"} | Select-Object ProcessId,ParentProcessId,Name,CommandLine | Format-List | Out-String -Width 240'
```

判定:

- Main View 1つにつき `pythonw.exe ... canvas_embed_host.py` は **1プロセスだけ**
- active status の `pid` と一致しないホストが残っていたら孤児/漏洩
- 孤児の `ParentProcessId` が既に存在しない PID の場合は、QGIS 終了/クラッシュ後に残った典型例
- 各ホストの子に `QtWebEngineProcess.exe` があるのは正常

## 4. CPU/メモリの簡易測定

`psutil` が使える Python で、QGIS・ホスト・WebEngine 子プロセスを含めて測る。

```sh
python - <<'PY'
import psutil, time
roots = [<QGIS_PID>, <ACTIVE_HOST_PID>]  # 例: [32416, 28000]

def tree(pid):
    try:
        p = psutil.Process(pid)
        return [p] + p.children(recursive=True)
    except Exception:
        return []

procs = []
for root in roots:
    procs += tree(root)
for p in {p.pid: p for p in procs}.values():
    try: p.cpu_percent(None)
    except Exception: pass
time.sleep(5)
for root in roots:
    print('root', root)
    total = 0.0
    for p in tree(root):
        try:
            cpu = p.cpu_percent(None)
            total += cpu
            print(' ', p.pid, p.name(), 'cpu%', round(cpu, 2),
                  'rssMB', round(p.memory_info().rss/1048576, 1))
        except Exception:
            pass
    print(' total', round(total, 2))
PY
```

注意:

- `cpu_percent` は初回呼び出しで基準化し、5秒後の2回目を見る
- 静止時でも高い CPU が続く場合は、無駄なタイマ/連続リサイズ/複数ビューを疑う
- ユーザー操作中の瞬間値だけで判断しない。静止時と操作時を分けて記録する

## 5. open/close/open の時間測定

一時スクリプトを `test-results/perf/canvas-open-probe.mjs` に作って測る。
`test-results/` は生成物置き場なので repo 正本にしない。

```sh
mkdir -p test-results/perf
cat > test-results/perf/canvas-open-probe.mjs <<'EOF'
import { LivePage } from '../../scripts/live-drive.mjs';
const liveDir = process.argv[2];
if (!liveDir) throw new Error('usage: node canvas-open-probe.mjs <liveDir>');
const page = new LivePage(liveDir);
const pluginExpr = `import qgis.utils\np=qgis.utils.plugins.get('geo_webview')`;
const sleep = ms => new Promise(r => setTimeout(r, ms));
async function status() {
  return page.pyeval(pluginExpr + `\nresult=p.embedded_live_status() if p else {'state':'missing'}`);
}
async function close() {
  return page.pyeval(pluginExpr + `\np.close_embedded_live_view()\nresult=p.embedded_live_status()`);
}
async function open() {
  return page.pyeval(pluginExpr + `\nresult=p.open_embedded_live_view()`);
}
const before = await status();
console.log(JSON.stringify({event:'before', before}));
if (before.state === 'active' || before.state === 'starting') {
  const tc0 = Date.now();
  const closed = await close();
  console.log(JSON.stringify({event:'closed', elapsedMs:Date.now()-tc0, closed}));
  await sleep(500);
}
const t0 = Date.now();
const openResult = await open();
const openReturnMs = Date.now() - t0;
console.log(JSON.stringify({event:'open-return', elapsedMs:openReturnMs, openResult}));
let last = null, firstActiveMs = null, readyMs = null;
for (let i = 0; i < 80; i++) {
  const s = await status();
  last = s;
  const elapsed = Date.now() - t0;
  if (s.state === 'active' && firstActiveMs == null) {
    firstActiveMs = elapsed;
    console.log(JSON.stringify({event:'active', elapsedMs:elapsed, status:s}));
  }
  if (s.state === 'active' && s.webgl === true && s.panelCollapsed === true) {
    readyMs = elapsed;
    console.log(JSON.stringify({event:'ready', elapsedMs:elapsed, status:s}));
    break;
  }
  await sleep(250);
}
console.log(JSON.stringify({event:'done', openReturnMs, firstActiveMs, readyMs, last}));
EOF
node test-results/perf/canvas-open-probe.mjs "$LIVE"
```

記録する値:

- `closed.elapsedMs`: close が GUI スレッドを塞ぐ時間
- `open-return.elapsedMs`: `open_embedded_live_view()` が返るまでの時間
- `active.elapsedMs`: native window 埋め込み完了まで
- `ready.elapsedMs`: `active + webgl=true + panelCollapsed=true` まで

解釈の目安:

- close が 2〜3秒かかる場合は graceful close が失敗し、terminate/kill fallback に時間を使っている可能性
- open-return が数秒かかる場合は `_live_url()`・サーバ起動・プロセス起動前処理・前回プロセス close を疑う
- ready が遅い場合は CDN ネットワーク、初回 Chromium 起動、tile/terrain データ読込も含む。コード差分を見るときは同一 URL・同一キャッシュ条件で比較する


### 二重 open / no-op 確認

active 状態で同じ engine/mode の open を再度呼び、PID が変わらず即 return することを確認する。

```sh
cat > test-results/perf/noop-open-probe.mjs <<'EOF'
import { LivePage } from '../../scripts/live-drive.mjs';
const page = new LivePage(process.argv[2]);
const code = `import qgis.utils,time
p=qgis.utils.plugins.get('geo_webview')
before=p.embedded_live_status()
t0=time.perf_counter()
p.open_embedded_live_view()
after=p.embedded_live_status()
result={'elapsedMs':round((time.perf_counter()-t0)*1000,1),'samePid':before.get('pid')==after.get('pid'),'pid':after.get('pid')}`;
console.log(await page.pyeval(code));
EOF
node test-results/perf/noop-open-probe.mjs "$LIVE"
```

期待: `samePid=true`、`elapsedMs` は通常数 ms〜数十 ms。

### Live flush の GUI ブロック確認

Canvas アプリ(:8510)未起動でも、Live 更新が GUI スレッドを 1.5s 級で塞がないことを確認する。

```sh
cat > test-results/perf/live-flush-probe.mjs <<'EOF'
import { LivePage } from '../../scripts/live-drive.mjs';
const page = new LivePage(process.argv[2]);
const code = `import qgis.utils,time
p=qgis.utils.plugins.get('geo_webview')
ctl=p._live_sync
ctl._structural=True
t0=time.perf_counter()
ctl._flush()
result={'flushMs':round((time.perf_counter()-t0)*1000,2)}`;
console.log(await page.pyeval(code));
EOF
node test-results/perf/live-flush-probe.mjs "$LIVE"
```

期待: 通常 10ms 前後〜数十 ms。`detect_kasugai()` の 1.5s timeout がそのまま出る場合は GUI スレッドで同期 HTTP プローブしている。

## 6. 機能回帰チェック

最適化で削除/間引きした処理が機能を壊していないか、最低限以下を確認する。

### 埋め込みライフサイクル

1. open → `state=active`、`webgl=true`、`panelCollapsed=true`
2. close → `state=closed`、active PID の `pythonw.exe` と子 `QtWebEngineProcess.exe` が消える
3. close 後 `mapCanvasRenderingPaused=false`（QGIS 2D renderFlag が復帰）
4. 再 open で新しい PID が1つだけでき、古い PID が残らない

### パネル/ナビゲーション

- URL に `panel=collapsed` があること
- Canvas の左コントロールパネルが collapsed になっていること
- navigation toolbar は完全非表示ではなく `compass-only`（方位のみ）になっていること

### Live 連携

- URL の `kasc=` が `http://127.0.0.1:<port>/live/kasc` を指すこと
- QGIS 側でレイヤ追加/削除または可視性変更後、Canvas に反映されること
- `live_sync` の flush を停止しない変更の場合は、従来通り debounce 後に反映されること

### terrain / DEM

- DEM グループがあるプロジェクトで terrain source が従来通り export/live されること
- `terrain:` 既存 endpoint の再利用挙動を壊していないこと（関連変更時のみ）

### UI 操作

- Main View 上でマウス操作（回転/ズーム）できること
- QGIS ウィンドウリサイズで Canvas 表示領域が追随すること
- overlay mode と dock mode を変更した場合は両方で追随を確認すること

## 7. よくある原因と見る場所

- **孤児プロセス**: `canvas_embed_host.py` が QGIS 終了後も残る。親 PID 監視/heartbeat がないと発生しやすい
- **close の遅延**: 現在の実装は状態を持たない viewer を `QProcess.kill()` で即終了する。旧実装では command file 経由 close が効かず、`waitForFinished` → `terminate` → `kill` の timeout 合計だけ GUI を塞いでいた
- **連続リサイズ**: `geometry_timer` が無変更でも `SetWindowPos`/`setGeometry`/`raise_` を繰り返すと Chromium 側に負荷が出る可能性
- **report file の高頻度読み**: startup 後も 120ms 間隔で JSON を読み続けるのは無駄。状態確立後は間隔を下げるか停止を検討
- **panel collapse の二重適用**: CDN/Canvas 側 `shared/ui-config.js` が `panel=collapsed` を処理する場合、host 側 JS fallback は冗長な可能性。削除時は stable/unstable/local 配信で確認
- **CDN ネットワーク遅延**: hosted URL 使用時は初回 load がネットワーク依存。コード最適化と切り分けて記録する

## 8. 完了条件

- `canvas_embed_host.py` が active 1プロセスのみで、close 後 0 プロセス
- open/close/open で PID が増殖しない。active 中の同一 engine/mode での再 open は no-op で PID が変わらないこと
- close 後に QGIS 2D 描画復帰
- `webgl=true` / `panelCollapsed=true` / `state=active` を確認
- 少なくとも1回、QGIS ウィンドウリサイズ後に埋め込み領域が追随
- 変更前後の open/close 時間・静止時 CPU を RESULTS または作業ログへ記録

# qgis-ai-verify 検証で検出した実装課題

検証実行: 2025 (capability.json updated 参照)。AI-plane は devin_acp / swe-2-high で全項目実施。
issue 管理ツール(dispatcher MCP)が利用不可だったため本ファイルに記録。

## ISSUE-1: geo_import のモーダル exec() が制御チャネルを枯渇させる → 対応済み(2.10.17)

- 対象: `plugin.geo_import.action.GeoImport.run`,
  `plugin.geo_import.dialog.GeoImportDialogSettings`,
  `plugin.geo_import.bridge.openSettings`
- 症状: AI-plane でこれらを自然言語実行すると `dlg.exec()` が GUI スレッドを
  占有し、live-driver の `/api/cmd` が応答不能になる(channel dead)。
- 判定: 実装側の問題。bridge/AI 経路から呼ばれる入口は `exec()` ではなく
  非モーダル `show()`(または `open()` + WA_DeleteOnClose)にすべき。
  bridge.py 自体は show/exec を区別する記述があるため、run/openSettings
  経路の exec 使用が不整合。
- 対応(2026-11-21): `geo_import_main.py` の exec() 3箇所を非ブロッキング化。
  `run()` は `_open_main_dialog()` 分離+`show()`/`finished` 管理、
  設定不備時は `open()`+`accepted` シグナルでメインへ続く、
  `open_settings()` は `open()`+二重起動防止。実機検証: run() 0.3s・
  open_settings() 0.2s で即応答しダイアログは正常表示を確認
- 検証上の措置(履歴): 3 項目を AI-plane `no_llm` に変更(手動検証項目)。

## ISSUE-2: geo_userfunc `_FunctionEditDialog` が GUI ハングを引き起こす → 対応済み(1.0.10)

- 対象: `plugin.geo_userfunc.dialog._FunctionEditDialog`
- 症状: AI 経由で開くと QGIS 全体が無応答になり、プロセス強制終了が必要に
  なった(複数回再現)。
- 判定: 実装側の問題(モーダル再入またはシグナルデッドロックの疑い)。
- 対応(2026-11-21): `manager_dialog.py` の `exec()` を廃止し
  `_open_editor()` へ集約(`open()`+`WA_DeleteOnClose`+`finished`→refresh+
  同一ファイル二重オープン防止)。実機検証: 管理ダイアログからの
  エディタ起動が非ブロッキングで即応答を確認
- 検証上の措置(履歴): AI-plane `no_llm` に変更。

## ISSUE-3: 長時間 AI 実行中に QGIS GUI スレッドが飢餓し channel dead になる → 一部対応(1.0.3)

- 症状: run_ai.py 実行中、特定項目(上記モーダル系以外でも稀に)で
  `/api/health` は生きているが `/api/cmd`(pyeval)が無応答になる。
  8 連続エラーで runner が abort。
- 観測: セッション再起動で回復。同一項目の再実行では必ずしも再現しない。
- 判定: geo_driver の制御チャネルが GUI スレッド依存で、長時間・高頻度の
  pyeval/screenshot 連打に対する耐性が不足。watchdog/自動再接続の検討余地。
- 対応(2026-11-21): 実行中コマンドの追跡を追加。`submit()` タイムアウト
  応答と `status` 応答に `busy`(id/type/since)・`queued`(滞留数)を出し、
  呼出側がリトライ/再起動を判断できるようにした。GUIスレッド上の
  実行は安全にプリエンプトできないため可視化まで。回復は従来どおり
  外部再起動(Phase 3-3 規則)を使う
- 対応済み(既存): run_ai.py は 30 項目ごとに ACP セッションをローテート済み。

## ISSUE-4: `live:ensure` の stale セッション probe がタイムアウトする → 対応済み

- 症状: `%USERPROFILE%\.qgis-live\` に死んだセッション JSON が多数残ると、
  probeAll が 180s タイムアウトして既存/新規セッションの確立に失敗する。
- 対応(2026-11-21): 二面で恒久対策。
  - geo_driver 起動時に `~/.qgis-live/` の死んだ pid の registry JSON を
    自動掃除(`__init__._sweep_stale_registry()`。pid 流用時は残す)。
    実機で 24件→1件に掃除されることを確認
  - `scripts/qgis-session.mjs probeAll` が `qgis-<pid>` dir の pid を
    `process.kill(pid,0)` で事前除外し、残りを `Promise.all` 並列 probe
- 対応(履歴): 検証では `WEBENGINE_LIVE_DIR=test-results/live2` のクリーンな
  ディレクトリで回避。
- 関連ファイル: `scripts/qgis-session.mjs`,
  `qgis-plugin/geo_driver/__init__.py`

## ISSUE-5: カタログ ID `qgis.action.noname` / `qgis.action.2` の重複・不安定化 → 対応済み

- 症状: objectName を持たない QAction(ドック/ツールバーの toggle)が
  `noname` や `2` の id で大量重複登録される。結果ファイル名が衝突し
  (run_ai.py で `#idx` サフィックスを付与して対処)、項目の一意識別が困難。
- 判定: build_catalog/enum_qgis の id 生成が不安定。objectName 空の場合は
  action text / dock title / 親ツールバー名から安定 id を導出すべき。
- 影響: 現状でも出現順ペアリングで動作はするが、セッション間で順序が
  変わると結果が別項目に紐付く危険がある。
- 対応(2026-11-21): `build_catalog.stable_action_id()` 追加。根本原因は
  `slug()` が非ASCIIを潰すため日本語テキスト/objectName が全て
  "noname" 化していた点。objectName 非空でも slug 結果が noname なら
  `text|path|shortcut` の SHA-1(`a_<hex10>`)へフォールバック。
  メニュー dedup key に path も追加(同名別メニュー項目の潰れ解消)。
  移行: 旧 noname 107件 removed、`a_*` 129件を再収録し一括実機再検証で
  pass 111/skip 18 を書戻し済み

## ISSUE-6: 検証コード側の修正(run_ai.py — 今回修正済み)

- 複数行 assert_code が `bool(<code>)` ラップで構文崩壊 → 複数行は
  `result = <code>` 直評価に修正。
- pyeval 名前空間に QAction/QDockWidget/QToolBar が無いセッションで
  assert error 連発 → ASSERT_CODE に import プリリュードを前置。
- AI がツール引数に `\uXXXX` エスケープで日本語を書くと expect regex が
  不一致 → ツール痕跡テキストを `\uXXXX` 実文字化した第2候補にも適用。
- これらは検証ハーネス側の欠陥であり、製品コードの問題ではない。

## ISSUE-7: geo_webview pluginInfo の cms* 5メソッドが検証カタログ未収録

- 対象: `cmsRegisterLayer` / `cmsSchema` / `cmsSettings` / `cmsStatus` /
  `cmsUploadKasc` (pluginInfo.methods 41件のうち features.json 側37件止まり)
- 症状: describe_plugins には公開されているが
  `qgis-plugin/geo_webview/verify/features.json` に項目がなく、
  capability.json にも取り込まれない(AI 操作面の検証対象から漏れる)。
- 判定: カタログ陳腐化(自己記述不備)。bridge 実装は正常で
  `cmsStatus()` は tool-plane で ok 応答確認済み。
- 起票: https://github.com/yamamoto-ryuzo/qgis_live_harness/issues/22
- 検出: 2026-11-18 geo_webview スコープ tool-plane 検証時

## ISSUE-8: geo_import bridge `addServer` のカスタムサーバーが reload 後に失われる

- 対象: `qgis-plugin/geo_import/verify/features.json#bridge.addServer`
- 症状: `addServer` → `reload` → `getSettings` で `custom_servers` が空になり、`removeServer` も `not a custom server` になる。
- 判定: 実装不具合。bridge が `{"url": url}` だけを保存する一方、settings load 側は `url`+`type` 必須の dict として解釈するため永続化形式が不一致と考えられる。
- 起票: https://github.com/yamamoto-ryuzo/qgis_live_harness/issues/23
- 検出: 2026-12-01 実機完全検証(full-runtime + persistence probe)
- 対応(2026-12-01): geo_import 2.10.19。bridge addServer が CKAN/LOCAL
  type を付与し、local/file パスを正規化して保存するよう修正。settings load
  側も type 欠損の既存データを推定復元するようにした。repo コードを実機
  QGISへalias importし addServer→save→fresh load の永続化を確認
  (verify/results/fix-runtime-probe/results.json)。2026-12-01 に
  ユーザー承認で deploy(dev) へ切替え、実機QGIS PID 23784 で reload 後の
  実プラグインでも addServer→reload→getSettings の永続化と removeServer
  cleanup を確認。Issue #23 は commit 9d0baa59 push 後に完了コメント付きで close 済み

## ISSUE-9: geo_userfunc `evalExpression` の feature_id 指定経路が TypeError

- 対象: `qgis-plugin/geo_userfunc/verify/features.json#bridge.evalExpression`
- 症状: `evalExpression("1+1", layer_id, 1)` が `QgsVectorLayer.getFeature(): argument 1 has unexpected type 'QgsFeatureRequest'` で失敗する。
- 判定: 実装不具合。`_eval_expression` が `layer.getFeature(QgsFeatureRequest(...))` を呼んでいるが、現行 QGIS 4 の binding では feature id を直接渡す必要がある。
- 起票: https://github.com/yamamoto-ryuzo/qgis_live_harness/issues/24
- 検出: 2026-12-01 実機完全検証(full-runtime)
- 対応(2026-12-01): geo_userfunc 1.0.12。QGIS 4 binding に合わせ
  feature id を直接 `layer.getFeature()` へ渡すよう修正。repo コードを
  実機QGISへalias importし feature_id 指定で属性値取得を確認
  (verify/results/fix-runtime-probe/results.json)。2026-12-01 に
  ユーザー承認で deploy(dev) へ切替え、実機QGIS PID 23784 で reload 後の
  実プラグインでも feature_id 指定で alpha を取得確認。Issue #24 は commit 9d0baa59 push 後に完了コメント付きで
  close 済み

## ISSUE-10: geo_excel のパス正規化と run 失敗応答 → 対応済み

- 症状1: 出力先を `C:/...` 形式で指定すると Excel COM が
  「ファイルにアクセスできません」で失敗し、`C:\...` 形式では成功する。
- 症状2: 同名ブックが開かれている等で出力未達でも bridge `run()` の
  上位応答が `ok:true` になり、AI/自動制御が失敗を見落とす可能性がある。
- 対応(2026-12-01): geo_excel 1.10.2。exportList/exportSingle/
  exportSingleBulk と bridge.validateRun のパス解釈を `os.path.normpath`
  で正規化。run() は出力未達時に `ok:false`・`executed_count`・
  `failed_count`・`results`・`messages` を返すようにした。repo コードを
  実機QGISへalias importし、`C:/...` 指定で list/single/bulk xlsx 実生成、
  出力先不存在時の `ok:false` を確認
  (verify/results/fix-runtime-probe/results.json)。2026-12-01 にユーザー承認で
  deploy(dev) へ切替え、実機QGIS PID 23784 の geo_excel も junction 経由の
  修正版へ reload 済み

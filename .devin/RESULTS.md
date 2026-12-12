# RESULTS — 修正課題の引き継ぎ

最終更新: 2026-12-12 / 更新者: DEM自動補完+compass-only実装セッション(実装と実機/ブラウザ検証は完了。pre-commit・コミット・公開範囲の判断を実施中)

## 現在作業(2026-12-12 DEM自動補完 + compass-only)

ユーザー指示2件: (1) QGIS起動/プロジェクト読込時に DEM が無ければ DEM グループ群を自動追加する、(2) `panel=collapsed` のナビパネルは完全最小化せず方位コンパスだけ残す。

実装済み:
- geo_webview 4.40.0: `kasc_import.py` に `dem_preset_state`/`ensure_dem_preset_layers`、plugin 起動・readProject/newProjectCreated 後の自動補完、bridge `demPresets`、重複防止、全プリセット非表示化。`kasugai_auto_dem=false` で無効化
- KASUGAI Canvas 7.3.2: `web/shared/ui-config.js` で `panel=collapsed` 時 navigation-toolbar を `compass-only` 起動に変更。全エンジンで早期に効く共通トグルハンドラを追加。GSI Maps に compass-only 対応のコンパス/最小化UIを追加。QGIS埋め込みホスト側にも旧CDN向け fallback を追加

検証済み:
- 実QGIS: bridge `demPresets` = layer_count 7/terrain_capable 2、force 再実行 added=0。隔離 QgsProject でも 7層追加・全層非表示・再実行 added=0。QSettings 無効時0回/有効時1回呼出を確認
- Playwright: cesium/openlayers/maplibre/leaflet/navara/gsimaps の6/6で initial=compass-only、トグルが compass-only→collapsed→full→compass-only と巡回することを確認
- `pytest tests/unit`: 182 passed、compileall OK、geo_webview flake8 0件、bandit HIGH 0、Qt6 Check 0件、Canvas `node --check`+`cargo check` OK
- `verify/features.json` の DEM 関連4機能は pass 登録済み

残り:
- pre-commit 両リポジトリ実行中。完了後にコミット
- Canvas CDN stable/unstable 同期・Canvas 7.3.2配布ZIPリリース・geo_webview 4.40.0 ZIP/プラグイン公開は未実施。公開はユーザー確認後に行う


## 結論(2026-12-12 ユーザー判断)

**qgisdisp は「動作が遅く不安定」と判明したため、ユーザー指示で全撤去し元の per-layer live 行へ戻した。** 今後の進化は qgisdisp 以外の方向で検討する。撤去済みの範囲:

- qgis_live_harness 側: `live_kasc.py` の qgisdisp 行出力、`server_manager.py` の `/live/qgisdisp/*`・identify・metatile/LRU 描画、`kasugai_export.py` `_qgisdisp_excluded_layer_ids`、`kasc_import.py` reverse import、`qgisdisp_helpers.py`、対応テスト・docs/SPEC/metadata/CHANGELOG を撤去または復元
- kasugai_canvas 側: `web/shared/qgisdisp.js`、全6エンジンの qgisdisp raster/identify 経路、`kasc.js`/`kasc_loader.js` の行種別、docs の qgisdisp 記述を撤去
- **残すもの**: Open Canvas Main View(別プロセス埋め込み)+ `panel=collapsed` パネル修正(4.39.0 として CHANGELOG/metadata を再整理。4.39.x は未公開だったため qgisdisp 版番号は抹消し Main View を 4.39.0 とした)

## 撤去後の検証(済)

- 実機 QGIS PID 24220 でプラグイン再ロード後: `GET /live/kasc` に qgisdisp 行が出ない(0件)、`/live/qgisdisp/...` は 404、各行は従来の `geojson:`/`gpkg:` per-layer live 行に戻っている
- `pytest tests/unit`: **181 passed**、compileall OK、Canvas 対象JS `node --check` OK
- 作業ツリーに qgisdisp 参照ゼロ(grep 確認)

## qgisdisp 時代に判明した技術メモ(将来の参考)

- タイル描画自体は QgsMapRendererParallelJob で正しく動く。ラベルは metatile 単位で1描画=1配置になるため、単独タイル描画よりラベルが疎になる(ポリゴン重心に1回だけ)。metatile 4×4 内ではタイル境界はシームレスだが、高倍率で行政区ラベル等が視覚的に消えるのはこのため
- 重いプロジェクトでは cold metatile 2.17–2.54秒、warm HIT 0ms。cold はプロジェクト依存で顕著
- `with3d.qgs` のような重い fixture を LiveDriver pyeval から `QgsProject.read()` すると、測地系変換ダイアログの入れ子イベントループ中に 3D ビューのレイヤ同期で QGIS 本体が access violation する(QGIS 4.4.0/Qt6.11.3)。重い fixture の自動読込検証は危険なので行わない
- identify は QgsMapToolIdentify への置換まで進めたが、GUI ディスパッチ後はキャンセル不能で、重いプロジェクトでは QGIS ごと応答不能になるリスクが残ったままだった

## リリース作業メモ(2026-12-12 実施済み/残り1件)

実施済み:
- kasugai_canvas commit 847b1c80 push 済み(panel=collapsed + docs)
- qgis_live_harness commit f988a275(4.39.0 Main View) + d25b3de5(flake8修正) push 済み
- geo_webview セキュリティスキャン合格: bandit HIGH 0・flake8 0件・Qt6 Check 0件・pytest 181 passed
- dist/geo_webview-4.39.0.zip ビルド済み(47 files, 853 KB)
- kasugai_qgis 2.9.4 リリース済み: プロファイル同梱 geo_webview 4.36.1→4.39.0・geo_excel 1.10.4・geo_legend 2.10.2・geo_search 4.5.5・geo_userfunc 1.0.13。tag v2.9.4 push・Pages デプロイ確認 update.json=2.9.4(full update)

残り1件(ユーザーが自分でやると回答):
- [ ] plugins.qgis.org への **geo_webview-4.39.1.zip** アップロード(4.39.0 は Main View アイコン専用化で 4.39.1 に更新済み。4.39.0.zip は使わない)。手順: https://plugins.qgis.org/geo_webview/tokens/ で Bearer トークン発行 → `curl -X POST "https://plugins.qgis.org/plugins/api/geo_webview/version/add/" -H "Authorization: Bearer <TOKEN>" -F "package=@dist/geo_webview-4.39.1.zip"`。成功時 HTTP 201。スキャン結果はメール通知+ブラウザの Security Scan タブで確認。承認はスタッフレビュー待ち(作者不可)

## 残課題(2026-12-12 verify-completion 監査時点)

なし。以下はすべて完了済み:

- Canvas Main View `panel=collapsed` ハンドラ: CDN stable/unstable 両チャンネルへ `publish_cdn.py --commit --push` で同期済み(2026-12-12、kasugai-canvas-web commit a8fc388/246fff1、ui-config.js collapsed=2箇所、qgisdisp 参照0を確認)。埋め込み Main View は CDN stable でもパネル最小化が効く状態
- Canvas Main View 実機検証(2026-12-12): open→status active・winId=1183004・webgl=true・panelCollapsed=true(CDN stable配信ハンドラ実動)・childState=loaded・mapCanvasRenderingPaused=true。Win32検証: 子HWND( pid 24560)の親はQGIS PID 24220所有で真に埋め込み・visible。スクリーンショット test-results/mainview-check/open.png で Canvas 描画(トップダウン東京・行政区域+ラベル)を目視確認。close→state closed・pid/winId null・mapCanvasRenderingPaused=false(2D描画が復帰)。panelsHidden=0(QGISパネル非接触=仕様通り)
- panel=collapsed 拡張(2026-12-12): レイヤパネルに加えベースマップコントロール・ナビゲーションツールバーも最小化するよう `web/shared/ui-config.js` を拡張(全エンジン共通)。Playwright 5エンジン+逆確認 6/6 PASS、CDN stable/unstable 同期・配信確認、実機 Main View で3要素すべて非表示+地図描画を目視確認(test-results/mainview-check/panels-collapsed.png)、close で描画復帰。kasugai_canvas commit 405fd53f push 済み。geo_webview 側は変更不要(host fallback はレイヤパネルのみだが CDN 正規経路が3要素を処理)
- Main View アイコン専用化(2026-12-12, 4.39.1, commit cefe683a): Live View と同一だったアイコンを画面いっぱいの3Dキューブ+モニターの専用デザイン `icon_main_view.png` へ。実機リロード後に pixmap 比較で Main View=新アイコン/Live View=従来アイコンを確認。flake8/bandit/pytest 181 passed、dist/geo_webview-4.39.1.zip ビルド済み。注意: kasugai_qgis 2.9.4 同梱は 4.39.0 のまま(差分はアイコンのみ・次回同期で吸収)。リロードを geo_webview 自身の 8089 リレー経由で行うとサーバ切断で QGIS が一時無応答になる(約1分で復帰)。今後の reload は geo_driver 独立経路を使うこと
- GitHub issues: harness #25 / canvas #141 は撤去注記付きで close 済み
- kasugai_canvas 側の `- [ ]` 残課題も 0 件(同リポジトリ RESULTS.md 参照)

## 完了した課題


完了確定済み課題はこのファイルに残さず、運用側 `.devin/events.jsonl` projection に残す。

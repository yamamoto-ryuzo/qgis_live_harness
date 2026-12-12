# RESULTS — 修正課題の引き継ぎ

最終更新: 2026-12-12 / 更新者: verify-completion 最終監査(qgisdisp撤去・CDN同期・Main View実機検証すべて完了。両リポジトリ `- [ ]` 残課題0件・todo pending/in_progress なし。コミット未実施=指示外)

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

## 残課題(2026-12-12 verify-completion 監査時点)

なし。以下はすべて完了済み:

- Canvas Main View `panel=collapsed` ハンドラ: CDN stable/unstable 両チャンネルへ `publish_cdn.py --commit --push` で同期済み(2026-12-12、kasugai-canvas-web commit a8fc388/246fff1、ui-config.js collapsed=2箇所、qgisdisp 参照0を確認)。埋め込み Main View は CDN stable でもパネル最小化が効く状態
- Canvas Main View 実機検証(2026-12-12): open→status active・winId=1183004・webgl=true・panelCollapsed=true(CDN stable配信ハンドラ実動)・childState=loaded・mapCanvasRenderingPaused=true。Win32検証: 子HWND( pid 24560)の親はQGIS PID 24220所有で真に埋め込み・visible。スクリーンショット test-results/mainview-check/open.png で Canvas 描画(トップダウン東京・行政区域+ラベル)を目視確認。close→state closed・pid/winId null・mapCanvasRenderingPaused=false(2D描画が復帰)。panelsHidden=0(QGISパネル非接触=仕様通り)
- GitHub issues: harness #25 / canvas #141 は撤去注記付きで close 済み
- kasugai_canvas 側の `- [ ]` 残課題も 0 件(同リポジトリ RESULTS.md 参照)

## 完了した課題


完了確定済み課題はこのファイルに残さず、運用側 `.devin/events.jsonl` projection に残す。

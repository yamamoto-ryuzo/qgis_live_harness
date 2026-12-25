# RESULTS — 修正課題の引き継ぎ

最終更新: 2026-12-25 / 更新者: Devin CLI(全課題完了・実機総合確認まで実施)

## 未完了の課題

- [x] QGIS 起動時ダイアログ — 原因特定・修正完了(geo_webview 5.4.3)。真犯人は DEM プリセット自動補完: newProjectCreated/readProject で地形レイヤ自動追加→空プロジェクト起動直後から dirty→開き直し/終了のたび保存確認。追加前 clean なら追加後に dirty クリアする修正で、実機検証(空プロジェクト起動で * 無し・終了時ダイアログ無し)合格
  - 状況: 調査中
  - メモ: 起動直後にレイヤツリー(DEM/Re:Earth Terrain 等)が見える状態で保存確認が出る = 起動時復元後にプロジェクトが dirty 化+開き直し動作の兆候。geo_driver REST は 127.0.0.1:60255(pid 28816, token は ~/.qgis-live/28816-geo_driver.json)だが pyeval は非同期 submit 型で結果取得方法が未確立(/api/pyeval/submit-1 は not found)。qgis-session.mjs 等の harness スクリプト経由が正しい経路かも

- [x] リリース 7.4.5 完了 — kasugai_canvas 7.4.5 push+CDN stable/unstable 配信、geo_webview 5.4.2 harness push+ZIP、kasugai_qgis 2.9.13 タグ公開(update.json 確認済)
  - 状況: 未着手・上記課題群の完了後に実施
  - メモ: 手順は確立済み(前回7.4.4実績): kasugai_canvas bump+build+push → CDN stable/unstable 同期(push 競合時は pull --rebase) → geo_webview 5.4.2 セキュリティスキャン+ZIP ビルド → kasugai_qgis --sync-plugins+full-update+tag+publish。geo_webview ZIP は plugins.qgis.org アップロード判断が必要(前回 5.4.1 もユーザー判断待ちで留保中)

## index.html 表示問題の調査(2026-12-25 完了)

ユーザー報告「index.htmlが表示されていないのでは」への調査:

- **結論: index.html 自体に異常なし**。file:// 直開きでも canvas-server 経由でも6エンジンカード・管理者注記・分離ボタンが完全レンダリング(JS エラーゼロ)を検証
- 実態: canvas-server ウィンドウが他アプリ(PDF/フォト)の背面に埋もれていた。フレームレス化でタイトルバーが細く見失いやすい。ウィンドウ位置(100,80/1100x750)・visible 正常、topmost 指定で前面表示を確認後に解除
- 停止原因: ユーザーがウィンドウを閉じるとプロセス終了する設計通りの挙動で、再起動で復旧(8091 で稼働確認)
- **恒久対策の提案をユーザーへ提示(判断待ち)**: (1)多重起動防止+既存ウィンドウ前面化(AGENTS.md 第2部 §2.2 パターン、canvas-server 未実装) (2)起動時の前面化保証+アイコン埋め込み。実施可否はユーザー回答待ち

## ユーザー判断待ち(ブロッカー)

- plugins.qgis.org への geo_webview ZIP アップロード(トークン必要)
- canvas-server 多重起動防止+ウィンドウ前面化の実装(7.4.6 相当・上記提案)


## 実機総合確認(2026-12-25 完了)

実機フォルダ `C:\kasugai\kasugai_canvas\QGIS_projects\ProjectFile` を最新コード(geo_webview 5.4.3 + canvas-server 7.4.5)で再エクスポートし総合検証:

- **エクスポート**: ユーザーの稼働 QGIS から `GET :8089/kasugai` で再生成成功(layers:6, tiles:33)。canvas-server.exe 6606336 bytes(7.4.5)同梱・ui.config.sample.json 同梱確認
- **内包エンジン 7.4.5 化**: 新版 canvas-server(8091)起動 + `POST /api/setup-engine` → `done:5400749`(7.4.5 zip サイズ一致)で CDN から正規ダウンロード+展開。ui-config.js/qml-2d.js/plugin-panels.js に 7.4.5 修正反映確認
- **タブ順**: OpenLayers(内包7.4.5)でプラグインタブ pugp-* が先頭挿入されることを確認(-panel 正規化が実機で動作)
- **凡例ピン**: OpenLayers で 316 スウォッチ 54x54 hidpi 描画確認(背景矩形除去はピクセル検証済み)
- **カスタムタイトルバー**: WebView2 実機で ◀▶⟳ + タイトル + 最小化/最大化/閉じるが表示されることを画面確認
- **ランチャー**: 管理者向け注記(黄色)・準備できていますボックス・エンジンカード(紹介文付き)・「このフォルダのエンジンで開く/ホスト版CDNで開く」分離ボタン・「このフォルダにエンジンあり」バッジすべて実機表示確認

## 完了した課題

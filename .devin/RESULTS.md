# RESULTS — 修正課題の引き継ぎ

最終更新: 2026-12-25 / 更新者: Devin CLI(ui.config 検証中。残り: ui.config 検証/QGIS 保存ダイアログ/リリース 7.4.5)

## 未完了の課題

- [ ] QGIS 起動時に「プロジェクトを保存」ダイアログが毎回出る【ユーザー報告】
  - 状況: 調査中
  - メモ: 起動直後にレイヤツリー(DEM/Re:Earth Terrain 等)が見える状態で保存確認が出る = 起動時復元後にプロジェクトが dirty 化+開き直し動作の兆候。geo_driver REST は 127.0.0.1:60255(pid 28816, token は ~/.qgis-live/28816-geo_driver.json)だが pyeval は非同期 submit 型で結果取得方法が未確立(/api/pyeval/submit-1 は not found)。qgis-session.mjs 等の harness スクリプト経由が正しい経路かも

- [ ] リリース 7.4.5(canvas-server タイトルバー版+凡例修正+ui.config 拡張+ランチャー改修の配布反映)
  - 状況: 未着手・上記課題群の完了後に実施
  - メモ: 手順は確立済み(前回7.4.4実績): kasugai_canvas bump+build+push → CDN stable/unstable 同期(push 競合時は pull --rebase) → geo_webview 5.4.2 セキュリティスキャン+ZIP ビルド → kasugai_qgis --sync-plugins+full-update+tag+publish。geo_webview ZIP は plugins.qgis.org アップロード判断が必要(前回 5.4.1 もユーザー判断待ちで留保中)

## 完了した課題

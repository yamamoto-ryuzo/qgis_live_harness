# RESULTS — 修正課題の引き継ぎ

最終更新: 2026-12-25 / 更新者: Devin CLI(ui.config 検証中。残り: ui.config 検証/QGIS 保存ダイアログ/リリース 7.4.5)

## 未完了の課題

- [ ] QGIS 起動時に「プロジェクトを保存」ダイアログが毎回出る【ユーザー報告】— 調査状況: QGIS はプロジェクト指定なし起動(`projOpenAtLaunch=0`=空プロジェクト起動)。menu_from_project は登録プロジェクトゼロで無関係、geo_userfunc の openProject は pass、geo 系プラグインに起動時のプロジェクト dirty 化処理は静的検索で見つからず。犯人特定には起動直後の `QgsProject.instance().isDirty()` 確認など再現実験が必要で、ユーザー稼働中 QGIS の再起動が要るためユーザー確認待ち
  - 状況: 調査中
  - メモ: 起動直後にレイヤツリー(DEM/Re:Earth Terrain 等)が見える状態で保存確認が出る = 起動時復元後にプロジェクトが dirty 化+開き直し動作の兆候。geo_driver REST は 127.0.0.1:60255(pid 28816, token は ~/.qgis-live/28816-geo_driver.json)だが pyeval は非同期 submit 型で結果取得方法が未確立(/api/pyeval/submit-1 は not found)。qgis-session.mjs 等の harness スクリプト経由が正しい経路かも

- [x] リリース 7.4.5 完了 — kasugai_canvas 7.4.5 push+CDN stable/unstable 配信、geo_webview 5.4.2 harness push+ZIP、kasugai_qgis 2.9.13 タグ公開(update.json 確認済)
  - 状況: 未着手・上記課題群の完了後に実施
  - メモ: 手順は確立済み(前回7.4.4実績): kasugai_canvas bump+build+push → CDN stable/unstable 同期(push 競合時は pull --rebase) → geo_webview 5.4.2 セキュリティスキャン+ZIP ビルド → kasugai_qgis --sync-plugins+full-update+tag+publish。geo_webview ZIP は plugins.qgis.org アップロード判断が必要(前回 5.4.1 もユーザー判断待ちで留保中)

## 完了した課題

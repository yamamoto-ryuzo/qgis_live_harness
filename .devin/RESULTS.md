# RESULTS — 修正課題の引き継ぎ

最終更新: 2026-12-21 23:53 +0900 / 更新者: geo_webview qgis-native verify-completion セッション

## 未完了の課題

なし

## 監査対象のユーザー指示一覧（全件完了）

1. `file:` 等の追加を機に、データを `canvas_data/` へ集約しない「本当の完全ネイティブ（QGIS参照）」エクスポートを追加する — 完了。geo_webview `vector_format='qgis'` と Canvas `/api/local-file` 解決を実装
2. アドレスは相対アドレスとする — 完了。同一ドライブは深さ制限なしの相対パス、別ドライブ等のみ `file:` URL
3. qgis-native 時はエクスポートフォルダ表示もプロジェクトファイルの位置を示す — 完了。live QGIS で `C:\kasugai\kasugai_qgis\ProjectFiles` を確認
4. qgis-native を一番上にし、他形式名も機能が分かる名前へ見直す — 完了。live QGIS combo は `qgis-native` / `native` / `recommended` / `geojson` の順
5. 保存先フォルダが適切に設定できているか確認する — 完了。手動保存先は未設定で、Format=native の表示は Canvas 既定 `C:/kasugai/kasugai_canvas\QGIS_projects\ProjectFile`
6. その他の場合は Canvas のデフォルトにする — 完了。`link_files` 既定を False へ変更し、native/recommended/geojson は Canvas 既定、qgis-native のみプロジェクト隣、明示 `link_files=True` は後方互換で従来動作
7. コミット、プッシュして — 完了。`qgis_live_harness` `d14e0386` を `origin/master`、`kasugai_canvas` `d674b7f3` を `origin/main` へ push 済み。本 RESULTS 監査更新も別途 commit/push する
8. 停止前に verify-completion による完了確認を実行する — 完了。このファイルへ列挙し、実ファイル・live QGIS・テスト結果・git 状態を照合

## 検証証跡（監査時点）

- `python -m pytest tests/unit -q`: 254 passed
- `python -m pytest tests/unit/test_kasugai_linking.py -q`: 9 passed
- `node web/verify/results/probe-rec-formats.mjs`: 38/38 PASS（`A.localfile.project-relative` を含む）
- `python scripts/i18n_tool.py check geo_webview`: OK (382 sources)
- flake8（geo_webview 設定）: PASS
- pre-commit: qgis_live_harness / kasugai_canvas とも PASS（detect-private-key・detect-secrets・bandit/cargo audit）
- live QGIS ホットリロード後: native/recommended/geojson = `C:/kasugai/kasugai_canvas\QGIS_projects\ProjectFile`、qgis-native = `C:\kasugai\kasugai_qgis\ProjectFiles`、panel 表示も native 選択中に Canvas 既定パス
- HTML parse / cargo metadata --locked / git diff --check: PASS
- git push 後のブランチ状態: `qgis_live_harness master...origin/master`、`kasugai_canvas main...origin/main`（Canvas の untracked `test-results/import_pipeline*` は検証生成物のためコミット対象外）

## 完了した課題

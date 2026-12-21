# RESULTS — 修正課題の引き継ぎ

最終更新: 2026-12-22 00:12 +0900 / 更新者: geo_webview qgis-native + Canvas 7.4.0 release verify-completion セッション

## 未完了の課題

なし

## 監査対象のユーザー指示一覧（全件完了）

1. `file:` 等の追加を機に、データを `canvas_data/` へ集約しない「本当の完全ネイティブ（QGIS参照）」エクスポートを追加する — 完了。geo_webview `vector_format='qgis'` と Canvas `/api/local-file` 解決を実装
2. アドレスは相対アドレスとする — 完了。同一ドライブは深さ制限なしの相対パス、別ドライブ等のみ `file:` URL
3. qgis-native 時はエクスポートフォルダ表示もプロジェクトファイルの位置を示す — 完了。live QGIS で `C:/kasugai/kasugai_qgis/ProjectFiles` を確認
4. qgis-native を一番上にし、他形式名も機能が分かる名前へ見直す — 完了。live QGIS combo は `qgis-native` / `native` / `recommended` / `geojson` の順
5. 保存先フォルダが適切に設定できているか確認する — 完了。手動保存先は未設定で、Format=native の表示は Canvas 既定 `C:/kasugai/kasugai_canvas/QGIS_projects/ProjectFile`
6. その他の場合は Canvas のデフォルトにする — 完了。`link_files` 既定を False へ変更し、native/recommended/geojson は Canvas 既定、qgis-native のみプロジェクト隣、明示 `link_files=True` は後方互換で従来動作
7. コミット、プッシュして — 完了。`qgis_live_harness` `d14e0386` を `origin/master`、`kasugai_canvas` `d674b7f3` を `origin/main` へ push 済み
8. 停止前に verify-completion による完了確認を実行する — 完了。`e41aef09` として RESULTS 監査更新を `origin/master` へ push 済み
9. リリースビルドして — 完了。KASUGAI Canvas 7.4.0 を `python run.py -B` で release build し、`84361720` を `origin/main` へ push 済み
10. CDN publish もして — 完了。`kasugai-canvas-web` unstable `9ad916a` / stable `acc7471` を push し、GitHub Pages 配信が両チャンネル 7.4.0 であることを確認
11. 停止前に verify-completion による完了確認を再実行する — 完了。`50be69fa` として RESULTS 監査更新を `origin/master` へ push 済み
12. 検証生成は削除 — 完了。`kasugai_canvas/test-results/import_pipeline/` と `test-results/import_pipeline_min/` を削除し、両方とも存在しないことを確認
13. 停止前に verify-completion による完了確認を再実行する — 完了。本ファイルと `kasugai_canvas/.devin/RESULTS.md` へ列挙し、実ファイル・テスト・配信結果・git 状態を照合

## 検証証跡（最終監査時点）

### qgis-native 実装

- `python -m pytest tests/unit -q`: 254 passed（実装時）
- `python -m pytest tests/unit/test_kasugai_linking.py -q`: 最終監査で再実行し 9 passed
- `node web/verify/results/probe-rec-formats.mjs`: 38/38 PASS（`A.localfile.project-relative` を含む。実装時）
- `python scripts/i18n_tool.py check geo_webview`: 最終監査で再実行し OK (382 sources)
- flake8（geo_webview 設定）: PASS（実装時）
- live QGIS ホットリロード後: native/recommended/geojson = `C:/kasugai/kasugai_canvas/QGIS_projects/ProjectFile`、qgis-native = `C:/kasugai/kasugai_qgis/ProjectFiles`
- geo_webview `metadata.txt` = 5.3.0、Canvas `server/Cargo.toml` = 7.4.0

### Canvas 7.4.0 リリース

- `python run.py -B`: 成功。cargo release build、bridge-hub 配布物、NSIS installer、配布 ZIP を生成
- ESET ecls ローカル AV スキャン: 検出なし
- `download/latest.json`: version 7.4.0 / pub_date 2026-12-22 / URL `...kasugai_canvas.zip?v=7.4.0`
- 配布物確認: `download/kasugai_canvas.zip` 51,367,278 bytes、`kasugai_canvas_setup.exe` 39,854,443 bytes、`kasugai_canvas_setup.zip` 38,811,188 bytes。ZIP entries 1718、EXE同梱、`shared/kasc.js` 同梱、ZIP内 `kasc.js` に `registerExternalProjectEntries` / `resolveExternalLocalFileUrl` あり
- GitHub raw `download/latest.json`: 7.4.0 を確認
- Canvas git: HEAD/remote とも `84361720f5f07aefa76e2a1d5d6ab32212ee2052`（`release: 7.4.0 — qgis-native project-relative references`）

### CDN publish

- `kasugai-canvas-web` git: HEAD/remote とも `3adf86659128d1b4aa708190d622e966d7533e32`
- unstable: commit `9ad916a`、Pages `version.json` = 7.4.0、`shared/kasc.js` に qgis-native resolver あり
- stable: commit `acc7471`、Pages `version.json` = 7.4.0、`shared/kasc.js` に qgis-native resolver あり

### 検証生成物削除

- 削除対象: `kasugai_canvas/test-results/import_pipeline/`・`kasugai_canvas/test-results/import_pipeline_min/`
- 最終確認: 両パスとも存在しない。`git status --short --branch` は `## main...origin/main` のみで untracked/modified なし

### git / 台帳状態

- `qgis_live_harness`: 本 RESULTS 更新を commit/push し、`master...origin/master` 同期を確認
- `kasugai_canvas`: `main...origin/main` 同期。`test-results/import_pipeline/`・`test-results/import_pipeline_min/` は削除済みで、untracked/modified なしのクリーンな状態
- `kasugai-canvas-web`: `main...origin/main` 同期、working tree clean
- `kasugai_canvas/.devin/RESULTS.md` の unchecked `- [ ]` = 0 件
- todo: 全件 completed。pending/in_progress なし

## 完了した課題

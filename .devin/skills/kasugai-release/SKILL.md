---
name: kasugai-release
description: KASUGAI エコシステム(kasugai_canvas / geo_webview / kasugai_qgis / CDN)のバージョンアップ・リリース・公開手順。Canvas リリースビルド、CDN 同期、geo_webview の plugins.qgis.org トークンアップロードと承認フロー、kasugai_qgis プロファイル同梱更新を1連の手順として実行する
---

# KASUGAI エコシステム リリース手順

プラグイン/Canvas の修正を「バージョンアップして公開」まで完了させる手順。
対象リポジトリ: `C:\devin\kasugai_canvas`、`C:\devin\qgis_live_harness`、
`C:\devin\kasugai_qgis`、`C:\devin\kasugai-canvas-web`。

## 1. kasugai_canvas リリース (X.Y.Z)

1. `server/Cargo.toml` を次のリリース番号へ（`Cargo.lock` も同期。latest.json より大きい番号必須）
2. `CHANGELOG.md` に `## [X.Y.Z] - YYYY-MM-DD` を追記（リリースに含まれる全コミットを対象にすること — 前回リリース以降の `git log` を確認し、自分の修正以外の同梱変更も忘れず書く）
3. `python run.py -B` — 以下を自動実行: ドキュメントバッジ/README/nav.js/nsis 同期、 cargo release ビルド、EXE/ZIP バージョン検証、bridge-hub 再生成、`download/kasugai_canvas.zip` + インストーラー作成、`latest.json` 更新
   - **latest.json と ZIP は必ず同一コミット**（無限ループ事故防止。手編集禁止）
   - ビルドは `kasugai_canvas.exe` を全終了する（dev サーバ 8520 も落ちる）
4. コミット & `git push origin main`
5. 確認: `curl https://raw.githubusercontent.com/yamamoto-ryuzo/kasugai_canvas/main/download/latest.json` が新版を返すこと

## 2. CDN (kasugai-canvas-web) 同期

```sh
cd /c/devin/kasugai_canvas
python tools/publish_cdn.py --channel unstable --commit --push
python tools/publish_cdn.py --channel stable  --commit --push  # リリース版は stable も
```

- remote 競合時は `cd /c/devin/kasugai-canvas-web && git pull --rebase && git push` してから再実行
- 確認: `https://yamamoto-ryuzo.github.io/kasugai-canvas-web/<channel>/version.json` と
  修正した JS ファイルが Pages 配信されていること（反映に数分かかる）

## 3. geo_webview プラグインZIP + plugins.qgis.org アップロード

1. `qgis-plugin/geo_webview/metadata.txt` version 更新 + `CHANGELOG.md` 追記（修正=パッチ、新機能=マイナー）+ docs 更新。Harness master へコミット・push
2. **ZIPビルド直前に必ずセキュリティスキャン再実行**（`qgis-plugin/geo_webview` dir で）:
   - `python -m bandit -r . -lll` → rc=0（HIGH 0件）
   - `python -m flake8 .` → findings 0
   - detect-secrets は pre-commit hook で担保（コミット時 pass 確認）
   - ツールは `python -m` 形式で使う（PATH に直接は無い）
3. `python scripts/build-plugin-zip.py geo_webview` → `dist/geo_webview-<version>.zip`
4. **アップロード（トークン方式）**: ユーザーに `https://plugins.qgis.org/geo_webview/tokens/` で
   発行した Bearer トークンを入力してもらい:

   ```sh
   curl -X POST "https://plugins.qgis.org/plugins/api/geo_webview/version/add/" \
     -H "Authorization: Bearer <TOKEN>" \
     -F "package=@dist/geo_webview-<version>.zip"
   ```

   - **完了条件は HTTP 201 + `{"success":true,...}` の受理**。レスポンスから version/version_id と
     `validation_status` を記録して報告する。`validation_status="validating"` や `approved=false` は
     正常な非同期処理中の状態であり、アップロード成功を未完了扱いしない
   - **HTTP 201 受理後の plugins.qgis.org アップロード確認・`verify-completion` は不要**。
     この時点でアップロード課題を完了とし、専用 verify task/session を追加・維持しない。
     この例外はアップロード後の確認に限り、ZIP作成前の必須セキュリティ検査は省略しない
   - HTTP 201 受理後のセキュリティスキャン・承認状況の追跡はユーザー判断。セッションを開いたまま待機せず、
     自動再送・承認操作も行わない。必要なら結果メールまたはバージョンページを後から確認するよう案内する
   - **version JSON API (`/plugins/api/<pkg>/version/<ver>/json`) は実際には 404 を返す**。
     ユーザーがスキャン結果の確認を希望した場合は、ログインしたブラウザで
     `https://plugins.qgis.org/plugins/geo_webview/version/<ver>/` の Security Scan タブを確認する

## 4. 承認フロー（アップロード完了後・ユーザー判断）

- HTTP 201 でアップロードを受理した時点でリリース作業は完了し、アップロードの verify/completion-check は不要。
  以下はユーザーが希望した場合のみ追跡し、リリース課題を未完了のまま保持しない
- スキャン合格（Security Scan ✓・"All security checks passed!"）後も **Approved=no** のままの場合がある
- 承認エンドポイント `POST /plugins/<pkg>/version/<ver>/approve/` は存在するが、
  **plugin owner には権限がない**（"You do not have approval rights for this plugin"）。
  スタッフ/承認者のレビュー待ちで、作者・自動化では承認できない。承認待ちはリリース作業のブロッカーにしない
- 承認後も XML 反映に最大15分程度の遅延あり
- ユーザーのブラウザでの確認手順: Devin browser_tab で開き、ユーザーにログインしてもらい
  Versions タブで緑✓になるのを確認する
- **Qt6 Check ✗ は非ブロッキング**（Qt6 列挙型スタイルの指摘。例: `Enum error, add 'Type' before 'NoGeometry'`）。公開は妨げないが次バージョンで直すと ✓ になる

## 5. kasugai_qgis プロファイル同梱更新

geo_webview 等のバンドルプラグインを更新した場合:

```sh
cd /c/devin/kasugai_qgis
python run.py --sync-plugins   # harness qgis-plugin/ → download/profiles へミラー
# CHANGELOG.md に ## [X.Y.Z] 追記（full update である旨を書く）
python run.py --bump X.Y.Z --full-update   # download/profiles 変更時は --full-update 必須
# コミット後:
python run.py --tag   # tag 作成 + push + Pages デプロイ + update.json 確認まで自動
```

- `--full-update` で update.json が `full=true` になり既存インストールは全体インストーラーを取得
- 完了条件: `https://yamamoto-ryuzo.github.io/kasugai_qgis/update.json` が新版を返すこと
  （run.py --tag が確認まで待つ）

## Qt6 Check ローカル事前検証(アップロード前に推奨)

plugins.qgis.org の Qt6 Check は QGIS 本体リポジトリの `scripts/pyqt5_to_pyqt6/pyqt5_to_pyqt6.py`
を dry-run で実行している。**アップロード前にローカルで同一チェックを実行できる**:

```sh
# セットアップ(初回のみ): tokenize_rt を QGIS python に入れる
#   "C:\Program Files\QGIS 4.4.0\bin\python-qgis.bat" -m pip install --user tokenize_rt
# C:\devin\pyqt5_to_pyqt6.py(スクリプト本体)と C:\devin\runqt6check.bat は設置済み
cmd //c "C:\devin\runqt6check.bat C:\devin\qgis_live_harness\qgis-plugin\<plugin_id>"
```

- 出力が `Start Logs` のみなら 0 件合格。`Enum error, add 'X' before 'Y'` が出たら指摘箇所
- 列挙型スコープ形式は QGIS 3.28+ と QGIS4 両対応。Qt5 形式への try/except フォールバックは
  except 側が検出されるため残さないこと
- `SyntaxWarning: invalid escape sequence` や compiled resources(resources_rc)の
  WARNING も検出される(Qt6 では非対応。アイコン等はファイルパス直読みへ)
- チェッカーは enum を実際に eval するため、0 件合格 = 実 QGIS で解決可能なことの証明にもなる

## 注意点

- 3リポジトリ(kasugai_canvas / qgis_live_harness / kasugai_qgis) + CDN repo はそれぞれ個別にコミット&push
- kasugai_canvas リリース後、dev 版 exe は latest より古くなるため、開発を続ける場合は
  Cargo.toml を次番号へ上げて `cargo build` し直すか自動更新をオフにする
- plugins.qgis.org の Edit ページ(`/version/<ver>/update/`)は Error 500 になることがある（サイト側の既知の不安定。承認には無関係）

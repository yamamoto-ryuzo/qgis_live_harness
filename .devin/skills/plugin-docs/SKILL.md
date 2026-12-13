---
name: plugin-docs
description: QGIS Live Harness 全プラグイン統一の docs ナビ構成の正本スキル。qgis-plugin/<id>/docs/ はすべて「概要 → ツールバー → タブ別機能 → 資料」の統一セクション構成・アコーディオンナビ・KASUGAI Canvas 準拠スタイルで作り、nav.js/style.css は build-plugin-docs.py が自動生成する。プラグイン docs を新規作成・追加・編集するときは必ずこの統一構成に従う
---

# プラグインドキュメント統一ナビ構成

対象: `C:\devin\qgis_live_harness\qgis-plugin\<id>\docs\` **全プラグイン**と
生成スクリプト `scripts/build-plugin-docs.py`（`npm run docs`）。

このスキルは「特定プラグインの docs をいじるときの手順」ではなく、
**全プラグインの docs が従う統一ナビ構成の標準**である。
新規プラグインの docs 作成・既存 docs の拡充・ナビ周りの変更はすべてここに従う。

## 統一セクション構成（標準）

全プラグインの docs は左ナビが以下のセクション順になるように作る。
該当機能が無いプラグインはそのセクションを省略してよいが、
順序と命名は統一する:

1. **概要** — `index.html`（概要）・`spec.html`（仕様書）・`getting-started.html`（導入ガイド）・`architecture.html`（連携構成図）。
   小さいプラグインは index + spec だけから始めてよい
2. **ツールバー** — プラグインがツールバーボタンを持つ場合。
   `docs/toolbar/` に**ボタン1つにつき1ページ**（`1-○○ボタン.html`・`2-○○ボタン.html` の連番）。
   geo_webview の `toolbar/1-LiveViewボタン.html`・`toolbar/2-MainViewボタン.html` が雛形
3. **タブ別機能** — パネルのタブ（または主要機能）ごとに `docs/use/N-M-○○タブ.html`。
   「使い方」節の h3 が機能ごとの子リンクになる。
   タブを持たないプラグインも、機能が複数あれば `use/` に機能別ページを切る
4. **資料** — `license.html` 等

セクション定義の正本は `scripts/build-plugin-docs.py` の `NAV_SECTIONS`。
**プラグインごとに登録が必要**（未登録プラグインはセクション無しの
フラットなページ列挙にフォールバックする）。
新規プラグインを作ったら `NAV_SECTIONS` にエントリを追加し、
上記構成でページを育てること。

## ページの書式（全ページ共通）

- `<h2 id="使い方">使い方</h2>` → `<h2>設定・ツール仕様</h2>` →
  `<h2 id="関連仕様">関連仕様</h2>` の流れを基本とする
- 「使い方」節内の `<h3 id="...">` はナビの子リンク（`N-M 機能名`）へ
  自動抽出される。機能ごとに h3 を切り、必ず id を付ける
- サブディレクトリページ（`use/`・`toolbar/` 等）は
  `<link rel="stylesheet" href="../style.css">`・`<script src="../nav.js" defer>`・
  `<script type="module" src="../assets/site.js">` のように `../` 付きで
  アセットを参照する（トップレベルページは `../` 無し）
- ヘッダに `<span class="version-badge" data-plugin-version hidden></span>` を入れると
  バージョンバッジが自動表示される

## 画像の書式とライトボックス（標準）

- **スクリーンショット等の大きな画像は必ず `<figure>` + `<figcaption>` で掲載する**。
  `figure > img` は style.css で自動的に中央寄せ（`display:block; margin:auto`）になるため、
  **img のインライン style に `margin` を書いてはいけない**（中央寄せが潰れる）
- **クリック拡大ライトボックスは全プラグイン docs に標準搭載**（nav.js に同梱・自動生成）。
  以下の画像が自動対象になるため、ページ側で個別実装は不要:
  - `<figure>` 内のすべての `<img>`
  - 表示幅 200px 以上の `<img>`（figure 外でも）
  - 逆に小さなインラインアイコン（32px のツールバーアイコン等）は対象外
- ライトボックスの操作: クリックで全画面拡大（フィット表示）、
  **ホイールでカーソル中心ズーム・ドラッグでパン・ダブルクリックで倍率切替**、
  右上ボタン（＋/−/1:1/✕）・ESC・背景クリックで閉じる
- 実装は `build-plugin-docs.py` 内の `_LIGHTBOX_JS`（nav.js 生成時に同梱）と
  `scripts/plugin_docs/style.css`（`.kg-lb-*` クラス）が正本。
  変更する場合はこの2箇所を直し `npm run docs` で全プラグインへ同期する

## 基本原則（固定）

- **プラグイン付属ドキュメントの正本は `qgis-plugin/<id>/docs/`**。
  ルート `docs/`（GitHub Pages）にはプラグイン文書を置かない
- ドキュメントは**日本語 HTML**（KASUGAI Canvas 準拠スタイル）。
  英語版サイトは作らない
- **`style.css` と `nav.js` は生成物。手編集禁止**。
  `python scripts/build-plugin-docs.py`（= `npm run docs`）で常に再生成・同期する
  - `style.css` のマスタは `scripts/plugin_docs/style.css`
  - `nav.js` は各プラグインのページ構成から自動生成される

## ナビ生成の仕組み（build-plugin-docs.py）

### pages 指定の種類

- `"use_tabs"` / `"<subdir>_tabs"`（例: `"toolbar_tabs"`）:
  `docs/<subdir>/*.html` をファイル名順に項目化し、各項目の子リンクを
  「使い方」節の h3 から `N-M <機能名>` として自動列挙する
- `"spec_tabs"`: spec.html のタブ別節（h2 が `N. `）を項目化
- `[ファイル名, ...]`: トップレベルページを列挙。子リンクは各ページの h2 id から自動抽出

### ページ・セクションの追加手順

1. ページを上記書式で作成する
   （サブディレクトリに置く場合は `../` 付きアセット参照で書く）
2. 既存の `"<subdir>_tabs"` ディレクトリへのファイル追加なら **NAV_SECTIONS 変更不要**。
   ファイル名順で自動的に並ぶ（`1-xxx.html`・`2-xxx.html` の連番プリフィックスで順序制御）。
   新しいセクション種別を足す場合だけ `NAV_SECTIONS[plugin_id]` に追加する
3. `python scripts/build-plugin-docs.py` を実行して nav.js を再生成する
4. 生成された `docs/nav.js` にセクション・項目・子リンクが出ていることを確認する

## アコーディオンナビ（表示方法の正本）

2026-12-13 導入。全プラグイン共通。ナビの子リンク（`.nav-sub`）は
**既定で折りたたみ**、アクティブな項目（または子リンクがアクティブな項目）
だけが展開される。

### 仕組み

- nav.js 生成ロジック（`write_docs_nav`）が項目ごとに
  `pActive = isActive(p.href)` と子リンクの active を判定し、
  どちらかが真なら `<li class="open">` を付ける
- style.css マスタ側で `#site-nav .nav-sub { display: none }`、
  `#site-nav li.open > .nav-sub { display: block }`
- `isActive()` は `#` を含む href（ページ内アンカー）では真にならない。
  アンカー子リンクは親ページの active で展開される
- 子リンクが別ページ（例: features.html）の場合は、そのページを開いたときに
  子側の active で親項目が展開される

### 効果

- ユーザーが項目を押す → ページ遷移 → その項目が active になり子リンクが展開される
- 同時に開くのは1項目だけなのでナビ全体がコンパクトに保たれる

### 検証方法

```sh
cd /c/devin/qgis_live_harness
# 構文チェック
node --check qgis-plugin/<id>/docs/nav.js
# 描画ロジックのシミュレーション（active/open の出力確認）
node -e "
const fs=require('fs');
const src=fs.readFileSync('qgis-plugin/geo_webview/docs/nav.js','utf8');
function mkEl(){return {innerHTML:'',id:'',className:'',type:'',scrollTop:0,
  setAttribute(){},textContent:'',addEventListener(){},closest:()=>null};}
const nav=mkEl();
global.document={
  currentScript:{src:'http://x/docs/nav.js'},
  createElement:(t)=>t==='aside'?nav:mkEl(),
  body:{prepend(){},classList:{add(){},remove(){},toggle(){}}},
};
global.sessionStorage={getItem:()=>null,setItem(){}};
global.location={pathname:'/docs/toolbar/2-MainView%E3%83%9C%E3%82%BF%E3%83%B3.html'};
eval(src);
console.log('open:',(nav.innerHTML.match(/<li class=\"open\">/g)||[]).length);
"
```

- open 件数が 1 で、期待する項目名が `<li class="open">` に出ることを確認する
- HTML ページ側は python の html.parser で unclosed/mismatch が無いことを確認する

## 変更時の記録ルール

- nav.js 生成ロジック・style.css マスタ・build-plugin-docs.py の変更は
  **Harness 基盤の変更**なので**ルート CHANGELOG.md（Unreleased）**へ記録する
- プラグインの docs ページ本文の追加・変更は**そのプラグインの CHANGELOG.md**へ
  新バージョンエントリとして記録し、`metadata.txt` の version を同期して上げる
- 再生成で他プラグインの nav.js/style.css もまとめて変わるのは正常
  （全プラグイン同一アセット運用のため）。個別プラグインの CHANGELOG には書かない

## よくある失敗

- **`sec["pages"]` はリストの場合がある** — 文字列操作・in 判定の前に
  `isinstance(sec["pages"], str)` でガードすること
- **子リンクが出ない** — `<h2 id="使い方">` の id が正確に `使い方` でないと
  h3 抽出の対象範囲が取れない。h3 には必ず `id` を付ける
- **再生成せずに nav.js を手編集** — 次回の `npm run docs` で消える。必ず
  build-plugin-docs.py 側を直して再生成する
- **NAV_SECTIONS 未登録のプラグイン** — セクション無しのフラット列挙になる。
  統一構成にするには登録が必要（現状 geo_webview のみ登録済み。
  他プラグインの docs を育てるときは同じ構成で登録を追加する）

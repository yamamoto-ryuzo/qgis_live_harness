---
name: plugin-docs
description: QGIS Live Harness のプラグイン付属ドキュメント（qgis-plugin/<id>/docs/）の表示方法・ナビ生成の正本スキル。KASUGAI Canvas 準拠スタイル・アコーディオンナビ・use/toolbar サブディレクトリ構成・build-plugin-docs.py による nav.js/style.css 自動生成の仕組みと、ページ追加・セクション追加・検証の手順。プラグイン docs の追加・変更・ナビ構成変更はこのスキルに従う
---

# プラグインドキュメント表示システム

対象: `C:\devin\qgis_live_harness\qgis-plugin\<id>\docs\` 全般と
生成スクリプト `scripts/build-plugin-docs.py`（`npm run docs`）。

## 基本原則（固定）

- **プラグイン付属ドキュメントの正本は `qgis-plugin/<id>/docs/`**。
  ルート `docs/`（GitHub Pages）にはプラグイン文書を置かない
- ドキュメントは**日本語 HTML**（KASUGAI Canvas 準拠スタイル）。
  英語版サイトは作らない
- **`style.css` と `nav.js` は生成物。手編集禁止**。
  `python scripts/build-plugin-docs.py`（= `npm run docs`）で常に再生成・同期する
  - `style.css` のマスタは `scripts/plugin_docs/style.css`
  - `nav.js` は各プラグインのページ構成から自動生成される

## ページ構成の規約

- 各ページは `<h2 id="使い方">使い方</h2>` → `<h2>設定・ツール仕様</h2>` →
  `<h2 id="関連仕様">関連仕様</h2>` の流れを基本とする
- 「使い方」節内の `<h3 id="...">` はナビの子リンク（`N-M 機能名`）へ
  自動抽出される。機能ごとに h3 を切ること
- サブディレクトリページ（`use/`・`toolbar/` 等）は `<link rel="stylesheet" href="../style.css">`、
  `<script src="../nav.js" defer>`、`<script type="module" src="../assets/site.js">` のように
  `../` 付きでアセットを参照する（トップレベルページは `../` 無し）
- ヘッダに `<span class="version-badge" data-plugin-version hidden></span>` を入れると
  バージョンバッジが自動表示される

## ナビの構成（build-plugin-docs.py）

`NAV_SECTIONS`（scripts/build-plugin-docs.py 冒頭）がプラグイン別の
セクション定義の正本。geo_webview の現在構成:

1. **概要** — index/spec/getting-started/architecture（固定ページ列挙）
2. **ツールバー** — `"toolbar_tabs"`（`docs/toolbar/*.html` をファイル名順に項目化）
3. **タブ別機能** — `"use_tabs"`（`docs/use/*.html` をファイル名順に項目化。
   `"extra"` で資料ページを子リンクとして追加できる）
4. **資料** — license.html

### pages 指定の種類

- `"use_tabs"` / `"<subdir>_tabs"`（例: `"toolbar_tabs"`）:
  `docs/<subdir>/*.html` をファイル名順に項目化し、各項目の子リンクを
  「使い方」節の h3 から `N-M <機能名>` として自動列挙する
- `"spec_tabs"`: spec.html のタブ別節（h2 が `N. `）を項目化
- `[ファイル名, ...]`: トップレベルページを列挙。子リンクは各ページの h2 id から自動抽出

### 新しいセクション/ページの追加手順

1. ページを `<h2 id="使い方">` 構造で作成する
   （サブディレクトリに置く場合は `mkdir docs/<subdir>` して `../` 付きアセット参照で書く）
2. `NAV_SECTIONS[plugin_id]` にセクションを追加するか、既存の
   `"<subdir>_tabs"` ディレクトリへファイルを置くだけでよいか判断する
   - **既存 `<subdir>_tabs` ディレクトリへのファイル追加は NAV_SECTIONS 変更不要**。
     ファイル名順で自動的に並ぶ（`1-xxx.html`・`2-xxx.html` の連番プリフィックスで順序制御）
3. `python scripts/build-plugin-docs.py` を実行して nav.js を再生成する
4. 生成された `docs/nav.js` にセクション・項目・子リンクが出ていることを確認する

## アコーディオンナビ（表示方法の正本）

2026-12-13 導入。ナビの子リンク（`.nav-sub`）は**既定で折りたたみ**、
アクティブな項目（または子リンクがアクティブな項目）だけが展開される。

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

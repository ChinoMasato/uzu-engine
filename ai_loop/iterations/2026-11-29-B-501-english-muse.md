# B-501 準備: 英語版ビルド（2026-11-29、Muse sub、agent/hikari-fixes-muse）

itch 公開（B-501）に向けた英語化。文字列は itch ページドラフト（`~/workspace/goals/ai-godot/files/shards-of-light-itch-page-draft.md`）の「Localization strings」表どおりで、独自の再訳はしていない。

## 実装方針（最小で確実な方法を選んだ理由）
- 新規 `lang.gd`（class_name HikariLang）に日英の文字列表を持ち、全ての表示文字列を `HikariLang.t(key)` 経由にした。日本語がデフォルトで、表の JP は現行コードの文字列そのまま（JP の挙動・文言は不変）。
- 英語の選択は2経路: (1) エクスポート feature `hikari_en`（WebEN プリセット）、(2) デスクトップ確認用のユーザー引数 `--uzu-lang-en`。どちらも `OS.has_feature` / `OS.get_cmdline_user_args` の判定だけで、汎用ローカライズ基盤（TranslationServer 等）は作らない — 対象文字列が表の約30件で完結し、将来の言語追加も表の追加で足りるため。
- タイトル画面の文言は title_ui.json/tscn が正本だが、title.gd が実行時に t() で上書きする（JP では同文）ので、1つのシーンで両言語に対応する。生成し直しは不要。
- タッチUIのプロンプト剥がしは両言語の接頭辞（"E： " / "E: "）に対応させた。

## 表と実装の差異（正直な記録）
- ヒント: 表の JP は「E / Space : はじめる」だが、現行ゲームの JP は「クリック・タップ・Eキー： はじめる」。JP は現行を維持し、EN は表どおり「E / Space: Start」を採用した（EN ではクリック／タップで開始できる旨が落ちる。表の更新はリード判断）。
- 表に無い文字列は英語モードでも日本語のまま: 読み込み表示（「読み込み中…」と地形ステップ名）、タッチUI の「決定」とタッチ用ヘルプ。タイトル→会話→取得の導線には出ない。

## 検証（実走、uzu-editor-current dd969a582、lavapipe）
- 英語モード（--uzu-lang-en）: タイトル（"Shards of Light" / "A U.ZU Engine sample game" / "E / Space: Start"、サブセットフォントで Latin 描画OK）、村長の会話（名前タグ "Village Elder"、本文・HUD・目標すべて英語）、欠片取得（shards=1 を機械確認）まで実走。SCRIPT ERROR なし。スクショ: `~/workspace/goals/ai-godot/files/shards-en-build/title-en.png` / `dialogue-en.png`。
- 日本語デフォルト: `verify_playthrough.py` 全 pass（2ラン、チェックポイント順序・juice/sfx・決定性OK）— 言語表経由でも JP は無回帰。
- Web 書き出し: WebEN プリセットで成功。一式は `~/workspace/goals/ai-godot/files/shards-en-build/web/`（index.html / wasm 31.7MB / pck 6.1MB）。pck 内に feature `hikari_en` の格納を確認（スクリプト文字列は圧縮バイトコードのため平文では出ない。JP 文字列も同様で整合）。

## 正直な限界
- テンプレートは ~/.local/share の 4.8.beta.custom_build.5e21d1358 用を、dd969a582 用ディレクトリに version.txt を合わせて複写して使った（同一 4.8 beta 世代）。書き出しは完了したが、**Web 実機（ブラウザ）での起動・英語表示の最終確認は未実施** — ブラウザ確認はリード／ローカル担当に残る。
- 英語モードの全行程（全 NPC・ランタン・クリア画面）の目視は未実施。会話は村長のみ撮影し、他は同一 t() 経路。

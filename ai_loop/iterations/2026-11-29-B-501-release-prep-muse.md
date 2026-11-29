# B-501 公開準備: hikari 修正ブランチの統合と英語版リリース素材（2026-11-29、Muse）

オーナー明示指示（「1〜3までやって」）による公開準備。対象ブランチ
`agent/hikari-fixes-muse`（新タイトル／木裏の欠片の光／英語版／UZUUI UI）。

## 手順1: 統合
- ブランチ側へ ai-native（上流 4.8 rc fast-forward＋U.ZU Game Engine 改名後）を
  マージ: コミット 3e76d505c14、**競合ゼロ**（ブランチ変更14ファイルと
  ai-native 側の ai_loop 変更11ファイルに重なりなし）。
- 統合後検証（uzu-editor-current バイナリ、lavapipe）:
  - JP: verify_playthrough.py 全 pass（2ラン、checkpoints 順序・shards=3・
    cleared=true・juice/sfx・開始ハッシュ決定性すべてOK、SCRIPT ERROR なし）
  - EN（--uzu-lang-en、capture3 ドライバ）: プロンプト表示 rect (535.5,587)、
    shards=3、cleared=true、SCRIPT ERROR 0件
- ai-native へ fast-forward 統合（ai-native = 3e76d505c14）。CLAIMS の
  B-1001 追補／B-501 準備×3 の4行を「統合済み」へ更新。

## 手順2: 英語版 Web ビルド（完了）
- 統合済みツリー（godot-merge ワークツリー）から WebEN プリセットで
  書き出し直し、itch 用 zip を作成:
  `goals/ai-godot/files/shards-release/shards-of-light-web-en.zip`
  （index.html が zip ルート、pck 内に hikari_en フィーチャーを確認）
- Windows 版も作成: WindowsEN プリセットを新規追加（コミット済み、
  hikari_en フィーチャー＋Windows プリセットと同条件）し、自家製
  Windows テンプレート（dd969a582 系）で書き出し:
  `shards-of-light-windows-en.zip`（hikari.exe 81MB + hikari.pck、
  pck 内に hikari_en を確認）。Windows 実機での起動確認は未実施。

## 手順3: 公開素材（完了、保存先 goals/ai-godot/files/shards-release/）
- cover.png: 630×500、タイトルアート（title/art.png）から中央クロップ、
  文字なし
- shot1-title.png: EN タイトル画面（Movie Maker 実走）。背景レリーフは
  lavapipe では全面ぼやけになる既知の環境現象（タイトル実装時の JP
  実走スクショと同質）で、鮮明なレリーフは実 GPU 確認待ち
- shot2-day.png / shot3-dusk.png / shot4-night.png / shot5-dialogue.png:
  EN 実走（ドライバ撮影 1280×720）。昼→夕（1/3）→ランタン点灯後の夜、
  新 UI の会話窓（Village Elder）を確認。SCRIPT ERROR 0件、
  shards=3 / cleared=true
- light-change.gif: Movie Maker 500フレーム（20fps）から生成、
  640×360・125フレーム・約10秒・4.5MB。欠片取得ごとの昼→夕→夜の
  光の遷移とランタン点灯まで（クリアパネル前で終了）

## 未確認
- 実 GPU での最終目視（火の粉・暗幕・深度／法線の効き）はローカル側に残る。
- Web 書き出しのブラウザ実走確認は未実施（従来どおり）。

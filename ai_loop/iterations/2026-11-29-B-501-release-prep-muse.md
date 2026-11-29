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

## 手順2: 英語版 Web ビルド
- 統合済みツリーから WebEN プリセット（hikari_en）で書き出し直し、
  itch 用 zip を作成（後段で追記）。

## 手順3: 公開素材
- 英語モード実走撮影（後段で追記）。

## 未確認
- 実 GPU での最終目視（火の粉・暗幕・深度／法線の効き）はローカル側に残る。
- Web 書き出しのブラウザ実走確認は未実施（従来どおり）。

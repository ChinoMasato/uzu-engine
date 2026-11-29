# 上流追随予行 第2回（2026-11-29、リード）

B-106 予行（2026-11-18）の再実施。オーナーの指示「最新の上流で予行をやり直す」で実施。

## 条件
- 統合先: ai-native 063551edec3（B-319 締め時点）
- 上流: godotengine/godot master 7c97c297793（2026-11-26 時点の tip を fetch）
- ブランチ: rehearsal/upstream-2026-11-29（ai-native には触らない）

## 結果
- **マージ競合: 0件**。436ファイル変更（+83,932 / −31,835）。
- version.py は理想的な解消: フォーク側の name = "U.ZU Engine" と website = https://u-zu.co.jp を保持したまま、status だけ beta → rc（上流側の進行）を取り込んだ。
- UZU 独自ファイル（scene/gui/uzu_*、ai_loop/ 一式）は無傷。競合マーカーなし。
- Python テスト（マージ後ツリー、ローカル）: 272件、失敗4件＝従来ベースライン（test_animation、worktree に bin/ が無いためのもの）、skipped 1。
- **CI（uzu_verify、run 46203280930）: success**。マージ後ツリーでエディタビルド＋エンジン全テスト＋self-test が通過。

## 判定
- 本番吸収の見通しは良好。B-106 時点から11日・自フォーク663コミットが進んでも競合ゼロだったのは、UZU の変更が新規ファイル中心で上流の変更面と重ならないため。
- 定期吸収の運用化（間隔の決定と本番 ai-native への吸収）はオーナー判断待ち。本記録は rehearsal ブランチ上にあり、ai-native 本体は未変更。

# B-2301 レジェンド視点レビュー（review）— 2026-12-03

## きっかけ
女娲（Nuwa）方式で蒸留したレジェンドゲームクリエイター15人の視点スキル（Muse 側 `~/workspace/custom-skills/`、正本はそちら）が、学生ゲーム全26チームの評価（3視点版→15視点版）で実証された。オーナーが「U.ZU Game Engine に組み込めますか？」→「そのまま実装まで進める」と指示し、B-2201（idea）と同じ型で組み込んだ。新規 Phase 23 として起票（B-2201 が単独の道具に新規 Phase 22 を立てた前例に倣った）。

## 実装
- `ai_loop/legend_review.py`（新規、標準ライブラリのみ）: 視点メタデータ15人分（軸＝設計／物語・感情／人と世界／作り方の4軸、「何を見る人か」はハブの表、ジャンル適性とキーワードは手順スキルの選択ガイドが正）。`select_perspectives`（ジャンル適性＋キーワードのスコア、軸分散で貪欲選択、2〜4件クランプ、明示指定優先・検証あり）、`assess_materials`（作品名と説明文が薄い対象は「判定不能（資料不足）」と不足分を返す）、`build_prompt`（選ばれた視点の SKILL.md だけを同梱した fixed 用プロンプト全文。免責＝本人の見解ではない旨、手順、出力テンプレートを含む）、`build_review`（uzu-game-review/1）、`make_prompt_request`（B-1327 fixed 要求、kind=game-review）。
- `ai_loop/legend_data/`（新規）: 正本スキル15本＋ハブ＋手順の計17フォルダをコピー同梱（712K）。正本はスキル側である旨と再コピーの同期方法をモジュール冒頭に明記。レビュー時に読むのは選択した視点分だけ（全15本は常時読まない）。
- `uzu.py review` コマンド: `--subject/--genre/--text/--source`（JSON か平文の資料ファイル）、`--perspectives`（明示指定）、`--count`、`--format json|prompt`、`--issue --request-id` でプロンプトをプロジェクトへ prompt request として発行、`--out` で書き出し。プロジェクト不要の道具として idea と同じ免除リストに入れた（--issue 時は PromptStore が project を要求する）。
- MCP `review_game` を追加。カタログ再生成: 346 → 349（cli 54／mcp 111／script 83）。

## 検証
- 単体テスト `tests/test_legend_review.py` 8件 pass: 15視点の同梱と4軸被覆・全 SKILL.md 読込、選択の決定性・軸分散・クランプ（2〜4）、明示指定と未知 id のエラー、資料不足の判定不能（prompt=None・不足分の明示）、ready 時の形とプロンプト含有マーカー（免責・出力テンプレート見出し・判定不能ルール）、プロンプトに選択視点のスキルだけが同梱されること、prompt_request 検証通過と資料不足時の発行拒否。
- CLI 実走: 見本の企画（「影の猫」アクション）で JSON 取得（選択＝宮崎英高／横尾太郎／野村哲也、プロンプト 16,647 字）、`--format prompt` の全文確認、資料不足ケースで verdict=insufficient を確認、`--issue` で実プロジェクト（/tmp/review-proj）に request-review-test-1.json が発行されることを確認。
- MCP 実走: JSON-RPC tools/call で review_game が ok:true・materials sufficient:true で同じ選択を返した。
- 全テスト: 405件（従来397＋新規8）。失敗4・skip 1 はいずれも既知ベースライン（test_animation の4件）で、本変更起因の失敗は0件。

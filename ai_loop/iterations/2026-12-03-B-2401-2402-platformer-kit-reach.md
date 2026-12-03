# B-2401／B-2402 2Dプラットフォーマー骨格キット＋到達性ゲート — 2026-12-03

## きっかけ
U.ZU Engine と素の Godot で同じ小さな2Dゲーム『ひかり集め』を作る比較実験（2026-12-03、実験レポート `~/workspace/exp-uzu-vs-godot-20261203/REPORT.md`、U.ZU 側ログ `~/workspace/exp-uzu-vs-godot-20261203/uzu/LOG.md`）で、差別化の欠落が2点に集約された: (1) ゲームの骨格（プレイヤー・収集・進行）の部品がカタログに無い（「2D platformer player」「collect」「character body」等の検索が0件）、(2) 検証の型はあるが自動で課されず、到達性の設計ミス検出が発動しない（素の Godot 側はジャンプ到達ミスを自作テストで3回検出）。オーナーの「次の一手に進んで」を受け、新規 Phase 24 として B-2401（骨格キット）と B-2402（到達性ゲート）を起票・実装した。

## 実装
- `ai_loop/kits/platformer2d/`（新規）: 再利用可能な GDScript 部品一式。`player.gd`（CharacterBody2D、物理キー読みの左右移動＋ジャンプ、落下時は開始位置へ復帰）、`collectible.gd`（Area2D、取得シグナル＋自己消滅、コード描画で素材不要）、`platformer_game.gd`（レベル仕様から足場・プレイヤー・収集物を構築し、HUD カウントとクリア判定＝全収集でクリアタイム表示＋Rでリトライ）。
- `ai_loop/platformer_kit.py`（新規、標準ライブラリのみ）: `scaffold`（部品を `<project>/platformer_kit/` へコピー、project.godot／main.tscn／platformer_level.json を用意し、最後に必ず `verify` を自動実行）、`verify`（部品の存在＋B-2402 ゲートの合否）、`selftest`（一時プロジェクトで scaffold→pass、実験実例の壊れたレベルへ差し替えて検出できることまで示す）。
- 物理数値の公開: `ai_loop/presets/game/platformer2d.json`（move_speed 240／jump_velocity -620／gravity 1200、到達高さ約160px・水平距離約248px を併記）。キット定数との一致はテストで固定。
- `ai_loop/reach_check.py`（新規、標準ライブラリのみ）: ジャンプ包絡（到達高さ v²/2g、上昇量ごとの滞空時間→水平距離）を計算し、足場グラフを幅優先探索して全足場・全収集物の到達可否を判定（uzu-reach-check/1）。仕様形式は `uzu-platformer-level/1`。
- 口: `uzu.py platformer-kit <project> [scaffold|verify|selftest]`、`uzu.py reach-check <project-or-spec>`、MCP `platformer_kit`／`reach_check` を追加（design-check と同じ配線型）。カタログ再生成: 349 → 356（cli 54→56／mcp 111→113／preset 7→8／script 83→85、command 78／class 16 は不変）。

## 設計判断（既存パターンへの寄せ方）
- 部品の置き場所: カタログの script 抽出は ai_loop 直下の *.py／*.gd のみが対象で、道具モジュール（game_idea.py 型）＋同梱データ（legend_data 型）の前例に倣い、発見の入口は `platformer_kit.py`（script／cli／mcp）とプリセットに集約し、GDScript 部品は `kits/platformer2d/` に同梱した。
- ゲートの組み込み先: 新しい常駐フックは作らず、キットの scaffold／verify の必須段として組み込んだ（「作ったら自動で走る」は scaffold の戻り値にゲート判定が必ず含まれる形で担保）。汎用プロジェクト向けの単独実行は reach-check コマンドが担う。
- 物理の符号: Godot 準拠（y は下向き、jump_velocity は負）で統一し、実験側プロジェクトの定数（-540／-620、gravity 1200）をそのままフィクスチャに使えるようにした。

## 検証
- 単体テスト新規17件（test_reach_check.py 9件＋test_platformer_kit.py 8件）: 実験実例フィクスチャ（gravity 1200 で jump -540→到達高さ121.5px、段差124px は FAIL で未到達の足場・収集物を名指し／-620→160.2px で PASS）、水平ギャップの FAIL／PASS、段の連鎖、浮いた収集物、scaffold の自動 verify、プリセットと定数の一意、selftest、カタログ発見性（0件だった3検索がヒット）、CLI 実走（scaffold→reach-check pass、壊れた仕様ファイルで exit 1・FAIL）。
- CLI 実走: カタログ検索「2D platformer player」5件／「collect」6件／「character body」4件（実験時はすべて0件）。
- MCP 実走: platformer_kit（scaffold）・reach_check ともに ok、verdict pass、max_jump_height 160.167 を確認。
- 全テスト: 428件（従来411＋新規17）・全件 OK・exit 0。新規失敗0（今回の環境では既知ベースラインの test_animation 失敗も再現せず）。

## 残り（正直な限界）
- キットで scaffold したプロジェクトのエンジン実走（headless 起動・実プレイ）は本イテレーションでは未実施。検証は Python 側の構造・到達性ゲートと単体テストまでで、GDScript 部品の実行時挙動は次の実利用（サンプル化）で確認する。

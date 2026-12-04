# B-2406 / B-2407 / B-2408 3Dプラットフォーマー骨格キット — 2026-12-04

## きっかけ
3D比較実験（`~/workspace/exp-3d-20261204/REPORT.md`、評価 `~/workspace/exp-3d-20261204/quality/EVALUATION.md`、plain 41点 vs uzu 35点）で分かった4点が根拠。(1) 3D には骨格部品が無く、移動・収集・クリア判定・カメラが全部手書きになった（カタログ検索「3d player collect」は0件）。(2) UZULook は 3D で本命として効いた（1コールで空・太陽・影・ポストが決まり、見た目と操作感の2項目で uzu が勝利）。(3) 実験作 uzu のクリアパネルが画面外にはみ出す実欠陥（パネル (952,564)・400×140、ビューポート 1152×648）があったのに、制作側の検証は配置を見ていなかった（2D のテレポート検証と同じ「検証の浅さ」の再発）。(4) 3D の到達マージン管理は作り手の手移植だった。2D キット（B-2401〜2405）の 3D 版として B-2406（キット本体）／B-2407（3D到達性）／B-2408（UI配置検証）を起票した。

## 組み込んだ内容
### 部品（ai_loop/kits/platformer3d/、全て素の GDScript）
- `player3d.gd`: CharacterBody3D。WASD／矢印キーでカメラ非依存の平面移動＋Space ジャンプ、落下でスポーンへ復帰（fall_count を数える）。定数 SPEED 6.0／JUMP_VELOCITY 9.0／GRAVITY 22.0（3D は上向き正の慣習）。
- `collectible3d.gd`: 発光球（発光マテリアル＋OmniLight）＋上下動。浮遊は視覚子ノードだけを動かし、収集判定の球は不動（B-2405 の「演出は判定を動かさない」の 3D 版）。
- `camera_rig.gd`: OFFSET (0, 8.5, 10.5) から lerp 0.08 で追従し LOOK_HEIGHT 1.0 を注視する固定角リグ。
- `game3d.gd`: レベル仕様（platformer_level_3d.json、uzu-platformer-level-3d/1）から足場・プレイヤー・収集物・カメラ・UI を構築。プレイヤーは目つきカプセル（進行方向へ回頭）。HUD は 30px＋縁取り。クリア表示は全面 ColorRect＋全面中央 Label（B-2408）。
- `title3d.gd`: CenterContainer＋VBox のタイトル（二重開始ガードつき）。project.godot のメインシーンは title.tscn で、Enter／ボタンで main.tscn へ遷移。
- `playtest3d.gd`／`ui_probe3d.gd`: 検証ドライバ（下記）。

### UZULook の組み込み方と依存の判断
- 既定ルックは実験で効いた組み合わせ: name "golden_hour"、quality "standard"、atmosphere "golden_hour"、clouds true。レベル仕様の "look" 節とプリセット `presets/game/platformer3d.json` に公開し、Python 定数／プリセット／仕様／GDScript 既定値／エンジンヘッダ（scene/3d/look_preset_3d.h の列挙順）の一致をテストで固定した。
- **依存の判断**: キット部品は素の GDScript のまま保ち、UZULook への依存は game3d.gd の1か所に閉じ込めた。静的参照はせず、`ClassDB.class_exists("UZULook")` で判定して `ClassDB.class_call_static("UZULook", "apply_to_scene", ...)` で動的呼び出しする（この fork の ClassDB に class_call_static があることを doc/classes/ClassDB.xml で確認）。フォークでは UZULook の仕上げがそのまま適用され、素の Godot では同系の自前環境（ProceduralSkyMaterial の夕景＋暖色の太陽＋フィルミックトーンマップ）にフォールバックする。文字列リテラル以外で "UZULook" を名指しする部品は game3d.gd だけであることをテストで固定した。2D キットが UZUJuice を不採用にした理由（フォーク依存でキットの可搬性が崩れる）に対し、3D では UZULook が実験で実証された本命の価値であり、かつ依存を1か所の動的呼び出しに閉じ込めれば可搬性を保ったまま既定で効かせられる、というのが判断の分かれ目。
- 実測: 対象フォークバイナリで scaffold 直後のプロジェクトを走らせ、`look_applied = "uzu_look:golden_hour ({world_environment: added, sun: added, shadow_filter_quality: 2})"` を確認（フォールバックではない）。

### B-2407 3D到達性チェック（ai_loop/reach_check_3d.py）
- 2D の reach_check の考え方を 3D 仕様へ拡張。包絡: 到達高さ = v²/2g = 9²/(2×22) = 1.841m、平地到達 = 4.909m。足場は {x, z, w, d, top} の AABB として扱い、段差と AABB 間距離でジャンプ可否を判定して BFS。収集物は COLLECT_REACH = 2.0m（カプセル高＋収集半径の保守的な余裕、プリセットにも公開）で判定。
- 検証の追加: 仕様の "start" が開始足場の上に無い場合はエラーとした（validate_spec）。
- キットの verify に組み込み済み（scaffold で自動で走る）。段差 2.2m の到達不能フィクスチャで FAIL になることを selftest と単体テストで固定。

### B-2408 UI配置の検証
- verify に UI 配置段を追加。ui_probe3d.gd がゲーム自身の収集ハンドラでクリア状態にし、タイトル要素（TitleLabel／InfoLabel／StartButton）・HUD（HudLabel）・クリア表示（ClearPanel／ClearLabel）の実矩形を UIRECT 行で出力、Python 側の純関数 check_rects がビューポート内収まりを判定する。配置計測専用であり、クリア可能性の証明は実プレイ段の担当、とドライバに明記した。
- **headless では測れない**: headless ドライバのウィンドウは 64×64 等の退化したサイズになり矩形が無意味になる。そこで UI 段だけは Xvfb 上の実ディスプレイ（Compatibility 描画）で走らせる形にした（実験評価が撮影に使ったのと同じ経路）。DISPLAY も Xvfb も無い環境では "skipped" を明示して落とさない。
- 回帰フィクスチャ: 実験作の欠陥矩形（(952,564)・400×140／1152×648）は check_rects で FAIL（outside = ["ClearPanel"]）。キット既定レイアウトはプローブ実測で全要素 PASS（実測: ClearPanel (0,0,1152,648)、TitleLabel (357,194,438,82)、HudLabel (24,16,325,44) 等）。

### 実プレイ検証
- playtest3d.gd がタイトルで Enter 開始→+Z 端から落下して復帰確認→足場グラフ BFS の経路計画（到達性と同じ包絡で辺を張り、各足場の収集物を狙う）で全10個を実移動＋接触で収集→クリア表示→R でリトライ初期化確認、までを通す。入力は Input.parse_input_event の物理キー模擬のみ、座標書き込みは禁止（静的ガードをテストで固定）。ホップ目標が自分自身になるバグ（足場内包時に中心を狙うよう修正）を実装中に踏んで直した。

## 検証
- scaffold 新規プロジェクトで全段 pass を実測: 到達性 pass／headless 実走 pass／実プレイ pass／UI配置 pass（ビューポート 1152×648 実測）。
- スクリーンショット（Xvfb＋Compatibility、保存先 `~/workspace/exp-3d-20261204/quality/kit3d_{title,play,clear}.png`）を目視確認:
  - タイトル: 紺背景に金のタイトル、説明とスタートボタンが中央に収まる。
  - プレイ中: UZULook のゴールデンアワーが明確に効いている（暖色の空、低い太陽と長い影、霧、発光する収集物、目つきプレイヤー）。HUD「ひかり: 0 / 10 time: 1.5」が左上に読める。実験作 uzu の見た目と同系の仕上がりが、キットの既定だけで再現できた。
  - クリア: 全面の暗転パネルに金の「クリア！ タイム: 1.3 秒／R キーでリトライ」が中央に収まり読める。実験作のはみ出し欠陥は構造ごと解消。
- 発見可能性: カタログ検索「3d player collect」「3d platformer」「reachability 3d」でキット一式がヒットすることを実測（テストでも固定）。
- テスト: 新規 test_reach_check_3d.py 11件＋test_platformer_kit3d.py 14件、test_uzu_output_diet.py の期待値を実測で更新（"platformer collect" の生マッチ 6→11・グループ 3→6 は 3D キット一式が正当にヒットするため。畳み込み自体の性質は不変）。全テスト 491 件（従来466＋新規25）・全件 OK・新規失敗0（実走を含むため約16.5分かかる）。

## 途中で踏んだもの
- `Environment.TONE_MAP_FILMIC` は存在しない列挙名だった（正しくは TONE_MAPPER_FILMIC）。headless 実走段ではなく実プレイ／プローブ側で初めて出た。タイトルシーンしか走らない engine_run 段では main 側のスクリプトエラーが見えない、という段の射程の違いも確認した（実プレイ段が拾うのでゲート全体としては検出できる）。
- UI プローブの UIVIEWPORT 読み取りは起動直後だと 100×100（プロジェクトサイズへ変わる前）を拾う。タイトルシーンが入った後に読むよう直した。
- 到達性テストの最初のフィクスチャが誤っていた: 地面の真上 3.1m の収集物は「届かない足場の上」でもジャンプの頂点＋収集リーチ（1.84＋2.0 = 3.84m）で地面から取れてしまう。判定側が正しく、フィクスチャを地面の外へ移した。包絡の意味をテスト側が取り違えた例として記録する。
- B-2501 のフォールバックテスト（"parse script check"）が、新規 MCP 説明文に parse／script／check の3語が揃ったことで全マッチ扱いになり壊れた。説明文の言い回しを変えて（"fails when a script does not load or run cleanly"）フォールバック前提を復旧した。説明文は検索の対象そのもの、という B-2405 の教訓の再演。

## カタログ
- 再生成: 総数 356 → **363**（cli 56→58、mcp 113→115、preset 8→9、script 85→87、command 78・class 16 は不変）。新規は platformer-kit-3d／reach-check-3d（cli・mcp）、platformer_kit3d／reach_check_3d（script）、platformer3d（preset）の7件。

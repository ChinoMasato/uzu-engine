# B-2404 検証の実プレイ化とキットの見た目の最低限 — 2026-12-04

## きっかけ
完成品クオリティ評価（`~/workspace/exp-uzu-vs-godot-20261203/quality/EVALUATION.md`、2026-12-04）で2点が判明した。(1) 最初の実験作（U.ZU 手書き版『ひかり集め』）はジャンプ到達高さ約113〜117px に対し段差130px で物理的にクリア不可能（光4個が永久に取れない）だったのに、同梱 verify.gd がテレポート収集だったため PASS していた。キット版（uzu2）の verify.gd も同じテレポート方式で、キットの verify 自体には実プレイ確認が無かった。(2) キット版は見た目が3作品中最弱: 背景が既定グレーのまま、HUD が小さな英語表示、クリア文が足場に重なる位置。副次的発見として、uzu2 の開始位置は足場の真下で最初のジャンプが頭打ちになった。オーナー指示で Phase 24 の続きとして B-2404 を起票・修正した。B-2403 の記録で「自動プレイ検証はプロジェクト側の任意段」とした位置づけは、本件で verify の必須段へ改める。

## 修正1: 実プレイ検証（playtest）を verify に組み込む
- 新規ドライバ `ai_loop/kits/platformer2d/playtest.gd`（scaffold で `platformer_kit/playtest.gd` として配置）: SceneTree スクリプトとして main シーンを読み、`Input.parse_input_event` の物理キー模擬だけでキットプレイヤーを操作し、足場グラフ（到達性ゲートと同じ包絡計算）で経路計画して実際に登り、接触でのみ収集する。全収集→クリアで `PLAYTEST PASS`＋exit 0、失敗は `PLAYTEST FAIL: 理由`＋exit 1。**ドライバ内にプレイヤー座標の書き込みは一切無い**（静的ガードをテストに固定: `.global_position =`／`.position =` の代入パターンがあれば fail）。
- `platformer_kit.verify` に `playtest` 段を追加（到達性ゲート＝計算、engine_run＝起動確認、playtest＝実走の三段構え）。バイナリが無い環境では engine_run と同じ規約で `status: "skipped"`＋理由を明示し、ゲートは落とさない。
- ボット開発で踏んだ実地の落とし穴（いずれも実測で切り分け）:
  - 収集物の「ホーム足場」の選び方: 包絡式だけだと上にある足場（アイテムがその下にぶら下がる形）も候補になり誤誘導する → 「アイテムが上に浮く足場（rise >= 0）を優先し、同点なら水平距離が最小の足場」を正にした。
  - ジャンプの踏み切り位置: 「足場の縁で跳ぶ」は段差で側面に頭打ちし、「目標の縁−リード」は隙間ホップで自足場の外に出る → 到達包絡から「縁を高さ rise 以上で横切れる踏み切り窓 [d_rise, d_fall]」を自足場内と交差させて決める方式にした。
  - スポーン直後に隣の収集物を拾うため、対象リストはレベル仕様から作り、実ノードと位置で照合する（拾い済みは node=null で収集済み扱い）。
  - 解放済みインスタンスを型付き Node 変数へ代入するとそれ自体が SCRIPT ERROR になる → `is_instance_valid` を Variant のまま判定する。
- 実証（すべて実測）:
  - 既定レベル: scaffold の verify で到達性ゲート pass＋engine_run pass＋**playtest pass**（実プレイで5個全収集→クリア）。
  - 評価フィクスチャ（ジャンプ -520・重力1200・段差130px、キット側コピーの player 定数も -520 にretune）: 到達性ゲート fail に加え **playtest fail**（未収集を名指し）。selftest にも同フィクスチャを組み込み、`eval_playtest_status: "fail"` を確認。
  - バイナリ無し（find_engine_binary を None に差し替え）: playtest は skipped 明示で verify は pass のまま。

## 修正2: キットの見た目の最低限（platformer_game.gd）
- 背景: 既定グレーをやめ、縦グラデーション（GradientTexture2D）を CanvasLayer(-1) に敷く。色はレベル仕様の `"background" {top, bottom}` で差し替え可能にし、既定値 `#1b2a4a`→`#3f6d9e` を `platformer_kit.BACKGROUND` と `presets/game/platformer2d.json`（background_top／background_bottom）に公開して一致をテストで固定。
- HUD: カウンタを 28px・白・黒縁取り（outline 8）にし、左上の固定レイヤー表示を維持。
- クリア表示: 足場に重なる位置の小ラベルをやめ、全面の半透明パネル（ColorRect, alpha 0.55）＋中央配置 44px ラベルのオーバーレイにした。
- 開始位置: `_pick_start` を追加し、開始足場の中央から候補を広げて「頭上 200px 帯に他の足場が重ならない」位置を選ぶ（uzu2 の頭打ちの再発防止）。既定仕様の開始スポットに頭上障害が無いこともテストで固定。
- 目視確認: Xvfb＋対象フォークバイナリで scaffold 直後のプロジェクトを撮影（プレイ中／クリア）。背景グラデーション、28px HUD、中央オーバーレイのクリア表示を確認した。なおクリア撮影はレイアウト確認のため収集ハンドラを直接呼ぶ演出であり、実プレイのクリア自体は playtest の PASS が担保する（撮影時のカウント表示 6/5 はその演出の副作用で、実プレイでは収集物が消えるため到達しない）。

## 検証
- 回帰テスト新規6件（tests/test_platformer_kit.py の PlaytestVisualTest）＋既存 selftest テストへの playtest 断言追加、scaffold の配置ファイル一覧に playtest.gd を追加。全テスト 462 件（従来456＋新規6）・全件 OK・新規失敗0。
- カタログ: 再生成し総数 356 のまま不変（内訳も不変）。変化は cli／mcp "platformer-kit" と preset "platformer2d" の説明文3行のみ（実プレイ段と background_* の追記分。部品追加は entries を増やさない）。
- 注意: 実プレイ段が入った分、scaffold／verify の所要は伸びた（この VM で scaffold 一式 約9秒、評価フィクスチャの fail 検出まで 約24秒、キットテスト一式 約3.5分）。物理フレーム予算はドライバ側で上限を切ってある（全体 21600 フレーム／収集物ごと 5400 フレーム＋落下回数上限）。
- 教訓: MCP 説明文に足した "real-play check" の一語で、その説明が既存の "script parse" と合わさって B-2501 のカタログ検索フォールバックテスト（"parse script check" は全語一致しない前提）が壊れた。説明文は検索対象そのものなので、語の追加は検索挙動を変える。"real-play verification" への言い換えで解消し、該当テスト群の pass を再確認した。

## 残り
- playtest ボットはキット既定の物理と矩形足場のみを対象とする汎用プレイヤーではない（斜面・動く足場・一方通行床などは未対応）。対象外のレベルでは計算ゲートが主で、実プレイ段は fail ではなく詰まれば時間切れ fail として出る。
- 見た目は「最低限」の底上げに留まる（背景グラデーション＋表示の定位置化）。演出（収集ジュース等）は引き続き作り手側の領域。

# B-501 追補: 英語版 Web ビルドが開始後に灰色画面になる問題の修正（2026-11-29、Muse VM subagent）

- ブランチ: `agent/b-501-webfix-muse`（本記録と CLAIMS のみ。エンジン本体コードの変更なし）
- 症状: itch に上げた英語版 Web ビルド（ai-native 統合済みツリーから WebEN プリセットで書き出し）が、タイトル表示・開始入力までは正常だが、その後ずっと一面灰色で村が表示されない。デスクトップ実走（エディタバイナリ、lavapipe）では日英とも verify_playthrough 全 pass・SCRIPT ERROR 0 件。

## 原因（ローカル再現で確定）

- ローカル HTTP 配信＋VM 内 Chrome（CDP）で再現し、コンソールを採取:
  - 実行時バージョン表示: `U.ZU Engine v4.8.beta.custom_build.7427308a9`（2026-11-20 ビルド）
  - `SCRIPT ERROR: Parse Error: Static function "play_motion()" not found in base "GDScriptNativeClass"`（main.gd:814、`UZUUIJuice.play_motion`）
  - 同様に `UZUUI.make_label()` / `UZUUI.make_status_chip()` が無いというパースエラーが続き、`Failed to load script "res://main.gd" with error "Parse error"` → メインシーンのスクリプトが読み込めず灰色画面。
- 正体は **Web 書き出しテンプレートの世代不一致**。インストール済み Web テンプレート（`~/.local/share/godot/export_templates/4.8.beta/web_nothreads_release.zip`、2026-11-20 に 7427308a9 から再ビルドされたもの）が、UZUUI キット／UZUUIJuice の静的関数（B-13xx／B-1107 等で追加）より前の世代だった。ソース照合でも 7427308a9 には `make_status_chip` / `play_motion` が無く、dd969a582 には有ることを確認。
- タイトル画面が表示されたのは、title.gd が当該 API を使っていないため。レンダラ設定（web は gl_compatibility）は無関係だった。
- 教訓: 2026-11-20 のテンプレート再ビルド記録の申し送り（「UZU 系クラスを増やしたフェーズの後は Web テンプレートの再ビルドが必要」）どおりの再発。前回はクラス不在、今回は静的関数の不在という形で出た。

## 修正

- エディタバイナリ（uzu-editor-current = dd969a582、デスクトップ検証が pass している世代）と同コミット **dd969a582** から Web テンプレートを再ビルド:
  - worktree `~/workspace/godot-webtmpl-build`（dd969a582 detached）、ビルドロック（flock）内側で `scons platform=web target=template_release threads=no -j3`（Emscripten 6.0.12、所要 35分39秒）。生成物 `bin/godot.web.template_release.wasm32.nothreads.zip`（9,526,283 bytes、wasm 内蔵コミット dd969a582b8252… を確認）
  - 途中でランタイム再起動があり /tmp のログとプロセスを喪失したが、オブジェクトファイルが残っていたため再開して完走。
- テンプレート差し替え（旧版は .bak として保存）:
  - `~/.local/share/godot/export_templates/4.8.beta/web_nothreads_release.zip`（← 書き出しが実際に参照する場所。旧版は `.bak-20261129-7427308a9`）
  - `~/.local/share/godot/export_templates/4.8.beta.custom_build.dd969a582/web/godot.web.template_release.wasm32.nothreads.zip`（旧版は `.bak-7427308a9`）
  - 注意点: エディタの版表示は `4.8.beta.custom_build.dd969a582` だが、Web テンプレートの実参照先は `4.8.beta/` 側のファイルだった（差し替え前後で書き出し wasm の内蔵コミットが変わることで実証）。
- ai-native ツリー（本 worktree）から WebEN プリセットで再書き出し。index.wasm が新テンプレートの godot.wasm と一致（内蔵コミット dd969a582）。

## 検証（同一 Chrome、ローカル配信）

- タイトル（英語）→ Space/E で開始 → 村が表示され、英語 HUD（"Shards of Light 0/3"、目的文、操作ガイド）を確認。
- 移動: 矢印キーでプレイヤーが移動しカメラが追従（スクリーンショット間のランドマーク変位で定量確認）。
- NPC 会話（英語）: スミレに近づいて E で会話窓が開き、1行目 "It's dark in the shade of the trees, but if you look closely, something glitters there."、E 再押下で2行目 "Behind the big tree to the northwest, if you ask me. Suspicious, right?" へ送れた。
- コンソール: 修正版の全ランで SCRIPT ERROR・例外・ネットワーク失敗ゼロ。エンジン側の look report（Player／NPC 3名／欠片 3個の初期化）も正常出力。
- 検証スクリーンショット: `~/workspace/webverify/`（fixed1-*、r6-leg3.png / r6-leg4.png が会話の証跡）。
- 環境注記: VM の SwiftShader では描画が極端に遅く（1580×940 でスクショ1枚に約2分）、ウィンドウを 900×600 に落として検証した。実 GPU 環境でのフレームレートとは無関係。

## 成果物

- `~/workspace/goals/ai-godot/files/shards-release/shards-of-light-web-en.zip` を修正版に差し替え（index.html が zip ルート、12.6 MB）。旧（壊れた）zip は `~/workspace/shards-of-light-web-en.zip.broken-7427308a9` に退避。
- `~/workspace/goals/ai-godot/files/shards-release/light-change-small.gif` を新規作成: 元 4.47 MB → 2.81 MB（640×360 維持、10fps・96色パレット）。開始（昼 0/3）→夕（2/3）→夜・クリア表示までの光の遷移が読み取れることをフレーム抽出で確認。itch の 3MB 上限以下。

## 未確認・申し送り

- itch への再アップロード自体は未実施（本タスクの範囲外。差し替え用 zip は上記に用意済み）。
- `export-templates` ブランチ（B-804 の手順）のテンプレート差し替えと push はリード側の作業として残る。新テンプレート zip は `~/workspace/godot-webtmpl-build/bin/` にあり、本 VM のテンプレート置き場には差し替え済み。
- Windows 版 zip（shards-of-light-windows-en.zip）は今回未検証・未差し替え（Windows テンプレートは dd969a582 系で書き出されており同種の問題は出ていない想定だが、実機確認は従来どおり未実施）。
- 本ブランチ（記録のみ）はリードのマージ待ち。CLAIMS の B-501 追補行は「確認待ち」に更新した。

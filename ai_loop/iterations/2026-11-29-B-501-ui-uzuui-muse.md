# B-501 準備: 『灯りの欠片』の UI を UZUUI キットで作り替え（2026-11-29、Muse (sub)、agent/hikari-fixes-muse）

オーナー指示: 「U.ZU エンジンの最新UIであればもっとかっこいいはず。見た目でチープと思われた瞬間誰も見向きもしなくなる」。手作り StyleBox 案は撤回され、エンジン標準の UZUUI 部品で作り替えることが目的になった（「エンジン標準のUIで作るとここまで見える」の実証）。

## 棚卸し（このブランチの起点 = dd969a582 時点のリポジトリ実地確認）

- UZUUI は C++ の静的キット（scene/gui/uzu_ui.{h,cpp}、UZUUIJuice、UZUUIWorld ノード）。hikari は既に土台を使っていた: create_world_theme("wafu")、make_talk_window（会話窓）、UZUUIWorld、UZUUIJuice の開閉モーション、欠片アイコン（B-1315 の判断）。素だったのは HUD パネル・プロンプト・クリア画面・素の Label 群。
- 使える部品として特定: make_panel（枠付き PanelContainer）、make_label（タイプスケール display/title/heading/body/caption）、make_status_chip（キャプション+値のピル、B-1326）、make_talk_window（使用済み）、make_dialog / make_ribbon（クリア画面の候補）。
- 品質ゲート: ai_loop/ui_quality.py（uzu.py ui-quality、B-1310）。wafu テーマの現行判定（本ブランチのバイナリで実測）: contrast PASS（全ペア）／state_completeness PASS／coverage PASS（1.0）／scale PASS／**texture_repetition FAIL**（wafu 装飾テクスチャの繰り返し指数。テーマ側の既知の問題で、サンプル側では直せない＝エンジン側 BACKLOG 候補）。

## 変更（main.gd のみ）

1. **HUD**: 素の PanelContainer → UZUUI.make_panel。タイトル=heading ステップ、カウンタ・目標=body ステップ（make_label）。欠片アイコンは B-1315 の判断どおり維持。
2. **プロンプト**: 素のパネル+ラベル → UZUUI.make_status_chip("E", アクション文)。キー E がキャプション（UZUChipCaption）として立つ。
3. **クリア画面**: 素のパネル → make_panel＋見出し（title ステップ）と本文（body ステップ）を分離（文字列は対応表の clear_text を1行目で分割）。背後に暗幕 ColorRect を追加。
4. **会話本文**: アドホックな font_size 21 上書きを撤去し、キットの body タイプステップ（UZUBodyLabel）に一本化。
5. **ヘルプ行**: caption ステップ（make_label）に。色と影の上書きは維持（理由は下記ギャップ2）。

## 発見した実バグ: プロンプトは一度も表示されていなかった

旧コードは `prompt_panel.position = Vector2(-size.x/2, -128)` で配置していた。position は親空間座標なので、パネルは画面外（実測 rect = (-50.5, -128), 101×54）に駐車され、visible=true でも描画されなかった。クリア画面で 2026-11-20 に直したのと同型のバグがプロンプトに残っていたもの。修正後はオフセット方式（アンカー基準）で配置し、実測 rect = (535, 587), 82×41（画面下中央）に表示されることを撮影で確認。

## キットの欠落・ギャップ（エンジン側 BACKLOG 候補）

1. **暗幕（scrim）部品が無い**: make_backdrop は全面アート背景の生成で、モーダル背後の「暗く落とす幕」ではない。クリア画面の暗幕は ColorRect で埋めた（色は wafu の系統に合わせた）。モーダル系部品（make_dialog）を使う画面では共通に要るので、UZUUI に scrim/dim 部品があるとよい。
2. **パネル外に浮くラベルの色がテーマに無い**: テーマのラベル色は「パネル上に載る」前提で、明るい3D世界の上に直接置くヘルプ行には使えない（沈む）。ヘルプ行は caption ステップ＋従来の明色・影の上書きで対応。「浮きラベル」用のバリエーション（明色＋アウトライン標準）がテーマ側にあると、サンプルごとの手当てが不要になる。
3. **wafu テーマの texture_repetition ゲート FAIL**（上記）。サンプルから使う側としては、看板テーマが自社ゲートを通っていない状態。テーマ側の装飾テクスチャの繰り返し対策が BACKLOG 候補。

## 検証

- 実走撮影（ドライバ capture3.py、lavapipe）: 変更前4枚＋変更後4枚（HUD／会話／プロンプト／クリア）。欠片3個取得→ランタン点火→クリアまで通しで到達（shards=3, cleared=true）、SCRIPT ERROR なし。スクショは goals/ai-godot/files/shards-ui-fix/ に before/after で保存。
- 英語モード（--uzu-lang-en）: 同ドライバで通し撮影。HUD・会話窓・クリア画面とも英語の長い文字列ではみ出しなし（会話窓の名前タグ "Village Elder"、クリア見出し "The light has returned to the village!" とも1行に収まる）。チップ実測 rect = (535.5, 587), 81×41。shards=3 / cleared=true、SCRIPT ERROR なし。
- 品質ゲート: uzu.py ui-quality --theme wafu → contrast/state/coverage/scale PASS、texture_repetition FAIL（テーマ既知、サンプル変更前後で不変）。
- 既存の verify_playthrough.py は UI 変更後も全 pass（別途実施）。

## 正直な未確認・所見

- 判定は lavapipe の実走撮影。実 GPU での見え方（特に暗幕の濃さ、チップの発色）はローカル確認が要る。
- クリア後もランタン近くではプロンプト（E ランタンに灯す）が出る。旧来のインタラクト仕様そのまま（プロンプトが見えなかったので目立たなかっただけ）で、本変更の範囲外として触っていない。
- 会話窓が開いている間、左下のヘルプ行は会話窓に一部重なる（日英共通、従来からのレイアウト）。今回の範囲外として触っていない。
- ペルソナ級の「斜め・色面」の作り込みは wafu テーマの文法の範囲では出ない。世界観（和風・夜の村）に対しては wafu が正の選択だが、「AAA の絵面」の最終判定はオーナーの目視に委ねる。

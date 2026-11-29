# B-501 準備: 木裏の欠片の光の修正（2026-11-29、Muse sub、agent/hikari-fixes-muse）

オーナー指摘「最後の欠片の光が木に隠れて見えなくて勿体無い」への対応。仕様は `~/workspace/goals/ai-godot/files/shards-title-fix/fix-notes.md` の「1.」。起点は agent/hikari-title-muse（9e298dca9fb）。

## 実地確認（修正前、生成村での実測）
- fix-notes の座標は旧・手置き村のもの。現在の生成村（B-1508、baked_village.scn 採用）では街路樹 multimesh に該当位置の木は無く、遮蔽の実体は生成村の大木の樹冠（村の南端・中間・3.1m手前の3視点で実走撮影して確認）。
- 修正前の南端視点では、欠片の光だまりは判別できるかどうかの薄さ（energy 0.8 / range 2.4 が昼の地面に埋もれる）。3.1m手前視点では樹冠が画面を覆い、欠片も光も見えない。村長の台詞「光っておるから分かるはず」と矛盾する状態を再現確認した。

## 変更（ai_loop/samples/hikari/main.gd のみ）
- `_shard()` に任意引数を追加（既定値は従来どおりで他の2欠片は無変更）: glow の energy / range、光源オフセット、embers の発生箱と持ち上げ。
- shard_tree: 位置を (-4.9, ·, -8.6) → (-5.6, ·, -8.3) へ微調整。glow は energy 1.2 / range 3.2、位置をスプライトから分離して幹寄り・高め (+0.3, +0.7, +1.0) に置き、光だまりが樹冠の下から手前へ漏れ、幹の縁を照らす。embers は発生箱を (0.9, 2.8, 0.9) に縦伸ばし、+0.6 持ち上げて葉の縁から火の粉が見えるようにした。
- 「隠れている」設計は維持（本体スプライト自体は樹冠の陰のまま）。

## 検証（実走、uzu-editor-current dd969a582、lavapipe）
- 修正後の南端視点（プレイヤー z=1.5）: 大木の足元に青白い光だまりが明確に視認できる（修正前の同視点では判別困難だった）。中間視点（z=-3.4）でも幹の足元に光だまりが見える。成果スクショ: `~/workspace/goals/ai-godot/files/shards-title-fix/shard-light-fixed.png`（南端視点）。
- 回帰: `verify_playthrough.py` 全 pass（2ランとも start→shard_1..3→lantern_lit の順序、shards=3、cleared=true、juice/sfx 発火、開始ハッシュ決定性OK）。移動した欠片も既存ルート（最終到達点から 0.76m、相互作用半径 1.7 内）で取得できている。SCRIPT ERROR なし。

## 正直な限界
- embers は静止画1枚では視認しにくい（小さく散発的）。光だまりが判定の主証拠で、火の粉の視認は実 GPU／実機での最終確認に残る。
- 検証は lavapipe（ソフトウェア描画）。光の見え方は実 GPU で最終確認されたい（タイトル刷新と同じ留保）。

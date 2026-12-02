# 2026-12-02 showcase — 『ルーメン・フェスト / LUMEN FEST』(Muse sub)

オーナー指示（2026-12-02）: 『灯りの欠片』の世界観に機能を合わせるのではなく、
**エンジンの機能から逆算して、U.ZU Game Engine のポテンシャルを最大限
アピールできる作品**を新規に作る。ブランチ `agent/showcase-muse`、
場所 `ai_loop/samples/showcase/`。書き出し・統合・itch は範囲外。

## 1. 機能棚卸し（カタログ実測）

`ai_loop/catalog.json`: 全 343 件（cli 52 / command 78 / mcp 109 / preset 7 /
script 81 / class 16）。UZU クラス 16: UZUJuice, UZULook, UZUMapImport,
UZUPBRFromImage, UZUPaletteDither, UZUPicture, UZUPostEffect, UZUScatter,
UZUSfx, UZUTiltShift, UZUTouchStick, UZUUI, UZUUIJuice, UZUUIWorld,
UZUVfx, UZUWorldGen。

| 機能 | エンジンにある | 従来サンプル(hikari) | 今回 |
|---|---|---|---|
| UZULook HD-2D（apply_hd2d, 雰囲気4種） | ○ | ○ 夕景 | ○ 夕景＋夜への遷移 |
| UZUTiltShift | ○ | ○（サンプル側で帯域上書き） | ○（同上書き 0.55/0.20/0.12/7.0） |
| ゴッドレイ add_god_rays | ○ | × | ○ 入口ゲート |
| ランプ configure_lamp / add_lamp | ○ | △ | ○ 提灯・祠・メモリーレーン |
| パーティクル create_particles（dust/fireflies/snow/embers） | ○ | △ embers | ○ dust / embers / fireflies |
| 水 add_water（シェーダ水面） | ○ | ○ | ○ ゾーンAの池 |
| 風で揺れる葉 create_wind_foliage_material | ○ | △ | ○ 草束クロス面 |
| レンズ configure_camera（wide/standard/telephoto） | ○ | △ | ○ standard→telephoto（フィナーレ） |
| ライティングリグ add_lighting_rig | ○ | × | ○ 祠A |
| 素材 create_material（glass/water/lamp 等） | ○ | △ | ○ |
| UZUWorldGen（地形・植生生成） | ○ | ×（手組み） | ○ 谷一式（size 160, seed 77） |
| UZUScatter | ○ | × | ○ 花・小石 |
| UZUVfx（組み込みレシピ explosion / laser のみ） | ○ | △ | ○ laser＋自作レシピ「firework」 |
| UZUJuice（hitstop/slowmo/shake/flash/squash/impact） | ○ | △ pickup | ○ pickup/kick/laser/slowmo/squash |
| UZUSfx（合成SE 9プリセット、全音合成） | ○ | ○ | ○ coin/powerup/explosion/jump/land/blip |
| UZUUI ワールド 8種（fantasy/wafu/sf/horror/persona/pixel/racing/sim） | ○ | △ wafu | ○ タイトル=fantasy、HUD=wafu、カード=wafu/fantasy/sf |
| UZUUIJuice（open/close/hover/count_up/transition/world motion） | ○ | × | ○ count_up・カード開閉モーション |
| UZUPicture（一枚絵→レリーフ） | ○ | ○ タイトル | ○ タイトル（hikari の絵を流用） |
| UZUPaletteDither | ○ | × | ○ メモリーレーンで切替 |
| フィルム仕上げ B-1603+B-1903（grain/vignette/halation/CA/masked bloom） | △ ランタイムクラス無し（look_tool のシェーダを複写） | × | ○ 夜にフェードイン |
| アニメラック B-1901（トゥーン＋輪郭＋wobble、エディタ時ベイク） | △ シェーダ複写が必要 | × | ○ ゾーンB像・池 |
| ステップモーション B-1902（uzu_step_fps メタデータのみ） | △ ランタイム消費側なし | × | ○ GDScript 側で実装（風車12fps/マスコット8fps/的12fps、wobble は歩行中のみ進行） |
| セル水 B-2102（UZUCelWater ドライバ） | △ ドライバ複写 | × | ○ ゾーンBの池 |
| セル爆発 B-2105（UZUCelExplosionDriver） | △ ドライバ複写 | × | ○ 的ヒット |
| UZUPBRFromImage / UZUMapImport | ○ | × | ×（タイトル絵は作成済みマップを流用のため未使用） |
| UZUTouchStick | ○ | × | ×（キーボード前提のツアー形式のため見送り） |
| aiplayer（自動検証基盤 B-306） | ○ | ○ | ○ verify_playthrough.py |

## 2. 企画：場面 × 機能の対応

一つの生成バレーを歩く「光の万博」ツアー。3ゾーンを抜け、祭の祠で
フィナーレ花火、という一続きの体験の中で機能を見せる（メニュー式デモにしない）。

| 場面 | アピール機能 |
|---|---|
| タイトル | UZUPicture レリーフ＋UZUUI fantasy ワールド＋WorldMotion 開閉 |
| ゾーンA 夕景 HD-2D | apply_hd2d 夕景、チルトシフト帯域、ゴッドレイ、ランプ、dust、シェーダ水面、UZUScatter、風揺れ草、WorldGen の谷、ひかり玉収集（Juice pickup＋Sfx coin） |
| 祠A | add_lighting_rig＋standard レンズ＋wafu ルックカード（UIJuice モーション） |
| ゾーンB アニメの庭 | トゥーンシェーダ（輪郭・wobble）、セル水、ステップモーション（風車・的・マスコット）、台座レーザー（UZUVfx laser）、セル爆発、fantasy ルックカード |
| ゾーンC フィルム夜祭 | 昼→夜 3秒補間（太陽・環境・glow・フィルム同時遷移）、フィルム仕上げ全項目、提灯（configure_lamp＋発光紙＋fireflies）、焚き火（embers＋フリッカー omni） |
| メモリーレーン | UZUPaletteDither のオン／オフ切替を歩いて体験 |
| フィナーレ | telephoto レンズ、sf ルックカード、自作 VFX レシピ「firework」6連発、slowmo、count_up でクリア時間表示 |
| 全編 | HUD は wafu、タイトルは fantasy と UI ワールドを使い分け。全 SE は UZUSfx 合成（音声ファイルなし）。ジャンプ＝squash＋jump/land SE、足音＝歩行周期同期 |

## 3. 実装範囲

`ai_loop/samples/showcase/` 新規一式: project.godot / main.gd（約1,600行）/
main.tscn / title.gd / title.tscn / title/picture.json / input_setup.gd /
telemetry.gd（hikari から複写）/ art/（hikari 資産を複写: キャラ・欠片・
フォント・タイトル絵一式）/ uzu/cel_water.gd, uzu/cel_explosion_driver.gd
（ai_loop のドライバを逐語複写）/ verify_playthrough.py /
capture_showcase.py / verify_report.json。

## 4. 検証

- `verify_playthrough.py`（aiplayer, seed 7, 2回フルラン）: **passed=true**。
  チェックポイント順序どおり: start → wisp_1..3 → shrine_a → target_1..3 →
  shrine_b → night → lantern_1..3 → finale → cleared。最終状態 wisps=3,
  targets_down=3, lanterns=3, cleared=true。juice_events は
  [pickup×3, kick, laser×3, kick, pickup×3, slowmo] と完全一致。
  sfx: coin=3, powerup=6, explosion=6, footstep≥1。開始 state hash は
  2ランで決定的に一致。
- ヘッドレス smoke（title 240f / main 600f）: SCRIPT ERROR 0。
- 撮影ラン（下記）: SCRIPT ERROR 0。

## 5. キャプチャ証拠と、正直な欠陥

保存先: `~/workspace/goals/ai-godot/files/showcase/`
（title / zone_a / look_card_a / zone_b / zone_b_laser / zone_c /
memory_lane / finale / clear の 9枚＋ zone_c_direct ＋ capture_run.log）

VM はソフトウェアレンダリングのみのため撮影は Compatibility 経路
（hikari 撮影と同じ。Forward+ は lavapipe で 1fps 未満となり撮影不能、
実機 GPU での最終確認はローカル側の残件）。

確認できたもの:
- zone_a: 夕景の谷、池、祠、ひかり玉、HUD・ルックチップが読める。
- zone_c_direct: フィルム夜（grain＋glow＋提灯の灯り）。**直接ゾーンCへ
  入るプローブ撮影**（下記の黒画面問題の切り分けで取得）。

欠陥（盛らない）:
1. **フルフロー撮影の zone_c / memory_lane / finale / clear が真っ黒**
   （フィルム grain のみ）。直接入場プローブでは同じ夜状態が正しく
   描けたため、夜遷移そのものは成立している。フルフロー側では
   `set_fov` エラー（p_fov 範囲外）と `create_frustum_points` の
   `!res`、Plane/Vector3 normalize 警告が大量発生しており（Compat 撮影で
   !res 6,669件）、描画側の退化と相関する。切り分け途中（タイトル経路・
   提灯点灯は無実、夜完了時点で既に黒）で原因未特定 → BACKLOG 候補。
   実プレイ（aiplayer 実走）は全フロー正常で、実機 GPU では未確認。
2. look_card_a: 撮影タイミングでカードが写らなかった（開閉モーションの
   途中か位置の問題か未特定）。カード自体は実走ログ上の開閉は未検証で、
   証拠としては不成立。
3. 風車の羽が白く発光する十字に見え、風車と読みにくい（素材側の問題）。
4. ゾーンBのセルルックは Compatibility＋引き画ではトゥーン感が弱く、
   プリミティブ形状も相まって「置物」感が強い。Forward+・寄り画での
   再確認が必要。
5. 夕景の太陽高度が低く影が非常に長い（hikari 第1弾で入れた高度下限の
   対処を本サンプルには未適用）。
6. ルックチップの表示がゾーンBでも「夕景 HD-2D」のまま（更新は祠点灯と
   夜完了時のみで、ゾーン入場では更新されない）。

## 6. BACKLOG 候補（エンジン側の不足）

1. **フルフロー時の描画退化（要調査）**: タイトル→A→B→C と進めた場合に
   `set_fov` 範囲外エラーと frustum NaN 警告が大量発生し、夜シーンが
   黒画面化する（VM・Compatibility で再現、直接入場では発生しない）。
   エンジン側（UZULook のカメラリグ周りが第一候補）の調査項目。
2. `uzu_step_fps` メタデータにランタイムの消費側がない（B-1902）。
   ステップモーションは各サンプルが GDScript で手実装するしかない。
3. UZUVfx の組み込みレシピが explosion / laser の2種のみ。花火のような
   定番は自作辞書が必要だった。firework の組み込み化が望ましい。
4. フィルム仕上げ（B-1603/1903）とアニメラック（B-1901）はランタイム
   呼び出し可能なクラスがなく、look_tool.gd からシェーダを複写する
   運用になる。UZUPostEffect 系への統合が望ましい。
5. apply_hd2d のチルトシフト既定値はシャープ帯域が約22%しかなく
   （品質第1弾の実測）、サンプル側で毎回上書きが必要。既定値の見直し候補。
6. UZUPBRFromImage / UZUMapImport は今回未使用（タイトル絵は既製マップ
   流用）。ショーケースでの活用は今後の課題として残す。

## 7. 範囲外・残件

- ai-native への統合、書き出し、itch は範囲外（リード判断）。
- 実機 GPU（Forward+）での見え方確認はローカル側の残件。
- CLAIMS は「確認待ち」に更新済み。

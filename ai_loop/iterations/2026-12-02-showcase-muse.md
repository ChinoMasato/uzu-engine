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
   → **§8 で解決済み**（原因は UZUJuice のキック用バネの発散に
   よるカメラ fov の NaN 化。エンジン側に最小ガードを実装）。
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

1. **フルフロー時の描画退化 → 解決済み（§8）**: 原因は UZULook の
   カメラリグではなく、UZUJuice のキック用バネが壁時計 dt の
   巨大ステップで発散し、カメラ fov を NaN 化していたこと。
   `UZUJuiceSpringState::update` に dt クランプ＋非有限リセットの
   最小ガードを実装し、回帰テスト追加・フルフロー撮影で解消を
   確認済み。残る深掘り候補は上流 `Camera3D::set_fov` の NaN
   受理（一般経路）への対処要否の判断（リード判断）。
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

## 8. 黒画面問題の原因特定と修正（2026-12-02 追補、Muse sub）

欠陥1（フルフロー撮影でゾーンC以降が真っ黒）は**解決**した。
原因はサンプルではなく **UZUJuice のカメラキック用バネの発散**だった。

### 原因（証拠つき）

計装ドライバ（capture_showcase.py と同一フロー＋毎ステージの状態
プローブ）で再現し、カメラ fov の推移を押さえた:

- 祠Aのキック（frame 160）: fov 45→41（正常な初回適用、base 45 −
  punch 0.5×8）。しかしその後 fov は 41.0 に張り付き、裏では
  `set_fov` 範囲外エラーが毎フレーム発生（デバッグランで136件、
  元ランでは129件が一塊）。
- 祠Bのキック後（frame 287→300 の間）: fov が **NaN** になり、
  投影行列も NaN。以後フィナーレの configure_camera（telephoto、
  fov=25 に復旧）を挟んでも4フレーム後に再び NaN へ上書きされた。
- カメラの位置・基底・太陽の回転・夜補間は全て有限で正常だった。
  壊れていたのは fov だけ。

機構は3段重なっていた:

1. `UZUJuiceRuntime` はバネ積分へ**壁時計 dt を無制限**に渡す。
   剛性180・減衰14の半陰的オイラーは dt ≳ 0.15s で不安定。
   llvmpipe 撮影では1フレームが秒単位になるため、キックのバネ
   （`UZUJuiceSpringState`）が数フレームで inf へ発散し、やがて
   NaN 化した。スクワッシュ用バネも同じ dt を使う（今回はカメラが
   被害者になっただけ）。
2. NaN は `settled()` を永遠に false にするため、`_apply_kick` が
   毎フレーム `base + NaN` を書き続けて回復不能になる。
3. `Camera3D::set_fov(NaN)` は ERR_FAIL_COND の比較（NaN では
   両辺とも false）をすり抜けて**受理**され、カメラ投影が NaN に
   固定される → 画面は真っ黒（コンポジッタの grain だけが残る）、
   frustum 生成と方向性シャドウの get_endpoints が NaN 警告を
   毎フレーム出す（元ログ 133,669 行の正体）。

直接入場プローブで再現しなかったのは、キックを踏まずに（または
発散する前に）ゾーンCへ入っていたため。aiplayer の verify が
常に正常だったのは、ヘッドレスでは壁時計 dt が小さくバネが
安定していたため。**実機 GPU でも、ローディングヒッチや
ブレークポイント等で 0.15s 級のフレームがキック直後に来れば
同じ黒画面が起こり得る**（VM 固有ではない）。

### 修正（エンジン側の最小ガード、UZU コード内のみ）

`scene/3d/uzu_juice.h` の `UZUJuiceSpringState::update` に集約:

- 積分ステップを **dt ≤ 0.05s にクランプ**（20fps 以上の通常
  フレームでは従来と完全に同一の軌道。既存テストは dt=1/60 のみ
  使用しており不変）。
- 状態（x / v）が非有限なら 0 にリセットしてから積分する
  （毒が入っても1フレームで回復する）。

キックとスクワッシュの両方がこの1関数を通るため、両経路とも
塞がった。上流 Godot 本体（Camera3D::set_fov が NaN を受理する
件）には触っていない — それは別途 BACKLOG として残す（下記）。
回帰テストを `tests/scene/test_uzu_juice.cpp` に追加
（dt=2.0s を120回与えても有限・収束すること、非有限状態が
リセットされること）。

### 検証

- 単体テスト: `[UZUJuice]` 全18ケース合格（新規回帰テスト含む）。
  フルスイートは 1610 件中 1608 合格、失敗2件は `[UDPServer]`
  （tests/core/io/test_udp_server.cpp）で、**修正前バイナリでも
  同一2件・同一29アサーションが失敗する**ことを確認済みの
  既存環境問題（この VM の UDP ループバック）。本変更による
  回帰なし。
- フルフロー撮影（修正版バイナリ、Compatibility 経路）: 9枚全て
  取得。zone_c / memory_lane / finale / clear は真っ黒でない
  （平均輝度: zone_c 12.7→90.2、memory_lane 12.8→83.0、
  他ゾーンと同水準）。ランログは 133,669 行 → **33 行**に
  なり、set_fov エラー 0・frustum !res 0・normalize 警告 0・
  SCRIPT ERROR 0。
- verify_playthrough.py（修正版バイナリ）: **passed=true**
  （2ランとも全チェックポイント順序どおり、juice_events は
  kick×2 を含め完全一致、開始ハッシュ決定的）。
- 成果物: `~/workspace/goals/ai-godot/files/showcase/` の正規名
  PNG を修正版に差し替え（旧黒画面は *_black.png として保存、
  旧ランログは capture_run_broken.log、修正版 verify は
  verify_fixed.json）。

### 残る課題（今回の範囲外として記録）

- finale.png / clear.png は真っ黒ではないが、花火とクリア
  パネルが写っていない。切り分け済み: クリアパネルは
  cleared が立つ**同フレーム**に撮影されるためモーション開始
  前に写る（ドライバの撮影タイミングの問題）、花火は発火位置が
  カメラの画角外上方。いずれもゲーム本体の不具合ではないが、
  証拠写真の質としては撮影ドライバ側の改善候補。
- look_card_a のカード未写り（欠陥2）は従来どおり未解消。
- BACKLOG 候補1 は本修正で「エンジン側ガード実装済み・
  リードの統合判断待ち」に更新。あわせて新規の深掘り候補:
  上流 `Camera3D::set_fov` が NaN を受理して投影を毒化させる
  問題は UZU 側ガードでは塞ぎきれない一般経路（他の set_fov
  呼び出し元からも到達し得る）として、エンジン調査項目に残す。

## 9. ai-native への統合（2026-12-03、リード）

- 統合方式: 通常マージ（競合なし）。base は c4eccc9125f で、ai-native 側の追加は quality1 記録コミット 31075b3dc4c のみ、ショーケース側と重なるファイルは無かった。マージコミット **56238902156**（"Merge agent/showcase-muse: LUMEN FEST showcase sample + UZUJuice spring NaN guard"）。作業は専用 worktree `godot-merge` で実施し、メインツリーの未コミット変更には触れていない。なお統合後の ai-native には B-2201 が続けて統合され、本記録コミット時点の HEAD は 73d619192b9 系（本統合はその祖先として含まれる）。
- ビルド: 統合ツリーでエディタ（target=editor, tests=yes）をビルド成功（scons exit=0、バイナリ版数 4.8.rc.custom_build.73d619192）。途中でランタイム再起動によりビルドセッションが2回中断されたが、いずれも増分オブジェクトから再開して完走した。
- 検証（統合ツリーのバイナリで実施）:
  - 単体テスト `[UZUJuice]`: 18件全合格（アサーション 1034件全 pass）。
  - フルスイート: 1610件中 1608 合格。失敗2件は `[UDPServer]` の2ケース（29アサーション）で、修正前バイナリでも同一失敗が実測済みの既存環境問題（VM の UDP ループバック）。本変更による新規失敗なし。
  - showcase verify_playthrough: **passed=true**（2ランとも全15チェックポイント順序どおり通過、juice_events 完全一致、開始ハッシュ決定的、SCRIPT ERROR 0）。
  - hikari verify_playthrough JP: **passed=true**（2ランとも全 pass、初回で通過しランタンフレークの再実行は不要だった、SCRIPT ERROR 0）。エンジン変更（UZUJuice バネのガード）による既存サンプルへの回帰なし。
- push・書き出し・itch 差し替えは本統合の範囲外（未実施）。

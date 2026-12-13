# 2026-12-13 X0計測固定＋X2効果分類（ORD-20261213-004）— claudecode-kojin

- 発注: ORD-20261213-004（muse-vm、仕様 20261213-1214_muse-vm_uzu-xogot-incorporation-spec.md の X0＋X2 のみ）
- ブランチ: agent/x0-x2-claudecode-kojin（ai-native 36e3c40 から）。ai-native への統合はリードに任せる（MULTI_AGENT.md 8）
- 触ったパス: ai_loop/mcp_server.py, ai_loop/measure_mcp.py（新規）, ai_loop/tests/test_mcp_effects.py（新規）, この記録

## X0 基準値（決定的な値。同じコードならどの環境でも同じ）

再計測: `python3 ai_loop/measure_mcp.py --no-task`（`--server <file>` で別版も測れる。X1 でも同じ手順で測る）

| 版 | initialize | tools/list | ツール数 |
|---|---|---|---|
| 変更前（ai-native 36e3c40） | 230 B | 84,414 B | 115 |
| 変更後・既定起動（annotations 付き） | 230 B | 91,931 B | 115 |
| 変更後・--read-only | 230 B | 36,846 B | 48 |
| 変更後・--no-eval | 230 B | 88,291 B | 110 |

- 発注書の「61ツール／29,690バイト」との差: 29,690 B は 2026-11-18 の版（a5d2547f9b、62ツール）の値と一致した。muse-vm の計測は古いチェックアウトのもので、その後 B-1110〜B-2409 でツールが 115 まで増えている。
- 既定起動の tools/list が 7,517 B 増えたのは、各ツールに annotations（readOnlyHint／destructiveHint）を付けたため。ツールの名前・引数・呼び出しの挙動は変えていない。
- これは「軽くなった」と言うための基準値。数字なしに軽量化を主張しない。

## X0 代表タスク（環境依存の値。決定的な値と混ぜない）

`python3 ai_loop/measure_mcp.py`（scene_new → node_add → node_set → scene_tree → project_validate → screenshot、1呼び出し＝1往復、6往復）

- 環境: Windows 11 Home（platform 表記は Windows 10, AMD64）、Python 3.10、エンジン CI ビルド uzu-engine-editor-windows-x64-36e3c40…（4.8.rc.custom_build.36e3c40b0、editor＝デバッグ版）。千野の承認を得て取得（2026-12-13）。
- 6往復、全手順 ok。3回計測（1回目はエンジン初回起動のキャッシュ作成込み）:

| 回 | scene_new | node_add | node_set | scene_tree | project_validate | screenshot | 合計 |
|---|---|---|---|---|---|---|---|
| 1 | 1.46 s | 1.67 s | 1.51 s | 1.10 s | 0.80 s | 6.19 s | 12.72 s |
| 2 | 0.95 s | 0.75 s | 0.86 s | 0.93 s | 0.90 s | 2.93 s | 7.32 s |
| 3 | 0.92 s | 0.96 s | 0.93 s | 0.89 s | 0.89 s | 2.78 s | 7.37 s |

- 1呼び出しごとにエンジンを起動するので、各手順の約0.9秒はほぼ起動の時間。X1 で往復数を減らす効果はここに出るはず。

## X2 効果分類

- 宣言は mcp_server.py の TOOL_EFFECTS の1か所だけ。宣言のないツールは destructive 扱い（effect_of）。tests/test_mcp_effects.py が漏れを捕まえる（1件消すと失敗することもテスト内で確認）。
- 内訳: read 48／undoable_change 42／destructive 25。うち exec（外で選ばれたコードを走らせる）5件: node_call, map_estimate, design_check, game_diagnose, sfx_generate。
- read のうち20件は、引数でファイルを書く（out、issue、fix、shot、heatmap、exclude_out）。--read-only ではその引数を付けた呼び出しを拒否する。
- annotations は分類から自動生成（readOnlyHint = read、destructiveHint = destructive）。
- --read-only: read 以外を tools/list に出さず、呼ばれたら JSON-RPC エラー（-32602）で拒否。--no-eval: exec を出さず拒否。フラグなしは従来どおり。

### 判断が割れそうなもの
- ゲームを実際に走らせるもの（project_run, autopilot_play, step_record, step_verify, debug_capture, frame_benchmark）は destructive。プロジェクトのスクリプトが任意に動き、副作用を保証できないため。ただしエンジン内の実行なので exec にはしていない。
- 描画や読み込みでシーンを開くもの（screenshot, panorama, look_rich, ui_report, project_validate, map_walk）は、書き込みで分類した。シーンを開くとそのスクリプトの一部が動く余地は残る。
- 新規作成でも同じパスの既存ファイルを黙って上書きするもの（scene_new, resource_new, scene_build, ui_build、キットの scaffold）は destructive。
- プロジェクト設定を書き換えるもの（setting_set, action_add/remove, import_set, export_preset, look_pixel_preset）は destructive。
- design_check と game_diagnose は、プロジェクトの verify_playthrough.py を Python として import するので exec。

### 分類表（115件）

| ツール | 分類 | 理由（コードの宣言と同じ文） | 補足 |
|---|---|---|---|
| dialogue_validate | read | validates a graph; out optionally writes the verified JSON | read-only では out 指定を拒否 |
| rig_check | read | reads a GLB; out optionally writes the report | read-only では out 指定を拒否 |
| motion_check | read | reads a GLB clip; out optionally writes the report | read-only では out 指定を拒否 |
| audio_percept | read | reads WAVs; out optionally writes the report | read-only では out 指定を拒否 |
| visual_check | read | reads PNG frames; out optionally writes the report | read-only では out 指定を拒否 |
| composition_check | read | reads a screenshot; out optionally writes the report | read-only では out 指定を拒否 |
| anime_check | read | reads screenshots and a state dump; out optionally writes the report | read-only では out 指定を拒否 |
| share_encode | read | encodes a JSON file into a code; writes nothing |  |
| share_decode | read | decodes a code; out optionally writes the JSON | read-only では out 指定を拒否 |
| idea_generate | read | returns an idea; out writes it, issue files a prompt request into the project | read-only では out, issue 指定を拒否 |
| review_game | read | returns a review package; out writes it, issue files a prompt request into the project | read-only では out, issue 指定を拒否 |
| reach_check | read | computes reachability from a level spec; out optionally writes the report | read-only では out 指定を拒否 |
| reach_check_3d | read | computes reachability from a 3D level spec; out optionally writes the report | read-only では out 指定を拒否 |
| pixel_check | read | reads a screenshot; out optionally writes the report | read-only では out 指定を拒否 |
| camera_check | read | reads a camera trajectory; out optionally writes the report | read-only では out 指定を拒否 |
| asset_recipe | read | returns declared recipes and plans; writes nothing |  |
| manga_direction | read | lists, validates or plans a sequence; out / exclude_out optionally write files | read-only では out, exclude_out 指定を拒否 |
| cine_camera | read | lists, generates or validates trajectories; out optionally writes one | read-only では out 指定を拒否 |
| catalog_search | read | searches the feature catalog |  |
| replay_compare | read | compares two log files |  |
| scene_tree | read | lists nodes |  |
| node_props | read | lists a node's properties |  |
| node_get | read | reads a property |  |
| script_check | read | checks a script without running it |  |
| class_list | read | lists engine classes |  |
| class_describe | read | describes a class |  |
| input_actions | read | lists input actions |  |
| resource_props | read | lists a resource's properties |  |
| resource_get | read | reads a resource property |  |
| setting_get | read | reads a project setting |  |
| import_get | read | reads import settings |  |
| export_presets | read | lists export presets |  |
| export_templates | read | lists export template locations |  |
| project_map | read | builds a static map of the project |  |
| project_uids | read | checks UIDs; fix applies the proposed fixes to files | read-only では fix 指定を拒否 |
| sfx_presets | read | lists presets |  |
| vfx_describe | read | validates a recipe |  |
| vfx_recipes | read | lists recipes |  |
| project_validate | read | loads every scene, resource and script and lists problems; saves nothing |  |
| image_check | read | reads a PNG |  |
| look_rich | read | measures a scene (may render one frame); saves nothing |  |
| ui_report | read | measures a UI scene headless; shot optionally writes a PNG | read-only では shot 指定を拒否 |
| map_walk | read | simulates a walker in the scene; saves nothing |  |
| map_walk_graph | read | simulates a walker along a region graph; saves nothing |  |
| scene_audit | read | re-reads a saved scene; out optionally writes the report | read-only では out 指定を拒否 |
| collision_check | read | rasterizes collision; out / heatmap optionally write files | read-only では out, heatmap 指定を拒否 |
| map_options | read | lists map keys |  |
| look_texels | read | checks texel density |  |
| animation_motion | undoable_change | writes a new .tscn with generated clips |  |
| animation_align | undoable_change | writes aligned PNGs into a new directory |  |
| check_view | undoable_change | always writes check_view.json/png (default <project>/check_view) |  |
| pose_to_pose | undoable_change | writes a new GLB with the baked clip |  |
| music_generate | undoable_change | writes WAVs into the project's bgm folder |  |
| node_set | undoable_change | sets a property and saves |  |
| node_add | undoable_change | adds a node and saves |  |
| scatter | undoable_change | adds one MultiMesh of props and saves; applying again replaces it |  |
| lod | undoable_change | adds LOD levels (and with imports turns on LOD generation in import settings) |  |
| pbr_presets_apply | undoable_change | applies material presets and writes their textures |  |
| node_instance | undoable_change | instances a scene under a parent and saves |  |
| node_reparent | undoable_change | moves a node under another parent; moving it back undoes it |  |
| signal_connect | undoable_change | adds a persistent connection and saves |  |
| script_attach | undoable_change | attaches a script and saves |  |
| resource_set | undoable_change | sets a resource property and saves |  |
| assets_import | undoable_change | regenerates import caches; source assets are untouched |  |
| map_import | undoable_change | writes a corrected map PNG |  |
| sfx_make | undoable_change | writes a new WAV |  |
| sfx_sprite | undoable_change | writes a WAV and its manifest |  |
| screenshot | undoable_change | renders the main scene and writes a PNG |  |
| look_anime | undoable_change | applies the anime look preset to a scene |  |
| look_film | undoable_change | applies the film finish preset to a scene |  |
| look_flame | undoable_change | places a flame kit; applying again replaces it |  |
| look_explosion | undoable_change | places an explosion node; applying again replaces it |  |
| look_glass | undoable_change | applies the glass preset |  |
| panorama | undoable_change | renders around the camera and writes a PNG |  |
| look_apply | undoable_change | applies the U.ZU look |  |
| look_hd2d | undoable_change | applies the HD-2D preset |  |
| look_particles | undoable_change | adds a particles node |  |
| look_godrays | undoable_change | adds a god-ray node |  |
| look_water | undoable_change | adds a water surface (reflect also writes the reflection policy setting) |  |
| map_nature | undoable_change | generates a map into a scene (replace rebuilds the same-named map) |  |
| map_city | undoable_change | generates a city into a scene (replace rebuilds the same-named city) |  |
| scene_enrich | undoable_change | adds preset props; applying again replaces them |  |
| look_palette | undoable_change | adds a palette post effect |  |
| look_rig | undoable_change | adds fill and rim lights |  |
| look_lamp | undoable_change | adds a lamp |  |
| look_camera | undoable_change | sets camera lens values |  |
| lightmap_bake | undoable_change | bakes lightmap data (prepare turns on UV2 for primitive meshes) |  |
| look_sprite | undoable_change | changes sprite materials |  |
| look_pixel | undoable_change | sets texel size and filtering on sprites (snap moves them) |  |
| look_material | undoable_change | creates a material file or assigns one |  |
| sfx_generate | destructive | runs the Lumina node scripts from a directory the caller can name (--lumina-dir) and writes WAVs | exec（--no-eval で停止） |
| autopilot_play | destructive | plays the game: the project's scripts run for many frames; log optionally writes a play log |  |
| design_check | destructive | imports and runs the project's verify_playthrough.py (Python outside the engine) | exec（--no-eval で停止） |
| game_diagnose | destructive | live runs play the game and include design-check, which imports the project's Python | exec（--no-eval で停止） |
| step_record | destructive | plays the game live with recorded inputs; out writes the record |  |
| step_verify | destructive | replays the game live (the project's scripts run) |  |
| platformer_kit | destructive | default scaffold copies kit parts and writes main.tscn and the level spec over existing ones, then runs the engine |  |
| platformer_kit_3d | destructive | default scaffold copies kit parts and writes title/main scenes and the level spec over existing ones, then runs the engine |  |
| debug_capture | destructive | plays the game (the project's scripts run) and writes screenshots |  |
| scene_new | destructive | creates a scene file and silently overwrites an existing scene at that path |  |
| node_remove | destructive | removes a node |  |
| node_call | destructive | calls any method on a node with any arguments | exec（--no-eval で停止） |
| project_run | destructive | runs the project headless: its scripts run |  |
| resource_new | destructive | creates a .tres and overwrites an existing file at that path |  |
| setting_set | destructive | overwrites a project setting in project.godot |  |
| action_add | destructive | changes the input map in project.godot (replace drops existing events) |  |
| action_remove | destructive | removes an input action from project.godot |  |
| import_set | destructive | overwrites an import setting and reimports |  |
| export_preset | destructive | creates or overwrites an export preset in export_presets.cfg |  |
| project_export | destructive | exports the project (writes build files outside the scene data) |  |
| frame_benchmark | destructive | runs the project (in a copy) for many frames: its scripts run |  |
| map_estimate | destructive | runs the shell command configured in estimators.json | exec（--no-eval で停止） |
| look_pixel_preset | destructive | overwrites project settings (base resolution, stretch, filtering, snapping) |  |
| scene_build | destructive | writes a whole scene from a spec over an existing one |  |
| ui_build | destructive | writes a whole UI scene from a spec over an existing one |  |

## 検証

- tests/test_mcp_effects.py: 9件 pass（分類漏れゼロ、意図的な漏れの検出、仕様の例、annotations の一致、read-only の一覧と拒否、書き込み引数の拒否、no-eval の一覧と拒否、既定起動）。拒否した呼び出しは call_tool まで届かないことも確認。
- tests/test_mcp_skills.py: 7件中2件が Windows で失敗。変更前のコードでも同じ2件が失敗する（テストが改行 CRLF のファイルを書くため）。今回の変更とは無関係。
- tests/test_catalog.py: 2件失敗（実在パスの照合）。変更前のコードでも同じ2件が失敗する。この PC は ai_loop/ だけの部分チェックアウトなので、ai_loop の外を指す項目が見つからないため。
- mcp_server.py --self-test（フラグなし、変更後のコード）: ok（12秒）。代表タスクもフラグなしで全手順 ok（上の表）。
- 実エンジンでのフラグ確認: --read-only では scene_tree は ok、node_add と node_call は拒否されシーンは変わらない。--no-eval では node_add は ok、node_call だけ拒否。
- 素の Godot 4.7.2 では engine_tool.gd が UZUVfx 等を解決できず失敗する（U.ZU 版が必要）。

## X1 への所見
- read／undoable_change／destructive は、そのまま uzu_inspect（read）と uzu_execute（それ以外）の振り分けに使える。
- ただし read のうち20件は「引数しだいで書く」。X1 では inspect 側でその引数を受け付けないか、execute 側へ回す必要がある。
- exec の5件は execute の中でも別扱い（既定で止める）にするのがよい。

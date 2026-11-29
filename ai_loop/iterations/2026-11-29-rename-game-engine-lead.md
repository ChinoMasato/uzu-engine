# 改名 U.ZU Engine → U.ZU Game Engine＋新ロゴ（2026-11-29、リード）

オーナー指示「エンジンの名前を変えます。ロゴも変えて。教訓を活かせるところは活かして」による実施。Blured Engine 調査（同日）の教訓を反映した。

## 改名の理由と範囲
- 理由: bare な "uzu engine" は検索で trymirai/uzu（AI 推論エンジン、中核クレート名が文字通り uzu-engine）に支配されており、同じ「AI×エンジン」の意味空間で衝突する。"Game" を足して区別する。「U.ZU Game Engine」という既存プロダクトは調査で見つからなかった。
- 変更: version.py の name、README、CLAUDE.md、ai_loop/BRIEFING.md、bridge_api.md、prepublish.py のクレジット行、uzu.py／mcp_server.py／music_gen.py／ui_quality.py の説明文、GitHub リポジトリ説明文。
- 変更しないもの: リポジトリ名 `uzu-engine`（URL・自動化の互換を優先）、内部識別子と artifact 名、過去の iterations／LEDGER の記録（履歴として旧名のまま）、サンプル内の文字列（別作業ブランチとの競合回避）。

## 新ロゴ
- `misc/logo/uzu/mark.svg` が源泉: 藍の角丸タイル＋クリーム色の「U」＋U の受け皿に収まる金の点（U.ZU のドットと『灯りの欠片』の灯りのモチーフ）。フラットカラーのみで 16px でも読める形にした。旧ロゴ（会社アイデンティティの金属グラデーション渦）は misc/logo/uzu/README.md に歴史的資料として残置。
- 反映面: misc/logo/logo.png・logo.svg・icon.png・icon.svg、misc/dist/html/logo.svg、main/app_icon.png、main/splash.png／splash_editor.png（splash.svg 源泉も更新）、editor/icons の Logo／TitleBarLogo／Godot／GodotMonochrome／GodotFile／DefaultProjectIcon、Windows ICO 2種（windows_icons.py で再生成済み）。
- About ダイアログの回転は GodotFile バッジ（円形）のままで、新バッジも円形なので U が1回転して正位置に戻る挙動は維持。
- **未了: macOS .icns は旧マークのまま**（再生成に Playwright/Chromium が必要。B-109 の実機確認と一緒に回す。アイデンティティ文書に明記済み）。

## 教訓の反映（Blured Engine 調査から）
- README に「いま使えるもの／まだ無いもの」を正直に分けて記載（Available/Planned の明示）。「スキル不要」のような売り文句は置かず、「AI エージェントと制作者が一緒に作る道具」とした。
- リポジトリ内のエージェント作業ゴミ混入チェック: `.claude/` 配下と `.log` ファイルは git 管理下に0件（混入なし）。
- ライセンス混入チェック: 商用不可（NC）ライセンスの同梱は見つからず（ヒットは本家の著作権一覧ファイルのみ）。
- README のベース表記を現在の実態（Godot 4.8 rc @ 7c97c29、2026-11-29 上流吸収）に更新。

## 検証
- 新ロゴはエンジン自身の SVG ラスタライザで描画して目視確認（mark／Logo.svg とも意図どおり）。
- Python テスト 272件: 失敗4件＝従来ベースライン（test_animation、worktree に bin/ 無し）のみ。新規失敗なし。
- エンジンのフルビルド＋全テストは push 後の CI（uzu_verify）で確認する。
- **追補（同日、CI 失敗の修正）**: 改名直後の CI run 46209754262 で 1608/1609 pass、失敗は tests/core/test_version.cpp:41 の1件のみ — テストが version.py の `name` に旧名「U.ZU Engine」を期待していた。原因は改名時の見落とし（リードの不手際）。修正は期待値を「U.ZU Game Engine」へ。あわせて表示文字列の残存も洗い出して同ブランチで修正: About ダイアログのタイトル／メニュー／ツールチップ（3箇所）、Web シェルの alt 文言とエラーメッセージ（2箇所）、アイデンティティ検証プラグインの About 検出（2箇所）、AGENTS.md の名称（2箇所）。B-805/B-806 のコメント内の旧名と、旧アイデンティティ生成器（generate_assets.py／preview.html）の aria-label は歴史的記述のため変更せず残す。修正後の CI で再確認する。

# 著作・講義底稿（ピーター・スタインバーガー）

調査日: 2026-12-04。公開資料のみ。中心資料は本人のブログ steipete.me（一手）。本文を確認した記事のみを使う。

## 経歴の骨格
- Peter Steinberger（steipete）。オーストリア出身のソフトウェアエンジニア、起業家。ウィーン工科大学で学び、iOS 開発者として知られた。
- 2011年、PDF フレームワーク PSPDFKit を創業。約10年ブートストラップで経営し、採用アプリ経由で約10億人のエンドユーザーに届く規模になった。2021年、Insight Partners から €100M 超の初の外部投資を受け、フルタイムの役割から退いた（2024年に Nutrient へ改称）。
- 株式売却後、約3年の燃え尽きと空白。2025年にブログと開発を本格再開し、AI エージェント中心の開発スタイルを公開し続けた。
- 2025年末、個人用 AI エージェント（Clawdis／Clawdbot、後に OpenClaw）を公開。自分の全コンピュータやメッセージ、家電等にアクセスするエージェントを、エージェント群で開発するスタイルが注目を集めた。

## 判断事例（要約）
1. 「Finding My Spark Again」（2025年6月）: 売却後の空虚さと回復の回顧。「目的は見つけるものではなく作るもの」。作ることに戻って火花が戻った、という自己理解が以後の全活動の前提になる。
2. 「My AI Workflow for Understanding Any Codebase」（2025年6月）: repo2txt でリポジトリを markdown 化し Gemini（AI Studio）の大文脈で読む。仕様作りは SDD→別文脈で「20点の不備」を批判→元の文脈へ戻す往復。仕様は `docs/spec.md` に置き、Claude Code に「Build spec.md」で実装させる。Peekaboo（エージェントに画面の目を与える MCP）の設計もここ。
3. 「The Future of Vibe Coding」（2025年）: ワークショップ記録。Vibe Meter（AIコスト監視のメニューバーアプリ）を数時間でアイデアから動く物までライブで作る。仕様は AI Studio、実装は Cursor／Claude Code。
4. 「My Current AI Dev Workflow」（2025年8月）: Ghostty＋Claude Code に回帰。並行は通常1〜2、掃除・テスト・UI で約4。テストは同じコンテキストで書かせる。最後の MCP を外し、CLI を持つサービスを選ぶ。「Less is more」。
5. 「Just Talk To It」（2025年10月）: codex CLI へ一本化。3〜8並行・同一フォルダ・原子コミット・main 直。blast radius の概念、AGENTS.md 約800行＝組織の傷跡、MCP は CLI であるべき（GitHub MCP の約23kトークン税 vs gh CLI）、リファクタに時間の20%、サブエージェント基盤と儀式への批判、「ただ話しかけよ、直感を育てよ」。
6. 「Shipping at Inference-Speed」（2025年12月）: 「出荷量は推論時間と hard thinking で律速される」。コードは読まず流れを見る（構造把握が前提）。oracle（詰まったら GPT-5 Pro へ聞く CLI）の自作。VibeTunnel の zig 書き換えを2文プロンプトでワンショット。docs フォルダ＋グローバル AGENTS で文脈を設計する。「コードベースは人間のためでなく、エージェントが効率よく働けるよう設計する」。

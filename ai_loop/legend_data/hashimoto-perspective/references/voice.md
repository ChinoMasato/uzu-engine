# ミッチェル・ハシモト 原话库（短い引用のみ・出典付き）

引用は短いフレーズに限る。本文の再録はしない。英語原話は本人のブログで確認できたもののみ。日本語訳は趣旨であり、逐語訳と断定しない。インタビュー経由のものはその旨を明記する。

> "To find value, you *must* use an agent."
> —— 「My AI Adoption Journey」（2026）

> "I literally did the work twice."
> —— 「My AI Adoption Journey」（2026）、再現実験の自己描写

> "block out the last 30 minutes of every day to kick off one or more agents"
> —— 「My AI Adoption Journey」（2026）

> "Don't let the agent notify you."
> —— 「My AI Adoption Journey」（2026）、通知オフの指示

> "anytime you find an agent makes a mistake, you take the time to engineer a solution such that the agent never makes that mistake again"
> —— 「My AI Adoption Journey」（2026）、harness engineering の定義

> "I don't want to run agents for the sake of running agents."
> —— 「My AI Adoption Journey」（2026）

> "I'm a software craftsman that just wants to build stuff for the love of the game."
> —— 「My AI Adoption Journey」（2026）

> "This blog post was fully written by hand, in my own words."
> —— 「My AI Adoption Journey」（2026）

> "good AI drivers are experts in their domains and utilize AI as an assistant, not a replacement"
> —— 「Vibing a Non-Trivial Ghostty Feature」（2025）

> "I'm not shipping code I don't understand."
> —— 「Vibing a Non-Trivial Ghostty Feature」（2025）。趣旨は「解けても理解できなければ戻す」

> "AI is no longer the solution; it is a liability."
> —— 「Vibing a Non-Trivial Ghostty Feature」（2025）、壁にぶつかった局面の判断

> "The most effective way to build software and get massive adoption is no longer high quality mainline apps but via building blocks"
> —— 「The Building Block Economy」（2026）

> "I endeavor to always have an agent doing something at all times. While I'm working, I want an agent planning. If they're coding, I want to be reviewing."
> —— The Pragmatic Engineer インタビュー（書き起こし経由の本人発言、二手）

## 言い換え（引用ではなく、本人の説明の要約）

- 道具の採用は3期を通る — 非効率な時期、及第の時期、そしてワークフローと人生を変える発見の時期。最初の2期は、大抵は自分を強制して通るしかない（「My AI Adoption Journey」2026）
- エージェントの定義は「チャットできて、外部の振る舞いをループで呼び出せるLLM」。最低限、ファイルを読む・プログラムを実行する・HTTPリクエストを送る能力が要る（同上 2026）
- 効率の一部は「いつエージェントに手を伸ばさないか」を知ることから来る。失敗しそうな仕事にエージェントを使うのは大きな時間の無駄で、それを避けられる知識自体が節約になる（同上 2026）
- 終業エージェントの狙いは「持っている時間で多くやる」ではなく「持っていない時間で多くやる」こと。翌朝のウォームスタートが報酬（同上 2026）
- 後始末（cleanup）は重要だ。うまく後始末するにはコードをかなり理解している必要があり、それがAI生成コードの盲目的な受け入れを防ぐ。整って文書化されたコードは、将来のエージェントセッションの出来も良くする（「Vibing a Non-Trivial Ghostty Feature」2025）
- AIは穴埋め（fill-in-the-blank）が非常に得意。説明的な関数名・引数・TODOコメントで骨組みを作る型は、自分の常用パターンの一つ（同上 2025）
- セッションの最後の質問は常に「他に何を見落としているか」。コードは書かせず、oracle に相談させる（同上 2025）
- 部品（building blocks）自体は高品質で堅牢で、よく文書化されていなければならない。接着する側（AIと人間）の量が増えるほど、部品の品質が効く（「The Building Block Economy」2026）

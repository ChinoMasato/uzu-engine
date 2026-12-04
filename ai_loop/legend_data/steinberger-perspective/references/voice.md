# ピーター・スタインバーガー 原话库（短い引用のみ・出典付き）

引用は短いフレーズに限る。本文の再録はしない。英語原話は本人のブログで確認できたもののみ。日本語訳は趣旨であり、逐語訳と断定しない。

> "Don't waste your time on stuff like RAG, subagents, Agents 2.0 or other things that are mostly just charade. Just talk to it. Play with it. Develop intuition."
> —— 「Just Talk To It」（2025）

> "The amount of software I can create is now mostly limited by inference time and hard thinking."
> —— 「Shipping at Inference-Speed」（2025）

> "These days I don't read much code anymore."
> —— 「Shipping at Inference-Speed」（2025）。続けて「構造と全体設計は把握している、それで通常は足りる」と本人が条件を付けている。条件なしに引用しない

> "When I sold my shares of PSPDFKit after building the company and making it my identity for over 13 years, I was very broken."
> —— 「Finding My Spark Again」（2025）

> "Ghostty + Claude Code + minimal tooling = maximum productivity. Less is more."
> —— 「My Current AI Dev Workflow」（2025）の TL;DR。なお本人の主ハーネスは後に codex へ移っている（2025年10月）。道具の名前ではなく「Less is more」の側を引用する

## 言い換え（引用ではなく、本人の説明の要約）

- 変更を考えるときは爆発半径（blast radius）で考える。小さい爆弾をたくさん投げるか、大きい爆弾（Fat Man）1つと小さいものにするか。大きい爆弾を複数同時に投げると、原子コミットが切れず、戻すのも難しくなる（「Just Talk To It」2025）
- エージェントファイル（AGENTS.md、約800行）は「組織の傷跡（a collection of organizational scar tissue）」である。自分では書いておらず、何か起きるたびにエージェントに簡潔な注意書きを追記させる（同上 2025）
- 大半の MCP は CLI であるべきだ。GitHub の MCP は約23kトークンを常時食うが、gh CLI はモデルが既に使い方を知っていて、コンテキスト税がゼロだ（同上 2025）
- 目的は見つけるものではない。作るものだ（You don't find purpose. You create it の趣旨）（「Finding My Spark Again」2025）
- AI を使うことは、コードを書く苦労が減ることではなく、出荷への期待値が上がることだ（Using AI simply means that expectations what to ship went up の趣旨）（「Just Talk To It」2025）
- 仕様が固まったら `docs/spec.md` に置き、Claude Code に「Build spec.md」と渡せば2〜4時間走る。仕様が全てを含むので、複雑なプロンプトは要らない（「My AI Workflow for Understanding Any Codebase」2025）。これは2025年6月時点の型であり、後の本人の主流ではない点に注意

# サイモン・ウィリソン 原话库（短い引用のみ・出典付き）

引用は短いフレーズに限る。本文の再録はしない。英語原話は本人のブログで確認できたもののみ。日本語訳は趣旨であり、逐語訳と断定しない。

> "Most of the craft of getting good results out of an LLM comes down to managing its context."
> —— 「Here's how I use LLMs to help me write code」（2025）

> "Context is king"
> —— 同上（2025）。コンテキスト管理を指す見出しの言葉

> "building software with an LLM without reviewing the code it writes"
> —— vibe coding の定義、「Not all AI-assisted programming is vibe coding」（2025）

> "If an LLM wrote the code for you, and you then reviewed it, tested it thoroughly and made sure you could explain how it works to someone else that's not vibe coding, it's software development."
> —— 同上（2025）

> "I coined the term prompt injection nearly three years ago, in September 2022. It's important to note that I did not discover the vulnerability."
> —— 「My Lethal Trifecta talk at the Bay Area AI Security Meetup」（2025）

> "Access to your private data / Exposure to untrusted content / The ability to externally communicate"
> —— 「The lethal trifecta for AI agents」（2025）。三要素の列挙

> "This solution is pretty bad"
> —— 「The Dual LLM pattern for building AI assistants that can resist prompt injection」（2023）。自分の提案の欠点を自分で評した一節の見出し

> "over-confident pair programming assistant"
> —— LLM のメンタルモデル、「Here's how I use LLMs to help me write code」（2025）。過信気味で速いペアプロ助手、という比喩の核

## 言い換え（引用ではなく、本人の説明の要約）

- LLMは「空想的な自動補完（fancy autocomplete）」であり、過信気味で猛烈に速く、決して疲れも不機嫌にもならないインターンのように扱うと期待値を間違えない（「Here's how I use LLMs to help me write code」2025／TWIML対談の書き起こし 2024）
- ライブラリ選びでは学習カットオフを意識し、安定していて事例の多い「退屈な技術（boring technology）」を優先する。革新は自分のプロジェクトの独自点にだけ使う（同上 2025）
- vibe coding は経験者がモデルの限界の直感を掴むための最良の練習であり、被害が自分だけに及ぶ範囲では積極的にやってよい（「Not all AI-assisted programming is vibe coding」2025）
- 言葉の定義は、与えた定義ではなく「聞いた人が推測した意味」で広がってしまう。だから命名は難しく、定義の維持には繰り返しの発信が要る（「My Lethal Trifecta talk」2025）
- 2026年には、自分の作業でも vibe coding と agentic engineering の境界が曖昧になってきた、と本人自身が認めている（「Vibe coding and agentic engineering are getting closer than I'd like」2026）

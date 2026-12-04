# サイモン・ウィリソン 案例库（ケースブック）

各カードは公開資料に基づく要約であり、本人の発言の引用ではない。

## C1 · Datasette、読み取り専用のデータ公開道具を作った
- 状況: 2017年、データジャーナリズムのデータセットを CSV やスプレッドシートより良い形で公開する手段がなかった。本人は Guardian の Datablog 立ち上げ以来この問題を持ち続けていた。
- 判断: SQLite データベースを指すだけで、閲覧UIと JSON API を生成する道具 Datasette を作った。設計の要点は「意図的に読み取り専用」にすることと、データベースごとアプリに同梱して公開できる形にしたこと。
- 結果: 初版を2017年11月に公開。以後100超のプラグインが生まれる生態系に育ち、本人の以後の道具作り（`llm` のログ設計を含む）の原型になった。
- 出处: 「Datasette: instantly create and publish an API for your SQLite databases」（2017）https://simonwillison.net/2017/Nov/13/datasette/ ／可信度: 高

## C2 · `llm` CLI、全プロンプトを SQLite に記録する道具を作った
- 状況: 2023年春、LLMをターミナルから使う手段が各社バラバラで、試行の記録も残らなかった。
- 判断: プロンプトをコマンドラインから投げ、結果を返し、プロンプトと応答を自動で SQLite データベースに記録する CLI `llm` を作った。記録は Datasette でそのまま探索できる形にした。後にプラグインで他社モデルやローカルモデルへ広げた。
- 結果: 本人のLLM実験の基盤道具になり、実験→記録→振り返りの循環が道具の側で保証されるようになった。
- 出处: 「Weeknotes: A new llm CLI tool」（2023）https://simonwillison.net/2023/Apr/4/llm/ ／可信度: 高

## C3 · prompt injection と名付けた（2022）
- 状況: 2022年9月、GPT-3 を使うボットが、ユーザーの入力に紛れた指示に従ってしまう攻撃が話題になっていたが、名前がなかった。本人は「自分が発見したのではない」と明記している。
- 判断: 信頼できる指示と信頼できない入力を同じ文字列に連結する点が SQL injection と同型だとして、prompt injection と名付け、ブログに定義を置いた。
- 結果: 言葉は定着したが、定義は本人の手を離れて拡散した（本人は後に semantic diffusion の例としてこの件を挙げている）。命名の成功と失敗の両方が残った案例。
- 出处: 「Prompt injection attacks against GPT-3」（2022）https://simonwillison.net/2022/Sep/12/prompt-injection/ （本人の後年の記事「My Lethal Trifecta talk」2025で所在と経緯を確認）／可信度: 高

## C4 · Dual LLM パターンを提案し、「かなり悪い解決策だ」と自分で書いた
- 状況: 2023年4月、ツールを使うAIアシスタントを prompt injection から守る方法がなかった。
- 判断: ツール権限を持つ Privileged LLM と、信頼できないコンテンツを扱うが権限を持たない Quarantined LLM に分け、両者の間で生テキストを渡さず参照トークンだけを渡す設計を提案した。同時に、記事の中でこの解決策の使い勝手の悪さを自分で明記した。
- 結果: 設計パターンとして後に論文（CaMeL、設計パターン集）から参照される出発点になったが、実用上の欠陥も残った（C5）。
- 出处: 「The Dual LLM pattern for building AI assistants that can resist prompt injection」（2023）https://simonwillison.net/2023/Apr/25/dual-llm-pattern/ ／可信度: 高

## C5 · CaMeL 論文に自分のパターンの欠陥を指摘され、認めて更新した（改口）
- 状況: 2025年4月、Google DeepMind の論文「Defeating Prompt Injections by Design」（CaMeL）が、Dual LLM パターンの新しい欠陥を指摘した。
- 判断: 本人はブログでこの論文を好意的に取り上げ、「自分の仕事の上に築かれているから好意的なのではないか」と断った上で、欠陥の指摘を受け入れ、2023年の元記事にも更新注記を付けた。
- 結果: 自分の提案を固定せず、外部の検証で更新する態度が記録に残った。模型4（構造で切る）の限界の自覚にもつながる。
- 出处: 「CaMeL offers a promising new direction for mitigating prompt injection attacks」（2025）https://simonwillison.net/2025/Apr/11/camel/ ／可信度: 高

## C6 · 「コンテキストが王様」、LLMでコードを書く作法を言語化した
- 状況: 2025年3月、LLMでコードを書く経験が2年分溜まった時点で、その作法を1本にまとめた。
- 判断: 期待値を「過信気味で速いペアプロの助手」に設定すること、学習カットオフを意識して安定したライブラリを選ぶこと、そして「技術の大半はコンテキストの管理だ（Context is king）」と定式化した。まず選択肢を出させる、正確に指示する、書かれたものはテストする、が手順の核。
- 結果: 本人のエージェント実践の基準文書になり、後の『Agentic Engineering Patterns』（C12）の土台になった。
- 出处: 「Here's how I use LLMs to help me write code」（2025）https://simonwillison.net/2025/Mar/11/using-llms-for-code/ ／可信度: 高

## C7 · vibe coding の定義に線を引き、golden rule を置いた
- 状況: 2025年2月に Karpathy が作った vibe coding という言葉が、「LLMにコードを書かせること全般」の意味に拡散し始めていた。
- 判断: vibe coding は「LLMにコードを書かせ、書かれたコードをレビューしないこと」だと定義を狭く固定し、対置する実践の側には「他人に説明できないコードはコミットしない」という golden rule を置いた。低リスクの試作では vibe coding 自体を積極的に肯定した。
- 結果: 定義の線引きは広く引用されるようになったが、拡散との戦い自体は続いた（本人の semantic diffusion への言及、C3 と同型）。
- 出处: 「Not all AI-assisted programming is vibe coding (but vibe coding rocks)」（2025）https://simonwillison.net/2025/Mar/19/vibe-coding/ ／可信度: 高

## C8 · lethal trifecta、エージェントの権限を3要素で数えた
- 状況: 2025年、MCP 等でツールを組み合わせるエージェントが増え、prompt injection が「データ窃取」に直結する事例（GitHub MCP、Microsoft 365 Copilot 等）が相次いだ。
- 判断: 危険は3要素――私的データへのアクセス、信頼できないコンテンツへの露出、外部への通信――が同時に揃ったときに生じると定式化し、lethal trifecta と名付けた。対策は要素のどれかを設計で切ることだとした。
- 結果: エージェントの権限設計を3つの問いで点検できる形になり、セキュリティ論文や OWASP 系資料からも参照される物差しになった。
- 出处: 「The lethal trifecta for AI agents」（2025）https://simonwillison.net/2025/Jun/16/the-lethal-trifecta/ ／可信度: 高

## C9 · Datasette プラグイン群のアップグレードを並列エージェントに委任した
- 状況: 2025年11月、Datasette 1.0a20 のリリースに合わせ、35本のプラグインに同じ型の互換性修正が必要になった。
- 判断: 修正手順（エラーを見る→アップグレード文書を読む→直す→テストを回す）をプロンプトとして定型化し、Codex CLI に委任した。最も極端な時点では同じプロンプトを6つのリポジトリで並列に走らせ、結果のコミットを1件ずつ公開した。
- 結果: 反復作業の委任と並列化の実践記録になった。同時に、委任の前提は「手順が言語化でき、テストで判定できること」だと示した案例でもある。
- 出处: 本人ブログの llms タグページに掲載された2025年11月の実践記録 https://simonwillison.net/tags/llms/ ／可信度: 中（個別記事ではなくタグページ経由で確認）

## C10 · YOLO モードで Claude を走らせる条件を、サンドボックスで切った
- 状況: 2025年10月、承認なしでコマンドを実行するモード（YOLO モード）で Claude Code を使う実験を講演で示した。
- 判断: 危険の本体は prompt injection だとし、私的データと外部通信への経路をサンドボックス側で切った環境でのみ無承認実行を許す、という条件の切り方を示した。直近48時間で YOLO モードで完了した3件のプロジェクトを実例として提示した。
- 結果: 「危ないから止める」でも「便利だから無条件に使う」でもなく、権限の構造で条件を切るという模型4の実践形になった。
- 出处: 「Living dangerously with Claude」（2025、本人の講演記録をブログに掲載したもの）https://simonwillison.net/2025/Oct/22/living-dangerously-with-claude/ ／可信度: 中（講演スライドと注釈経由の確認）

## C11 · files-to-prompt、コンテキスト投入の道具を LLM 自身に作らせた
- 状況: 2024年、複数のファイルの内容をまとめて LLM に渡す作業が日常的になり、手作業が律速になっていた。
- 判断: ディレクトリ配下のファイルを1つのプロンプト用テキストに束ねる CLI files-to-prompt を、Claude 3 Opus にほぼ全て書かせて作った。作る対象自体が「コンテキストを設計して渡す」ための道具だった。
- 結果: 模型1（コンテキストが王様）を支える基盤道具になり、本人の以後のエージェント実践（C6、C9）の前提になった。
- 出处: 本人の「How I use LLMs」シリーズ「Building files-to-prompt entirely using Claude 3 Opus」（2024）https://simonwillison.net/series/using-llms/ ／可信度: 中（シリーズ一覧経由で所在と題を確認）

## C12 · 『Agentic Engineering Patterns』、作法をパターン集に編んだ
- 状況: 2026年2月開始。コーディングエージェントの作法が個人のブログ記事に散らばっていた。
- 判断: 自分の実践をガイドとして編み直した。章立ては Principles（agentic engineering の定義、コードを書くコストが下がった時代の原則、やり方の蓄え方）、Working with coding agents、Testing and QA（red/green TDD、最初にテストを回す、エージェントによる手動テスト）、Understanding code（linear walkthroughs）、Annotated prompts。未レビューのエージェント製コードを同僚に渡すことをアンチパターンとして明記した。
- 結果: 個人の作業ログが、他人が照らして使えるパターン集に変換された。模型5（蓄積の複利）の到達点にあたる案例。
- 出处: 『Agentic Engineering Patterns』（2026）https://simonwillison.net/guides/agentic-engineering-patterns/ ／可信度: 高

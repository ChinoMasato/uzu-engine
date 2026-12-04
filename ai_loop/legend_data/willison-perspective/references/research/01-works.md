# 著作・作品の路（01-works）

調査日: 2026-12-04。本人のブログ（simonwillison.net）と自作ツールを正とする。

## 道具（作品）
- Datasette（2017-）: SQLite データベースの閲覧UIと JSON API を生成する読み取り専用の公開道具。初出は本人のブログ「Datasette: instantly create and publish an API for your SQLite databases」（2017-11-13）。100超のプラグイン生態系に成長。
- `llm` CLI（2023-）: コマンドラインから LLM にプロンプトを投げ、全プロンプトと応答を SQLite に記録する道具。初出は「Weeknotes: A new llm CLI tool」（2023-04-04）。後にプラグイン機構で他社・ローカルモデルへ拡張。
- files-to-prompt（2024）: ファイル群を1つのプロンプト用テキストに束ねる CLI。Claude 3 Opus にほぼ全て書かせて作ったことが本人のシリーズ記事で記録されている。
- TIL 集／tools 群: 小さい学びと小さい道具を継続公開する形式そのものが作品にあたる。

## 書き物（基準文書）
- 「Here's how I use LLMs to help me write code」（2025-03-11）: LLMでコードを書く作法の総括。Context is king、過信気味の助手というメンタルモデル。
- 「Not all AI-assisted programming is vibe coding (but vibe coding rocks)」（2025-03-19）: vibe coding の定義と golden rule。
- 『Agentic Engineering Patterns』（2026-開始）: 上記をパターン集に編み直したガイド。Principles／Working with coding agents／Testing and QA（red/green TDD、first run the tests）／Understanding code／Annotated prompts の構成（本人のガイド目次で確認）。

## セキュリティの書き物
- 「Prompt injection attacks against GPT-3」（2022-09-12）: 用語の命名と定義。
- 「The Dual LLM pattern for building AI assistants that can resist prompt injection」（2023-04-25）。
- 「The lethal trifecta for AI agents」（2025-06-16）。
- 「CaMeL offers a promising new direction for mitigating prompt injection attacks」（2025-04-11）: 自分のパターンの欠陥の受容を含む。

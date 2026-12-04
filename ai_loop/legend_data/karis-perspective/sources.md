# Brian Karis 視点スキル — 出典一覧（sources）

调研时间：2026-12-04。すべて公開資料。URL は調査時に検索結果から確認できたものを verbatim で記載する。確認できない発言は引用していない。

## 一手資料（本人の著作・講演・発言）

1. **Real Shading in Unreal Engine 4** — Brian Karis, Epic Games。SIGGRAPH 2013 Physically Based Shading コースノート。
   - https://cdn2.unrealengine.com/Resources/files/2013SiggraphPresentationsNotes-26915738.pdf
   - 内容: UE4 の PBR 設計目標（性能／少パラメータ／光源間の一貫性／破綻しにくさ）、D・F・G 各項の検算、split-sum による IBL。案例 C1 の正本。

2. **High Quality Temporal Supersampling** — Brian Karis。SIGGRAPH 2014 講演スライド（文脈として GDC 2013 の UE4 レンダラにも言及）。
   - https://archive.org/download/random-papers14/High%20Quality%20Temporal%20Supersampling%20%28SIGGRAPH%202014%29.pdf
   - 内容: Temporal AA の設計、ジッター（Halton(2,3)）、指数移動平均、トーンマッピング前後での蓄積、"Temporal AA is a firewall"。案例 C2 の正本。参考文献として本人のブログ Tone Mapping [Karis13] を明示。

3. **Tone Mapping** — Brian Karis、本人のブログ Graphic Rants（2013-12）。
   - TAA 講演スライドの参考文献表記: http://graphicrants.blogspot.com/2013/12/tone-mapping.html
   - 内容: 輝度重み付けによる彩度保持。案例 C4。

4. **Unreal Engine 5 発表デモ「Lumen in the Land of Nanite」** — Epic Games 公式（2020-05-13、PS5 実機）。Brian Karis（Technical Director of Graphics）と Jerome Platteaux が解説。
   - 報道経由で確認した本人の提示内容: 10億超のソースジオメトリ／約2,000万の描画トライアングル、Megascans 映画用アセット（約100万 triangles／個、8Kテクスチャ）、33M triangles の像、ライトマップベイク無しの完全動的照明。案例 C5。
   - 傍証報道: https://www.digitaltrends.com/gaming/unreal-engine-5-demo-reveal/ ／ https://www.fanatical.com/en/blog/watch-epic-games-unreal-engine-5-demo-playstation-5

5. **Nanite: A Deep Dive** — Brian Karis, Rune Stubbe, Graham Wihlidal。SIGGRAPH 2021 Advances in Real-Time Rendering in Games コース。
   - https://archive.org/download/random-papers14/Nanite_A%20Deep%20Dive%20%282021%29.pdf
   - 内容: 仮想化の夢と現実、ボクセル案の棄却、クラスタDAG、ソフトウェアラスタライザ、VisBuffer、ストリーミング、実測内訳、未対応リスト。案例 C6 の正本。

6. **Journey to Nanite** — Brian Karis。High Performance Graphics 2022 基調講演スライド。
   - https://highperformancegraphics.net/slides22/Journey_to_Nanite.pdf
   - 内容: Moana データセット実演（146M unique / 164B instanced triangles、RTX 3080、40fps超）と留保（ptex・曲線・ローカルライト未対応）、発明の過程、Hamming への引用。案例 C7 の正本。

7. **Building the Open Metaverse ポッドキャスト「Populating the Metaverse with High-Quality Content」** — Brian Karis 本人の発言記録（書き起こし）。
   - https://www.buildingtheopenmetaverse.org/episodes/populating-the-metaverse
   - 内容: 経歴、仮想テクスチャの自作経験、予算からの解放とアーティストの反応。案例 C8 の正本。

8. **Ask Unreal Anything: Rendering** — Epic 公式フォーラム（2022-06-15）、BrianKaris 本人の投稿。
   - https://forums.unrealengine.com/t/ask-unreal-anything-rendering-june-15-2022-at-1pm-edt/577074?page=3
   - 内容: ハードウェアテッセレーションへの非投資の理由、Nanite 変位の研究状況（約束はしない旨）。案例 C9 の正本。

9. **SSR に関するフォーラム解説** — Brian Karis の発言（Epic 公式フォーラム他スレッドへの引用転載で確認、2014）。
   - https://forums.unrealengine.com/t/lights-and-shadows-problems/289079/7
   - 内容: SSR は原始的だが速い画面空間レイトレーシングであり、滲みは構造的帰結。案例 C3。

## 二手資料（帰属・傍証の確認用）

- **Lumen: Real-time Global Illumination in Unreal Engine 5** — Daniel Wright, Krzysztof Narkowicz, Patrick Kelly ら、SIGGRAPH 2022 Advances in Real-Time Rendering。Lumen の詳細設計の主著者が Karis でないことの確認に使用。本スキルでは Lumen を Karis 一人の成果として扱わない。
- Radiance Caching for Real-Time GI（SIGGRAPH 2021、Daniel Wright）— Lumen final gather の帰属確認用。
- Stochastic Screen-Space Reflections（SIGGRAPH 2015）は Tomasz Stachowiak（Frostbite）の発表であり、Karis の業績として扱わない（混同しやすいため明記）。
- Nanite の解説記事群（VR & AR Wiki、nomicon 等）— 用語と数値の照合用。一手資料と矛盾する場合は一手を優先した。

## 資料の厚さの自己評価

- 厚い: Nanite（講演スライド2本＋ポッドキャスト書き起こし）、UE4 PBR（コースノート全文）、TAA（講演スライド）。
- 中程度: UE5 発表デモ（本人の解説は報道経由の確認が中心）、フォーラム投稿（本人の一次発言だが短文）。
- 薄い／未精読: Graphic Rants ブログ連載の後年の記事（Nanite テッセレーション等）、GDC 講演動画の逐語。案例には含めていない。

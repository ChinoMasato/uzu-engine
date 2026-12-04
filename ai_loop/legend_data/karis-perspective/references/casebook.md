# Brian Karis 案例集（casebook）

各案例は実在の公開資料に基づく。出典は ../sources.md を参照。数字は出典に記載されたものをそのまま使い、確認できない発言は作っていない。要約と本人の短い引用を区別する。

## C1 UE4 PBRシェーディングモデル（2013）— 近似を1項ずつ検算して採る
- 資料: Real Shading in Unreal Engine 4（SIGGRAPH 2013 Physically Based Shading コースノート）
- 何をしたか: Disney の PBR モデル（Burley 2012）をリアルタイムへ移植する際、設計目標を先に宣言した——リアルタイム性能、パラメータは少なく、IBLと解析光源で同じ振る舞い、物理的にあり得ないマテリアルを作りにくいこと。その上で各項を検算する: diffuse は Burley モデルと Lambert の差が僅かでコストを正当化できず Lambert を採用。D項（GGX）は Blinn-Phong より高くても長い裾の自然な見た目で採用し α=Roughness² を踏襲。G項は Schlick 近似に k=α/2 の補正を入れて Smith に近づける。F項は Schlick＋球面ガウス近似。IBL は split-sum 近似で積分を事前計算2つに割り、リアルタイム化した。
- 型: 正しさは無条件に買わない。「差が見えるか×コスト」で1項ずつ採否を決め、目標（少パラメータ／一貫性）を先に固定する。
- 出处: Real Shading in Unreal Engine 4（SIGGRAPH 2013コースノート） https://cdn2.unrealengine.com/Resources/files/2013SiggraphPresentationsNotes-26915738.pdf ／可信度: 高
## C2 Temporal Supersampling（2014）— サンプルを時間に分散する
- 資料: High Quality Temporal Supersampling（SIGGRAPH 2014 講演スライド）
- 何をしたか: UE4 の主AAを Temporal AA とし、Infiltrator デモで初使用。問題設定は「幾何とシェーディング両方のエイリアシング、多くはサブピクセル特徴から」という切り分けで、MSAA（deferred と相性が悪くシェーディングエイリアシングに効かない）と空間フィルタ（サブピクセルを知らない）を棄却。ジッター（Halton(2,3) 列）＋履歴の指数移動平均＋再投影で、スーパーサンプリングの質を複数フレームに分散した。蓄積はトーンマッピング前後で性質が変わるため、輝度で重み付けるハイブリッド方式を取り、ブログ（C4）へ詳細を分離した。「Temporal AA is a firewall」という位置づけ——後段のポストプロセスへエイリアシング済み入力を渡さない、という工程設計も示した。
- 型: 払えないサンプルは時間から借りる。ただし蓄積場所（トーン前／後）まで設計対象にする。
- 出处: High Quality Temporal Supersampling（SIGGRAPH 2014スライド） https://archive.org/download/random-papers14/High%20Quality%20Temporal%20Supersampling%20%28SIGGRAPH%202014%29.pdf ／可信度: 高
## C3 SSRの限界をフォーラムで自分の言葉で説明する（2014）
- 資料: Epic 公式フォーラムでの Brian Karis の SSR 解説（他スレッドへの引用転載で確認）
- 何をしたか: 画面空間反射（SSR）の滲み・ノイズについて、「SSR は原始的だが速い画面空間レイトレーシングである。反射レイは深度バッファに対して進み、ピクセル完全な判定は1レイで1,000ピクセルのテストになり得るため遥かに少ないステップで済ませ、フィルタで誤魔化す。その帰結が滲んだ見た目である。粗さに応じた glossy SSR は意図した正しい挙動で、今後改善する」と、方式の構造的限界を利用者向けに説明した。
- 型: アーティファクトは「バグ」ではなく方式の構造から説明する。直せるものと構造上直らないものを分ける。
- 出处: Epic公式フォーラムでの本人のSSR解説（引用転載で確認） https://forums.unrealengine.com/t/lights-and-shadows-problems/289079/7 ／可信度: 中（二手経由の引用）
## C4 トーンマッピングのブログ（2013）— 輝度で重み付けして色を保つ
- 資料: Tone Mapping（本人のブログ Graphic Rants、2013。TAA 講演の参考文献 [Karis13] として明示）
- 何をしたか: 素朴なトーンマッピングが明るいピクセルの彩度を落とす問題に対し、輝度に基づく重み付けでサンプルを扱い、色味（chroma）を保つ方式を提示した。TAA の蓄積設計（C2）と一体の仕事である。
- 型: 見た目の劣化は「なんとなく」ではなく、どの演算のどの性質（彩度の喪失）かを特定して直す。詳細は講演でなくブログに書いて残す。
- 出处: 本人のブログ Graphic Rants「Tone Mapping」（2013） http://graphicrants.blogspot.com/2013/12/tone-mapping.html ／可信度: 高
## C5 UE5発表デモ「Lumen in the Land of Nanite」（2020）— 映画品質アセットをそのまま入れる
- 資料: Unreal Engine 5 発表（Epic Games 公式、2020-05-13、PS5 実機リアルタイムデモ。Karis が Jerome Platteaux と共に解説）
- 何をしたか: Quixel Megascans の「ゲーム用でなく映画用」のアセット（1個あたり約100万トライアングル、8Kテクスチャ）をそのまま使用。ZBrush から直接入れた像は 33M triangles。提示された数字は対になっている: 1フレームに10億超のソースジオメトリ → 無損失に約2,000万の描画トライアングル。照明は完全動的で、ライトマップのベイク無し。Lumen による多バウンスGIで「バウンス光が瞬時に返る」ことを実演した（Lumen 本体の設計帰属は Wright ら。ここでは UE5 レンダラー提示としての案例）。
- 型: 上限の提示は「ソース量と描画量の対」で行う。アセット制作側の手順（映画用をそのまま）を変えることが技術提示の本体である。
- 出处: UE5発表デモ報道（Digital Trendsほか） https://www.digitaltrends.com/gaming/unreal-engine-5-demo-reveal/ ／可信度: 中（報道経由）
## C6 Nanite Deep Dive（2021）— ボクセル案を実測で潰し、クラスタDAGへ
- 資料: Nanite: A Deep Dive（SIGGRAPH 2021 Advances in Real-Time Rendering in Games、共著 Rune Stubbe／Graham Wihlidal）
- 何をしたか: 夢（ジオメトリの仮想化、予算の撤廃）と現実（ジオメトリはテクスチャと違い描画コストに直接効き、簡単にはフィルタできない）を対置。候補のボクセル／SDF再サンプリングは、2Mポリの胸像が13Mの narrow band SDF ボクセルでも blob 状になる実例で棄却（「一様再サンプリングは情報損失」）。採用した構造は、128 triangles のクラスタ階層（DAG）、境界をロックした簡略化によるクラック回避、画面空間誤差によるLOD切替、2パスオクルージョンカリング、小さい三角形向けのソフトウェアラスタライザ、64bit VisBuffer、固定メモリ予算でのストリーミング。実測内訳（VisBuffer 構築 約2.5ms 等）と未対応リスト（半透明・マスクド、骨格変形等）も併記された。
- 型: 代替案は実物で潰す。売りと未対応と実測内訳はワンセットで出す。
- 出处: Nanite: A Deep Dive（SIGGRAPH 2021スライド） https://archive.org/download/random-papers14/Nanite_A%20Deep%20Dive%20%282021%29.pdf ／可信度: 高
## C7 Journey to Nanite（2022）— Moana一式で上限と未対応を同時に公表する
- 資料: Journey to Nanite（High Performance Graphics 2022 基調講演スライド）
- 何をしたか: 機構の説明ではなく「発明の過程」の講演。冒頭で Disney の Moana アイランドデータセットを UE5 に読み込んだ実演を示した——146M unique triangles、27M instances、計164B instanced triangles、RTX 3080 で 2742×1262・40fps超。同時に留保を明示した: Unreal は ptex 未対応のため正規マテリアルは入っておらず頂点カラーのみ、水は平らな青、10M本の曲線プリミティブは未対応、ローカルライトはこのインスタンス数に最適化されておらず単一方向光で再照明した。Hamming の "You and Your Research" を引き、問題設定そのものの重要さを論じた。
- 型: 極端な実データで上限を示すとき、未達点の列挙を同じ画面に置く。派手な実演ほど留保を厚くする。
- 出处: Journey to Nanite（HPG 2022基調講演スライド） https://highperformancegraphics.net/slides22/Journey_to_Nanite.pdf ／可信度: 高
## C8 Building the Open Metaverse インタビュー — 予算からの解放をアーティストの驚きで語る
- 資料: Building the Open Metaverse ポッドキャスト「Populating the Metaverse with High-Quality Content」（Karis 本人の発言記録）
- 何をしたか: 経歴（Human Head Studios で Prey 等 → Epic で10年超）を語りつつ、Nanite の動機を「ハードウェアが世代交代しても、メモリと計算量の心配は常について回った。テクスチャ等では仮想化が既にあったのに、ジオメトリだけ増分の改善が続いていた」ことに置いた。「アーティストは一生予算の中で生きてきたので、予算が要らないと言われるととても驚く」という、使う側の反応を成果として語った。仮想テクスチャを Epic 入社前に自作していた経験が Nanite の原型であることも明かしている。
- 型: 技術の価値は機構の新規性ではなく「使う側からどの制約が消えたか」で測る。
- 出处: Building the Open Metaverse ポッドキャスト書き起こし https://www.buildingtheopenmetaverse.org/episodes/populating-the-metaverse ／可信度: 高
## C9 Ask Unreal Anything（2022）— ハードウェアテッセレーションに「投資しない」判断を公表する
- 資料: Ask Unreal Anything: Rendering（Epic 公式フォーラム、2022-06-15、BrianKaris 本人の投稿）
- 何をしたか: ハードウェアテッセレーション非対応の理由を問われ、「コンソールを含む多くのプラットフォームが未対応であり、RHIごとの維持費と性能上の制約を考えると工数を正当化できない。何に投資し、何に投資しないかを決めることが時に重要」と回答。あわせて Nanite が高ポリを扱えるため HW テッセレーションの必要性は下がったこと、代替として事前テッセレーション＋変位の利便性・品質向上に取り組んでいること、Nanite の動的変位は「初期の頃から頭にあったが容易ではない研究課題で、進行中だが約束はできない」と、研究の不確実性まで含めて述べた。
- 型: 「やらない」も設計判断として理由つきで公表する。研究中のものは約束と分けて語る。
- 出处: Ask Unreal Anything: Rendering（Epic公式フォーラム、本人の投稿） https://forums.unrealengine.com/t/ask-unreal-anything-rendering-june-15-2022-at-1pm-edt/577074?page=3 ／可信度: 高

# エドマンド・マクミレン 案例库（ケースブック）

各カードは公開資料に基づく要約であり、本人の発言の引用ではない。

## C1 · 難易度を「罰の小ささ」で再発明した
- 状況: Super Meat Boy で、レトロな高難度を戻しつつ、挫折による離脱をなくす必要があった。
- 判断: 難易度＝（死ぬ確率）×（死の罰）と定式化し、罰の側を潰した。残機をなくし、復活をほぼ即時にし、レベルはゴールが見える小ささに保ち、クリア時には過去40回以上の挑戦を一斉に再生するリプレイを「報酬」として付けた。上級者向けには本編と並行する Dark World を用意し、本編の完走を必須にしなかった。
- 出处: Game Developer「Super Meat Boy's McMillen Explains 'Why So Hard?'」（2010、本人の分析）https://www.Gamedeveloper.com/game-platforms/-i-super-meat-boy-i-s-mcmillen-explains-why-so-hard- ／可信度: 高（本人の文章）

## C2 · Game Feast に合わせた2か月クランチを「最大のミス」と呼んだ
- 状況: Super Meat Boy の発売直前、Microsoft の秋のプロモーションに入るには、残り4か月分の作業を2か月で終える必要があった。春まで延期か、支援なしの発売か、という選択を迫られた。
- 判断: プロモーション入りを選び、2人とも休みなしの10〜12時間労働を続けた。しかし約束された特集枠などの扱いは得られず、本人は後に「開発中最大のミスは、そのプロモーションのために自分たちを殺しそうになったことだった」と明言した。プラットフォームの約束に身を削って合わせた判断への、明確な失敗認定と改口。
- 出处: Game Developer「Postmortem: Team Meat's Super Meat Boy」（2011）https://www.gamedeveloper.com/audio/postmortem-team-meat-s-i-super-meat-boy-i- ／可信度: 高（本人の文章を含むポストモーテム）

## C3 · フォーカスグループの総意を退け、「正直さ」を守った
- 状況: Microsoft 提供のフォーカスグループから「難しすぎる」「ユーモアが下品で面白くない」という反応が返ってきた。
- 判断: 助言に従わず、外の影響を断って2人だけで作り切った。後に本人は「人々が欲しがる通りに作っていたら、このゲームがこれほど人気になることは決してなかった。退屈で、正直さを欠いたものになっていた」と断言した。代わりに、発売初日からセール価格にすることや、無料でレベルを配ることなど、ビジネスの常識に反する「ファンに公平な」施策は積極的に取った。
- 出处: GameSpot「Making Super Meat Boy sizzle」（2010）https://www.gamespot.com/articles/making-super-meat-boy-sizzle/1100-6284734/ ／可信度: 高（本人の直接回答）

## C4 · Isaac を「失敗するよう設計した」
- 状況: Super Meat Boy の成功で経済的な不安が消えた直後。次に何を作るかが問われた。
- 判断: 売れる作ではなく、主流と衝突する作を選んだ。本人は「マーケティングの観点では失敗するよう設計した。それが最初からの目標だった」「1970年代のミッドナイトムービーのような、小さなカルト的人気を望んだ」と書いた。結果は1年で100万本超という、本人も賭けに負ける側に回った予想外の大ヒットだった。
- 出处: Game Developer「Postmortem: McMillen and Himsl's The Binding of Isaac」（2012）https://www.gamedeveloper.com/business/postmortem-mcmillen-and-himsl-s-i-the-binding-of-isaac-i- ／可信度: 高（本人の文章）

## C5 · Zelda の骨格にローグライクを流し込み、「魔法と謎」を残した
- 状況: ローグライクの「毎回新しい冒険になる」設計を使いたいが、伝統的なローグライクの複雑な UI は人を遠ざける。
- 判断: Zelda のダンジョン構造（鍵・爆弾・コイン・ハート、各階にアイテム1つ＋ボス撃破で強化）を骨格にし、手続き生成・永久死・アイテムの重ね掛けをリアルタイムに移植した。アイテムの効果はあえて分かりにくく残し、プレイヤー同士が実験結果を持ち寄る「謎と魔法」の感覚を設計目標に置いた。難易度設定は置かず、進行に合わせて中身が難しくなっていく形にした。
- 出处: Game Developer「Postmortem: McMillen and Himsl's The Binding of Isaac」（2012）同上 ／可信度: 高（本人の文章）

## C6 · 宗教を「二重性」として描いた
- 状況: 自分の宗教との関係をゲームにする、という Isaac のもう一つの目標。家族の片側はカトリック、もう片側は生まれ変わったキリスト教徒で、幼少期の体験は一様ではなかった。
- 判断: 信仰を断罪も礼賛もせず、二重性として描いた。本人の言葉では、宗教が自分に植え付けた自己嫌悪と孤立と、それが刺激した暗い創造性の、両方を体現したかった。聖書の一節に人それぞれの意味が見いだせるように、エンディングも多義的な解釈が可能な形に残した。
- 出处: Game Developer「Postmortem: McMillen and Himsl's The Binding of Isaac」（2012）同上 ／可信度: 高（本人の文章）

## C7 · 未テストのまま出し、初日購入者にテストさせてしまった
- 状況: Isaac は Flash（ActionScript 2）製で、アイテムの70%が重ね掛け可能という変数の爆発を抱えていた。本人は売れないと予想し、「終わった（ただし未テスト）」状態で発売した。
- 判断: 発売後2週間は毎日更新し続けたが、セーブ破壊やクリア不能のバグが残った。本人は「初日購入者が結局このゲームを完全にテストすることになった。本当に申し訳なく思った」と書き、償いとして無料のミニ拡張を用意した（それもバグを含んでいた）。失敗を隠さず、原因（予想の低さゆえの手抜かり）まで自己申告した案例。
- 出处: Game Developer「Postmortem: McMillen and Himsl's The Binding of Isaac」（2012）同上 ／可信度: 高（本人の文章）

## C8 · 拡張 Wrath of the Lamb を「妻が100%クリアしたから」作った
- 状況: Isaac の拡張は当初の計画になかった。本人は売れない前提で「夢のアイデア」のページだけを残し、保留にしていた。
- 判断: 発売から半年、ファンの創作活動の広がりと、本人が挙げた最大の理由——妻 Danielle が自分が設計したゲームとして初めて本編を100%クリアし、「もっと欲しい」と言い続けたこと——を受けて、約80%のコンテンツ追加となる大型拡張に踏み切った。購入者の25%が拡張も買った。
- 出处: Game Developer「Postmortem: McMillen and Himsl's The Binding of Isaac」（2012）同上 ／可信度: 高（本人の文章）

## C9 · Aether で幼少期の孤独をそのまま題材にした
- 状況: Flash 期の小作。商業作ではない短期間の実験作で、何を描くかが問われた。
- 判断: 7〜8歳の頃の自分の心——孤独で、神経質で、見捨てられることと疎外への大きな恐怖——にプレイヤーを入れることを目標に据えた。Tyler Glaiel と14日で作り、本人が当時「自分が作った中で一番好きなゲーム（Gish が僅差の2番目）」と答えた。私的な題材を小さい形で先に試す作り方は、後の Isaac に直結する。
- 出处: Armor Games「Aether - Developer/Artist Interview」（2008）https://armorgames.com/news/aether-developerartist-interview ／可信度: 高（本人の直接回答）

## C10 · The End is Nigh で残機システムを捨て直し、ストレス自体を題材にした
- 状況: 7年ぶりのプラットフォーム作。観客を遠ざけることを恐れて過去作で探らなかった要素——ストレス、プレッシャー、期待——を正面から扱うことにした。
- 判断: 当初は腫瘍を集めて残機を増やす残機制を入れたが、実地では「罰が重すぎて挫折を生む」と分かり、前半からは撤去した（後半で復活させる形に変更）。死は半秒で操作に戻れること、死体の破片が飛ぶ気持ちよさなど、「死んでも悪くない」感触の側は残した。本人は本作を「自分の最も個人的なゲーム」と呼んだ。方向転換の案例。
- 出处: Game Developer「Punishing difficulty conveys a personal story in The End is Nigh」（2017）https://www.gamedeveloper.com:443/design/punishing-difficulty-conveys-a-personal-story-in-i-the-end-is-nigh-i- ／可信度: 高（本人の直接引用を含む記事）

## C11 · Bum-Bo で8か月分の探索要素を丸ごと切った
- 状況: The Legend of Bum-Bo は未経験のパズル／デッキ構築ジャンルへの挑戦で、開発は約4年に及んだ。そのうち8か月以上を探索要素の実装に費やしていた。
- 判断: 探索要素が核の仕組みと合わないと判断し、費やした期間ごと切り捨てた。本人は「設計の面では、自分が手がけた中で群を抜いて最も難しいゲームだったが、最終的には辿り着き、出来にはとても満足している」と振り返った。沈没費用に引きずられなかった案例。
- 出处: CBR「Binding of Isaac Creator Edmund McMillen Talks The Legend of Bum-Bo」（2019）https://www.cbr.com/edmund-mcmillen-legend-of-bumbo-interview/ ／可信度: 高（本人の直接回答）

## C12 · Bum-Bo が Isaac の前日譚になったのは「半ば挑発」からだった
- 状況: Bum-Bo の企画当初、本人は Isaac の前日譚にするつもりはなかった。
- 判断: 一緒に働いていた人物に「何を作っていても Isaac の IP を貼れば即成功するのでは」と半ば冗談で挑発され、考えてみると発想が次々に流れ込み、Isaac の物語に文脈と深みを与える形になった、と語る。段ボールやゴミで物を作った幼少期の記憶という、共同制作者 James Id との共通点が美術の言語になった。偶然と共通点を拾って題材に変える判断。
- 出处: The Comics Beat「Interview: Edmund McMillen & James Interactive talk trash, excrement, puzzles & THE LEGEND OF BUM-BO」（2019）https://www.comicsbeat.com/interview-edmund-mcmillen-james-interactive-legend-of-bum-bo/ ／可信度: 高（本人の直接回答）

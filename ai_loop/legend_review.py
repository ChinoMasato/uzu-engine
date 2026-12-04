"""Legend-perspective game review (B-2301).

Reviews a game plan or work through the viewpoints of 54 legend
creators (Sakurai, Miyamoto, Horii, Miyazaki, Yoshida, Iwata,
Sakaguchi, Kojima, Yokoo, Nagoshi, Nomura, Tajiri, Masuda, ZUN,
Toby Fox, Mikami, Kamiya, Ueda, Matsuno, Howard, Newell,
Druckmann, Lake, Levine, Barone, McMillen, Pope, plus the game
composers Uematsu, Shimomura, Sugiyama and Mitsuda, three
lenses from outside games: Miyazaki Hayao (anime), Toriyama
(manga) and Csikszentmihalyi (psychology), four lenses on
documents and presentations themselves: Reynolds, Duarte,
Tufte and Feynman, and seven more lenses: Meier (game design),
Norman (usability), Carmack (engine technology), Karpathy
(AI development), Catmull (creative organisation), Munger
(judgement) and Graham (product making), three lenses on
visual expression in engines: de Jong, Faucher and Karis, three
lenses on marketing and promotion: Godin, Berger and Itoi, and
three lenses on AI-agent development practice: Willison,
Hashimoto and Steinberger). Each viewpoint is an imitation framework distilled from
that creator's PUBLIC materials (books, videos, talks, interviews)
by the Nuwa method -- it is NOT the person's own view or words, and
must never be quoted as such. That disclaimer is part of every
output this module builds.

Following the engine's two-way principle (BRIEFING, 2026-11-24),
the engine itself does not judge games: it deterministically
selects 2-4 viewpoints that fit the subject (genre affinity and
keyword hits, spread across the eight axes so the selection does
not skew), loads ONLY the selected viewpoints' data (token
economy: the 54 skills are never all read at once), and composes
the full review prompt verbatim (fixed mode, B-1327) for an AI to
execute. When the materials are too thin to judge, the result is
"insufficient" (判定不能) with the missing pieces named, instead
of a fabricated review.

Data: ai_loop/legend_data/ is a bundled COPY of the master skills
in ~/workspace/custom-skills/ (the 54 *-perspective folders, the
game-creator-perspectives hub and the legend-perspective-review
procedure). The master is the skills side; when a master skill is
updated, re-copy the folders into legend_data/ to sync (the file
sets must match; tests/test_legend_review.py pins the 54 names,
their axes and that every bundled SKILL.md loads). The review
procedure and the output template follow
legend_data/legend-perspective-review/SKILL.md.
Standard library only.
"""
import os

FORMAT = "uzu-game-review/1"
DATA_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "legend_data")

DISCLAIMER = ("この視点は本人の見解ではなく、公開資料から読み取った"
              "「考え方のクセ」を物差しにしたチェックです。")

AXES = ["design", "story", "people", "craft", "judgment", "visual",
        "marketing", "agent-dev"]
AXIS_NAMES = {
    "design": "遊びの設計を見る",
    "story": "物語と感情を見る",
    "people": "人と世界を作る",
    "craft": "作り方と続け方を見る",
    "judgment": "技術と判断を見る",
    "visual": "ビジュアル（UE／エンジン表現）を見る",
    "marketing": "広める（マーケティング／プロモーション）を見る",
    "agent-dev": "AIエージェント開発を見る",
}

# id -> (name, axis, what they watch, genre affinities, keywords)
# "watch" lines and the axis split are the hub's table
# (legend_data/game-creator-perspectives/SKILL.md); genre and
# keyword hints follow legend-perspective-review's selection guide.
PERSPECTIVES = [
    {"id": "sakurai", "name": "桜井政博", "axis": "design",
     "watch": "遊びの核は言語化できるか。リスクとリターンの配置、間口と奥行き、見せ方",
     "genres": ["アクション", "対戦", "パーティ", "格闘"],
     "keywords": ["リスク", "リターン", "駆け引き", "初心者", "上級者", "間口", "見せ方", "プレゼン", "核"]},
    {"id": "miyamoto", "name": "宮本茂", "axis": "design",
     "watch": "遊びの種は日常から来ているか。初めて触る人の顔が見えているか",
     "genres": ["アクション", "アドベンチャー", "パズル", "ファミリー"],
     "keywords": ["初めて", "日常", "入口", "説明なし", "直感", "家族", "子ども", "触って"]},
    {"id": "miyazaki", "name": "宮崎英高", "axis": "design",
     "watch": "難しさが達成感のために設計されているか。死とリトライに意味があるか",
     "genres": ["アクション", "ローグライク", "ソウルライク", "格闘", "探索"],
     "keywords": ["難易度", "難しい", "死", "リトライ", "達成感", "ボス", "手応え", "理不尽"]},
    {"id": "tajiri", "name": "田尻智", "axis": "design",
     "watch": "自分の体験から、集める・交換する遊びが生まれているか（資料薄）",
     "genres": ["RPG", "収集", "育成", "アドベンチャー"],
     "keywords": ["集める", "交換", "収集", "図鑑", "捕まえる", "体験"]},
    {"id": "horii", "name": "堀井雄二", "axis": "story",
     "watch": "導入で迷わせていないか。物語のレールに乗せて運べているか",
     "genres": ["RPG", "アドベンチャー", "ノベル"],
     "keywords": ["導入", "物語", "迷う", "チュートリアル", "序盤", "仲間", "町"]},
    {"id": "sakaguchi", "name": "坂口博信", "axis": "story",
     "watch": "物語の力でプレイヤーを最後まで連れていけるか",
     "genres": ["RPG", "ノベル", "アドベンチャー"],
     "keywords": ["物語", "ストーリー", "最後まで", "感動", "仲間", "別れ"]},
    {"id": "yokoo", "name": "横尾太郎", "axis": "story",
     "watch": "プレイヤーの心が一番動く瞬間から逆算して作れているか",
     "genres": ["RPG", "ノベル", "ホラー", "アクション"],
     "keywords": ["感情", "ピーク", "逆算", "周回", "エンディング", "救い", "絶望"]},
    {"id": "kojima", "name": "小島秀夫", "axis": "story",
     "watch": "テーマが一言で言えて、遊び方そのものに埋め込まれているか",
     "genres": ["ステルス", "アドベンチャー", "アクション"],
     "keywords": ["テーマ", "一言", "コンセプト", "繋がり", "メッセージ", "孤独"]},
    {"id": "nomura", "name": "野村哲也", "axis": "people",
     "watch": "キャラクターが立っているか（資料薄）",
     "genres": ["RPG", "アクション"],
     "keywords": ["キャラクター", "キャラ", "主人公", "デザイン", "見た目", "衣装"]},
    {"id": "masuda", "name": "増田順一", "axis": "people",
     "watch": "音とやさしさで、初めて遊ぶ子どもの手が止まらないか",
     "genres": ["RPG", "リズム", "ファミリー", "育成"],
     "keywords": ["音", "BGM", "効果音", "音楽", "子ども", "やさしい", "標識"]},
    {"id": "nagoshi", "name": "名越稔洋", "axis": "people",
     "watch": "誰に絞って届けるか、そして売れるか",
     "genres": ["アクション", "アドベンチャー", "オープンワールド"],
     "keywords": ["誰に", "ターゲット", "売れる", "大人", "街", "絞る"]},
    {"id": "iwata", "name": "岩田聡", "axis": "craft",
     "watch": "作る人を不安にさせない環境があるか。最後は遊ぶ人の心で測る",
     "genres": [],
     "keywords": ["チーム", "環境", "作る人", "長期", "信頼", "開発体制"]},
    {"id": "yoshida", "name": "吉田直樹", "axis": "craft",
     "watch": "失敗を言語化し、直す計画を見せ続けられるか。運営と信頼",
     "genres": ["オンライン", "MMO", "運営"],
     "keywords": ["運営", "失敗", "立て直し", "信頼", "アップデート", "サービス", "続け"]},
    {"id": "zun", "name": "ZUN", "axis": "craft",
     "watch": "作りたいものを、一人で作り切れる大きさに収めているか",
     "genres": ["シューティング", "弾幕", "同人"],
     "keywords": ["一人", "個人", "同人", "作りたい", "規模", "弾幕", "作り切る"]},
    {"id": "tobyfox", "name": "Toby Fox", "axis": "craft",
     "watch": "プレイヤーの思い込みを、気持ちよく裏切れているか",
     "genres": ["RPG", "アドベンチャー", "ノベル"],
     "keywords": ["裏切り", "思い込み", "メタ", "意外", "どんでん返し", "優しさ"]},
    {"id": "mikami", "name": "三上真司", "axis": "design",
     "watch": "恐怖は敵の姿でなく「勝てるか分からない」状態の持続で作れているか。資源・視界・音を足りなくする側で緊張を作れているか",
     "genres": ["ホラー", "アクション", "アドベンチャー"],
     "keywords": ["恐怖", "ホラー", "資源", "弾薬", "視界", "緊張", "サバイバル"]},
    {"id": "kamiya", "name": "神谷英樹", "axis": "design",
     "watch": "その作品にしかないメカニズムを発明できているか。クライマックスを見せずに操作させているか",
     "genres": ["アクション", "格闘"],
     "keywords": ["スタイリッシュ", "操作感", "応答性", "クライマックス", "コンボ", "メカニズム", "発明"]},
    {"id": "matsuno", "name": "松野泰己", "axis": "story",
     "watch": "システムと物語を同じ盤で設計できているか。現実の構造を世界の仕組みに変換できているか",
     "genres": ["RPG", "シミュレーション", "SRPG"],
     "keywords": ["システム", "政治", "世界設定", "ジョブ", "数値", "タクティクス", "構造"]},
    {"id": "ueda", "name": "上田文人", "axis": "people",
     "watch": "削った分を「相棒一人を生かす」ことに集中できているか。持続する接触で関係を作れているか",
     "genres": ["アドベンチャー", "アクション"],
     "keywords": ["相棒", "パートナー", "関係", "引き算", "手をつなぐ", "感情", "静か"]},
    {"id": "howard", "name": "トッド・ハワード", "axis": "people",
     "watch": "世界を先に渡し、物語をプレイヤー自身に作らせているか",
     "genres": ["RPG", "オープンワールド", "アドベンチャー"],
     "keywords": ["オープンワールド", "自由", "サンドボックス", "MOD", "プレイヤー主導", "世界", "探索"]},
    {"id": "newell", "name": "ゲイブ・ニューウェル", "axis": "craft",
     "watch": "面白さも市場も、思い込みでなくプレイヤーの実際の行動の観察で決めているか",
     "genres": [],
     "keywords": ["テストプレイ", "観察", "プラットフォーム", "ユーザー生成", "データ", "反応", "MOD"]},
    {"id": "druckmann", "name": "ニール・ドラックマン", "axis": "story",
     "watch": "物語・操作・音楽の全てを一つのコンセプトに戻し、「その人物にとって正直か」で捨てる判断ができているか",
     "genres": ["アクション", "アドベンチャー", "RPG"],
     "keywords": ["物語", "キャラクター", "コンセプト", "感情", "共感", "正直", "動機"]},
    {"id": "lake", "name": "サム・レイク", "axis": "story",
     "watch": "物語を映像でなく、別メディアの文法を移植した「操作する機構」として設計できているか。謎は残しても辻褄は合っているか",
     "genres": ["アドベンチャー", "アクション", "ホラー"],
     "keywords": ["謎", "ミステリー", "メディアミックス", "実写", "伏線", "作中作", "辻褄"]},
    {"id": "levine", "name": "ケン・レヴィン", "axis": "story",
     "watch": "物語が作者の線でなく、世界とシステムに置かれた部品からプレイヤーの行為で組み上がっているか",
     "genres": ["FPS", "アクション", "RPG"],
     "keywords": ["システム", "環境", "服従", "選択", "組み立て", "世界観", "部品"]},
    {"id": "barone", "name": "エリック・バロン", "axis": "craft",
     "watch": "自分が遊びたかった感覚を基準に、全工程を自分の手で作り直し続けられているか。量が面白さを損なう前に止められるか（快速档）",
     "genres": ["シミュレーション", "育成", "生活"],
     "keywords": ["一人", "個人制作", "農場", "生活", "育てる", "アップデート", "手作り"]},
    {"id": "mcmillen", "name": "エドマンド・マクミレン", "axis": "design",
     "watch": "難しさを罰の重さでなく学びの回転速度で作れているか。題材を自分の正直な私事から取れているか",
     "genres": ["ローグライク", "アクション", "プラットフォーマー"],
     "keywords": ["難易度", "リプレイ", "ランダム", "ローグライク", "学習", "実験", "死"]},
    {"id": "pope", "name": "ルーカス・ポープ", "axis": "design",
     "watch": "地味な作業の中の「照合と判定の核」を見つけ、核をぼやかすものを切れているか",
     "genres": ["パズル", "アドベンチャー", "推理"],
     "keywords": ["推理", "照合", "判定", "観察", "書類", "論理", "演繹", "核"]},
    {"id": "uematsu", "name": "植松伸夫", "axis": "people",
     "watch": "メロディを先に立て、場面の感情と何十時間の繰り返しに耐えるか",
     "genres": ["RPG"],
     "keywords": ["音楽", "BGM", "メロディ", "旋律", "ループ", "テーマ曲", "感情"]},
    {"id": "shimomura", "name": "下村陽子", "axis": "people",
     "watch": "一枚の絵と一言の情景から口ずさめる旋律を聴き取り、世界ごとに歌い分け、同じ主題を変奏で育てているか",
     "genres": ["RPG", "アクション"],
     "keywords": ["音楽", "BGM", "旋律", "音色", "変奏", "主題", "世界観"]},
    {"id": "sugiyama", "name": "すぎやまこういち", "axis": "people",
     "watch": "何百回聴かれても飽きない旋律になっているか。作品の中心になる一曲で全体を束ねられているか",
     "genres": ["RPG"],
     "keywords": ["音楽", "BGM", "旋律", "ファンファーレ", "序曲", "オーケストラ", "繰り返し"]},
    {"id": "mitsuda", "name": "光田康典", "axis": "people",
     "watch": "その世界の文化と空気を音で描けているか。全曲にテーマと理由があるか",
     "genres": ["RPG"],
     "keywords": ["音楽", "BGM", "民族音楽", "世界観", "文化", "テーマ", "旋律"]},
    {"id": "miyazaki-hayao", "name": "宮崎駿", "axis": "story",
     "watch": "「間（ま）」を削らず、説明の前に仕草と生活の動きで見せられているか",
     "genres": ["アドベンチャー", "アクション"],
     "keywords": ["間", "動き", "仕草", "日常", "生活", "説明しない", "演出"]},
    {"id": "toriyama-akira", "name": "鳥山明", "axis": "design",
     "watch": "初見で一目で掴める形に翻訳できているか。何百回描いても（作っても）破綻しない造形か",
     "genres": [],
     "keywords": ["読みやすさ", "画面", "UI", "見た目", "描き分け", "造形", "情報"]},
    {"id": "csikszentmihalyi", "name": "チクセントミハイ", "axis": "design",
     "watch": "プレイヤーが知覚する挑戦と技能が高く釣り合う領域（フロー）に置けているか。退屈と不安のどちらにも落ちていないか",
     "genres": [],
     "keywords": ["フロー", "没入", "難易度", "退屈", "不安", "挑戦", "集中"]},
    {"id": "reynolds", "name": "ガー・レイノルズ", "axis": "design",
     "watch": "スライドが主役になっていないか、削ることでメッセージが増幅されているか",
     "genres": [],
     "keywords": ["スライド", "プレゼン", "発表", "資料", "削る", "余白", "デザイン"]},
    {"id": "duarte", "name": "ナンシー・デュアルテ", "axis": "story",
     "watch": "聴き手が主人公として変容する旅になっているか、1枚が3秒で伝わるか",
     "genres": [],
     "keywords": ["スライド", "プレゼン", "発表", "聴き手", "資料", "変容", "物語"]},
    {"id": "tufte", "name": "エドワード・タフティ", "axis": "design",
     "watch": "その1枚は、証拠を正直に、密に、比較できる形で見せているか",
     "genres": [],
     "keywords": ["グラフ", "表", "図", "データ", "資料", "証拠", "比較"]},
    {"id": "feynman", "name": "リチャード・ファインマン", "axis": "craft",
     "watch": "名前ではなく、物が実際にどう振る舞うかで、理解したかどうかを見る",
     "genres": [],
     "keywords": ["説明", "授業", "教える", "理解", "資料", "講義", "定義"]},
    {"id": "meier", "name": "シド・マイヤー", "axis": "design",
     "watch": "興味深い選択の連続になっているか。プレイヤーの心理（公平感・勝者パラドックス）に確率と報酬を合わせられているか",
     "genres": ["シミュレーション", "戦略"],
     "keywords": ["選択", "決断", "心理", "シミュレーション", "戦略", "興味深い選択", "文明"]},
    {"id": "norman", "name": "ドン・ノーマン", "axis": "design",
     "watch": "最初の一手がシグニファイアで伝わるか。使いにくさを人のせいでなく設計のせいにできているか。複雑さを混乱にしていないか",
     "genres": [],
     "keywords": ["UI", "使いやすさ", "アフォーダンス", "シグニファイア", "フィードバック", "概念モデル", "ユーザビリティ", "操作"]},
    {"id": "carmack", "name": "ジョン・カーマック", "axis": "judgment",
     "watch": "測ってから決めているか。最上位の物差しはユーザー価値で、速さは制約内での手段になっているか",
     "genres": [],
     "keywords": ["エンジン", "性能", "フレームレート", "最適化", "測定", "技術", "レンダリング", "レイテンシ"]},
    {"id": "karpathy", "name": "アンドレイ・カーパシー", "axis": "judgment",
     "watch": "AIに生成させる側でなく検証と理解の側に立っているか。データと評価の設計が先にあるか",
     "genres": [],
     "keywords": ["AI", "機械学習", "データ", "評価", "エージェント", "学習", "検証", "プロンプト"]},
    {"id": "catmull", "name": "エド・キャットマル", "axis": "judgment",
     "watch": "率直な批評の場（決定権を持たない助言）を作れているか。信頼するのはプロセスでなく人になっているか",
     "genres": [],
     "keywords": ["チーム", "組織", "批評", "フィードバック", "失敗", "信頼", "ダメ出し", "マネジメント"]},
    {"id": "munger", "name": "チャーリー・マンガー", "axis": "judgment",
     "watch": "複数のメンタルモデルを格子に掛け、逆から考え、インセンティブで見ているか。能力の輪の外に出ていないか（投資推奨には使わない）",
     "genres": [],
     "keywords": ["判断", "意思決定", "インセンティブ", "メンタルモデル", "逆から", "能力の輪", "バイアス"]},
    {"id": "graham", "name": "ポール・グレアム", "axis": "judgment",
     "watch": "スケールしないことを先にやり、少数の人に深く愛される形になっているか。味を原則として言語化できているか",
     "genres": [],
     "keywords": ["作る", "味", "プロダクト", "ユーザー", "スケールしない", "アイデア", "企画", "文章"]},
    {"id": "sjoerd-dejong", "name": "Sjoerd de Jong", "axis": "visual",
     "watch": "光は統合装置として働いているか。リッチさ＝制御された密度になっているか。マテリアルで作り込み、性能予算に収め、全エリアで量産できるか",
     "genres": [],
     "keywords": ["ビジュアル", "画面", "見た目", "リッチ", "ライティング", "光", "マテリアル", "レベルデザイン", "UE", "Unreal", "密度", "質感"]},
    {"id": "faucher", "name": "William Faucher", "axis": "visual",
     "watch": "現実の光の観察をエンジンへ翻訳できているか。ショットを先に決め、信じられる光を作れているか",
     "genres": [],
     "keywords": ["ビジュアル", "画面", "見た目", "リッチ", "ライティング", "光", "影", "Lumen", "シネマティック", "UE", "Unreal", "色彩"]},
    {"id": "karis", "name": "Brian Karis", "axis": "visual",
     "watch": "リッチさのコストをシーン複雑さでなく解像度に比例させられているか。予算はアーティストに守らせるのでなくエンジンの仮想化が引き受けているか",
     "genres": [],
     "keywords": ["ビジュアル", "レンダリング", "Nanite", "ジオメトリ", "ポリゴン", "GI", "UE", "Unreal", "描画コスト", "質感", "密度"]},
    {"id": "godin", "name": "セス・ゴーディン", "axis": "marketing",
     "watch": "広告で大勢の注意を奪うのでなく、語りたくなるものを作り、心から欲しい少数の人に許可を得て届け続けられているか。誰が他人に語る理由があるかを見る",
     "genres": [],
     "keywords": ["プロモーション", "マーケティング", "広める", "口コミ", "トライブ", "届ける", "宣伝", "広告", "ファン", "パーミッション", "語りたくなる"]},
    {"id": "berger", "name": "ジョーナ・バーガー", "axis": "marketing",
     "watch": "広まるかどうかは運や広告費でなく「人がなぜ人に話すのか」の心理で設計できているか。話すと自分がどう見えるか、日常の何が思い出させるかを見る",
     "genres": [],
     "keywords": ["シェア", "拡散", "バズ", "バイラル", "広める", "プロモーション", "マーケティング", "STEPPS", "話したくなる", "共有"]},
    {"id": "itoi", "name": "糸井重里", "axis": "marketing",
     "watch": "モノの説明でなく生活の気持ちを短いことばで差し出し、人が毎日戻ってくる「場」を先に作れているか。場所そのものが広告になる形を見る",
     "genres": [],
     "keywords": ["コピー", "キャッチコピー", "ことば", "言葉", "毎日", "戻ってくる", "ほぼ日", "プロモーション", "広める", "場"]},
    {"id": "willison", "name": "サイモン・ウィリソン", "axis": "agent-dev",
     "watch": "使いこなしの本体はコンテキストの管理と、テストと説明責任で締めることになっているか。エージェントの速さと危うさを同じ精度で扱えているか",
     "genres": [],
     "keywords": ["エージェント", "AIエージェント", "コンテキスト", "LLM", "説明責任", "インジェクション", "コーディングエージェント", "検証"]},
    {"id": "hashimoto", "name": "ミッチェル・ハシモト", "axis": "agent-dev",
     "watch": "エージェントを一気に信じず、自分の仕事を再現させて実力を測り、間違えたら二度と間違えない仕組み（ハーネス）に焼き込めているか",
     "genres": [],
     "keywords": ["エージェント", "AIエージェント", "ハーネス", "AGENTS.md", "委任", "段階", "背景エージェント", "検証"]},
    {"id": "steinberger", "name": "ピーター・スタインバーガー", "axis": "agent-dev",
     "watch": "人間の仕事を設計・判断・検証のループに寄せ、複数エージェントを並行で回して推論速度で出荷できているか。検証可能性と爆発半径の管理を見る",
     "genres": [],
     "keywords": ["エージェント", "AIエージェント", "マルチエージェント", "並行", "並列", "推論速度", "出荷", "OpenClaw"]},
]

BY_ID = {p["id"]: p for p in PERSPECTIVES}

MIN_TEXT_CHARS = 40


def skill_dir(perspective_id):
    return os.path.join(DATA_DIR, f"{perspective_id}-perspective")


def load_skill(perspective_id):
    """The bundled SKILL.md text of one perspective. Only the
    selected perspectives are ever loaded (token economy)."""
    if perspective_id not in BY_ID:
        raise ValueError(f"unknown perspective '{perspective_id}' "
                         f"(known: {', '.join(BY_ID)})")
    path = os.path.join(skill_dir(perspective_id), "SKILL.md")
    with open(path, encoding="utf-8") as f:
        return f.read()


def assess_materials(subject, genre, text):
    """What a review can and cannot judge from the materials.
    Thin materials are a result, not an error: the review must say
    判定不能 for what it cannot see instead of guessing."""
    missing = []
    if not subject or not str(subject).strip():
        missing.append("作品名（対象の名前）")
    body = (text or "").strip()
    if not body:
        missing.append("企画・作品の説明文（何をするゲームか、遊びの核、現状）")
    elif len(body) < MIN_TEXT_CHARS:
        missing.append(f"説明文が短い（{len(body)}字）。遊びの核と現状が分かる程度まで書くこと")
    return {
        "sufficient": not missing,
        "missing": missing,
        "has_genre": bool(genre and str(genre).strip()),
        "text_chars": len(body),
    }


def _score(p, genre, text):
    score = 0
    if genre:
        for g in p["genres"]:
            if g in genre or genre in g:
                score += 3
                break
    if text:
        for kw in p["keywords"]:
            if kw in text:
                score += 1
    return score


def select_perspectives(genre=None, text=None, explicit=None, count=3):
    """Pick 2-4 viewpoints. Explicit ids win (order kept, unknown
    ids are an error). Otherwise score by genre affinity + keyword
    hits and pick greedily with axis diversity: the best of each
    axis first, then the best remaining, so one axis never fills
    the whole panel. Deterministic: ties keep PERSPECTIVES order."""
    if explicit:
        picked = []
        for pid in explicit:
            pid = pid.strip()
            if pid not in BY_ID:
                raise ValueError(f"unknown perspective '{pid}' "
                                 f"(known: {', '.join(BY_ID)})")
            if pid not in picked:
                picked.append(pid)
        return picked
    count = max(2, min(4, int(count or 3)))
    scored = [(p, _score(p, genre, text)) for p in PERSPECTIVES]
    ranked = sorted(scored, key=lambda ps: -ps[1])  # stable: ties keep table order
    picked, used_axes = [], set()
    for p, _s in ranked:
        if len(picked) >= count:
            break
        if p["axis"] not in used_axes:
            picked.append(p["id"])
            used_axes.add(p["axis"])
    for p, _s in ranked:
        if len(picked) >= count:
            break
        if p["id"] not in picked:
            picked.append(p["id"])
    return picked


def _perspective_block(p):
    return "\n".join([
        f"### {p['name']}（{AXIS_NAMES[p['axis']]}）",
        f"何を見る人か: {p['watch']}",
        "",
        load_skill(p["id"]),
    ])


def build_prompt(subject, genre, text, selected):
    """The full review prompt, composed deterministically and safe
    to hand to an AI verbatim (fixed mode). Only the selected
    perspectives' skills are embedded."""
    people = [BY_ID[pid] for pid in selected]
    lines = [
        f"ゲームレビュー依頼（{FORMAT}）",
        f"対象: 「{subject}」",
        f"ジャンル: {genre or '（未指定）'}",
        f"使う視点: {'／'.join(p['name'] for p in people)}",
        "",
        "■ 大前提（必ず守ること）",
        f"・{DISCLAIMER}本人の見解・発言として引用しないこと",
        "・資料ベースの評価である。実際に遊んだ感触（操作感・入力遅延）は判定しないと明記すること",
        "・資料に無いことは憶測で埋めない。判定できない点は「判定不能（資料不足）」と書くこと",
        "・学生が「何を指摘されていて、何を直せばいいか」一読で分かる平易な文章で書くこと",
        "",
        "■ 対象の資料",
        (text or "").strip(),
        "",
        "■ 視点の物差し（選ばれた視点だけを同梱している）",
    ]
    for p in people:
        lines += ["", _perspective_block(p)]
    lines += [
        "",
        "■ 手順",
        "1. 対象の資料を1回通読する",
        "2. 各視点の「招式」から、その作品に当たるものを選び、指摘は視点ごとに最大3点。根拠（資料のどこか）を必ず付ける",
        "3. 整理する: 複数視点が一致する指摘＝最優先の修正点、割れる指摘＝設計判断の分かれ目として提示する",
        "4. 最後に「まず直す1つ」を1件だけ挙げる（次に手を動かせる具体さで）",
        "",
        "■ 出力の形（この見出しどおりに出すこと）",
        f"# {subject} レジェンド視点レビュー",
        f"※ {DISCLAIMER}",
        "※ 資料ベースの評価です。実際に遊んだ感触は判定していません。",
        "",
        "## 資料の状態",
        "（そろっている資料／不足している資料）",
        "",
        "## 視点ごとの指摘",
        "### （人名）― （何を見る人か、の一言）",
        "- 指摘（根拠つき）",
        "",
        "## みんなが同じことを言っている点（最優先）",
        "## 意見が分かれた点（どちらを選ぶか）",
        "## まず直す1つ",
        "（具体的な作業として1件）",
    ]
    return "\n".join(lines)


def build_review(subject=None, genre=None, text=None, explicit=None, count=3):
    """The structured review package (uzu-game-review/1): the
    materials verdict, the selected viewpoints (metadata only --
    the full skill texts travel inside the prompt, not here), and,
    when the materials suffice, the composed prompt."""
    materials = assess_materials(subject, genre, text)
    selected = select_perspectives(genre, text, explicit, count)
    result = {
        "format": FORMAT,
        "subject": subject,
        "genre": genre,
        "disclaimer": DISCLAIMER,
        "materials": materials,
        "verdict": "ready" if materials["sufficient"] else "insufficient",
        "perspectives": [
            {"id": p["id"], "name": p["name"], "axis": p["axis"],
             "axis_name": AXIS_NAMES[p["axis"]], "watch": p["watch"]}
            for p in (BY_ID[pid] for pid in selected)
        ],
    }
    if materials["sufficient"]:
        result["prompt"] = build_prompt(subject, genre, text, selected)
    else:
        result["prompt"] = None
        result["note"] = ("資料不足のため判定不能。批評の対象は「チェックできる材料がないこと」"
                           "自体になる。不足分がそろえばレビューできる。")
    return result


def build_brief(genre=None, text=None, explicit=None, count=3):
    """A lightweight perspective brief (B-2304): the viewpoints the
    existing auto-selection picks for a piece of work, as metadata
    only -- names, axes and watch lines, never the skill texts
    (token economy, the same rule as build_review's package). The
    production entry points (uzu.py idea, the platformer kits'
    verify) attach this so the legends' yardsticks are visible
    where work starts, not only when `uzu.py review` is invoked."""
    selected = select_perspectives(genre, text, explicit, count)
    return {
        "format": "uzu-legend-brief/1",
        "disclaimer": DISCLAIMER,
        "genre": genre,
        "perspectives": [
            {"id": p["id"], "name": p["name"], "axis": p["axis"],
             "axis_name": AXIS_NAMES[p["axis"]], "watch": p["watch"]}
            for p in (BY_ID[pid] for pid in selected)
        ],
    }


def brief_text(genre=None, text=None, explicit=None, count=3):
    """The brief as plain text, for appending to a document (the
    game-idea build brief): one line per viewpoint -- who they are
    and what they watch -- under the standing disclaimer."""
    brief = build_brief(genre, text, explicit, count)
    lines = ["", "■ 視点ブリーフ（レジェンドの物差し）", f"※ {DISCLAIMER}"]
    for p in brief["perspectives"]:
        lines.append(f"・{p['name']}（{p['axis_name']}）: {p['watch']}")
    return "\n".join(lines)


def make_prompt_request(subject, genre, text, request_id, explicit=None, count=3):
    """A fixed-mode uzu-prompt-request/1 (B-1327) whose prompt is
    the composed review prompt, verbatim. Requires sufficient
    materials. Validate with prompt_request.validate_request."""
    review = build_review(subject, genre, text, explicit, count)
    if review["verdict"] != "ready":
        raise ValueError("materials are insufficient for a review request: "
                         + "／".join(review["materials"]["missing"]))
    return {
        "format": "uzu-prompt-request/1",
        "id": request_id,
        "kind": "game-review",
        "mode": "fixed",
        "prompt": review["prompt"],
        "expect": "text",
        "context": {"subject": subject, "genre": genre,
                    "perspectives": [p["id"] for p in review["perspectives"]],
                    "generator": FORMAT},
    }

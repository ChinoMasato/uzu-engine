# William Faucher 案例库（ケースブック）

各カードは公開資料に基づく要約であり、本人の発言の引用ではない。

## C1 · UE5初心者ライティング講座、同じ部屋をゼロから2回灯す
- 状況: 2022年、普段は上級者向け動画が多い本人が、初心者向けにライティングの基礎をまとめる場面。使用シーンは無料の Megascans Abandoned Apartment。
- 判断: エンジンの説明の前に「現実世界で光がどう働くか」を置き、Lumen による完全動的ライティングに絞る（ベイクは扱わないと宣言）。同じ部屋をゼロから2回灯し、昼の光と、曇りの暗く陰鬱な光で作り分けた。
- 結果: ライティングは設定の暗記でなく、光源の選択でムードを作る行為だという教え方の代表例になった（再生数は YouTube チャンネルでも上位）。
- 出处: 本人動画 https://www.youtube.com/watch?v=fSbBsXbjxPo ／80 Level 紹介 https://80.lv/articles/tutorial-lighting-for-beginners-in-unreal-engine ／可信度: 高

## C2 · Lumen 解説、礼賛でなく問題と対処から入る
- 状況: 2021年、UE5 の目玉機能 Lumen が公開された直後。
- 判断: 使い方の紹介に留まらず、ノイジーな影、GI の問題、Lumen の制限、コンソールコマンドによる対処までを1本にまとめた。新機能を「何ができて、何が壊れて、どう直すか」で教える型。
- 出处: 80 Level 紹介 https://80.lv/articles/how-to-work-with-lumen-in-unreal-engine-5?amp=1 ／3DArt 紹介 https://www.3dart.it/en/how-to-use-lumen-in-unreal-engine-5-2/ ／可信度: 高

## C3 · 夜景外景、月光をフェイクで飼い慣らす
- 状況: 夜の外景は灯すのが難しいという定番の難所（2022年）。
- 判断: 映画撮影の何十年分のトリックを分解し、3D環境へ適用する。月光は物理的に再現するのでなく、観客を信じ込ませるように偽装する。Directional Light と Volumetric Fog の組み立てが核。
- 結果: 本人自身が ArtStation に「月光は気まぐれな獣だが飼い慣らせる。観客を騙すことが鍵」と要約を残した、フェイク容認の代表案例。
- 出处: ArtStation 本人解説 https://will_faucher.artstation.com/projects/Wmg5bQ?album_id=96474 ／80 Level Ratings 紹介 https://80.lv/articles/80-level-ratings-10-excellent-tutorials-on-lighting-in-unreal ／可信度: 高

## C4 · シネマティック化はポストで決まる（MRQ＋DaVinci）
- 状況: 2021年、「Unreal をもっと映画らしく見せたい」という需要への回答（UE4.26 時点、UE5 でも有効と明記）。
- 判断: 高価なレイトレーシングや最新 RTX は必須ではないと切り、シネマティックさの多くはポストプロダクションにあると位置づけた。Movie Render Queue でレンダリングし、DaVinci Resolve でカラーグレーディングする工程までをセットで教える。
- 出处: Evermotion 紹介 https://evermotion.org/tutorials/show/12491/how-to-make-unreal-look-more-cinematic ／可信度: 高

## C5 · Halo Tribute、静止画の計画が30秒の映像に膨らむ
- 状況: ゲーム業界から映画へ移った後、久しぶりに Unreal へ戻っての個人制作。Halo は2001年以来の本人の愛着作。
- 判断: 当初は Master Chief をモデリング／テクスチャし、良いライティングで静止画1〜2枚を撮るだけの2週間計画だった。制作中に規模が膨らみ、30秒超のアニメーション映像を2か月かけて完成させた。アートディレクション、環境、ライティング、レンダリング、編集を一人で担うジェネラリスト型の進め方。
- 結果: チャンネルの代表作となり、インタビューでも繰り返し取り上げられる。本人は「プロジェクトはいつも始めた瞬間に規模が膨らむ」と自嘲する。
- 出处: CG Spectrum インタビュー https://www.cgspectrum.com/blog/unreal-engine-with-vfx-artist-william-faucher ／可信度: 高

## C6 · Capturing Lofoten、カメラ先行とフォトグラメトリ
- 状況: 2022年、ノルウェー・ロフォーテン諸島に着想した小規模環境を UE5 で作るワークフロー動画（ステップバイステップでなく工程紹介型）。
- 判断: 1800年代の古い北極圏の小屋を RealityCapture でスキャン（露出固定・RAW撮影で多数の写真を撮る）。手でモデリングするよりスキャンの方が忠実度とバリエーションで勝ると判断した。カメラアングルを早期に決め、映るものだけに注力し、山頂を雲に隠してスケール感を出した。仕上げはレンダリングとカラーグレーディングまで通す。
- 出处: 本人動画 https://www.youtube.com/watch?v=ifryjffUJT8 ／Epic 公式フォーラムのコミュニティチュートリアル https://forums.unrealengine.com/t/community-tutorial-capturing-lofoten-in-unreal-engine-5/696765 ／可信度: 高

## C7 · 斧のヒーローショット、近接に耐える素材作り
- 状況: 2023年、愛用の斧を3Dスキャンして作った3つのシネマティックショットの内訳解説。クローズアップのヒーローショットである。
- 判断: 斧は木の柄、炭素鋼、革の鞘と素材が混在するため、品質要求が高いと前提を置く。天井に回転アームで吊りカメラを固定し5度刻みで撮影。クロスポラライズで反射を消し、刃の鏡面部はスキャニングスプレーで対処、ZBrush で整えた上で、環境構築、ライティング、レンダリング、DaVinci Resolve でのグレーディングまでを通す。
- 結果: 「映る距離が素材品質の要求水準を決める」判断の具体例になった。
- 出处: Evermotion 紹介 https://evermotion.org/tutorials/show/13074/creating-cinematic-shot-in-unreal-engine ／動画トランスクリプト転載 https://videodb.org/how-i-made-this-shot-in-unreal-engine-5/HbGJyQVq3tk ／可信度: 高（トランスクリプト転載は二手扱い）

## C8 · Evermotion インテリア、GPU Lightmass とレイトレーシングのライブ実演
- 状況: 2021年、白壁だけの退屈な室内を避け、Evermotion から提供された詳細なインテリアシーンを題材にしたライブ配信（UE4.26）。
- 判断: CPU Lightmass でなく GPU Lightmass を選び、レイトレーシング機能と組み合わせて灯す。題材そのものの見栄えを先に確保してからライティングの実演に入る構成。
- 出处: Evermotion 紹介 https://evermotion.org/tutorials/show/12434/lighting-detailed-evermotion-interiors-in-unreal-engine ／可信度: 中（紹介記事ベース、動画全編は未精査）

## C9 · EasyFog／EasyRain、道具を「速く置けて調整できる」形に削る
- 状況: 2023〜2025年、自作の UE5 向けツール群（EasyFog、EasyMapper、EasySnow、EasyRain）を Fab（旧 Marketplace）で展開。
- 判断: EasyRain は Niagara を使う単一 Blueprint システムで、軽い雨から嵐まで数分で作れること、低スペックGPUでも動くこと、Movie Render Queue でモーションブラーが自然にかかることを設計目標に置いた。雨滴のテクスチャは実世界の観察（VFX業界の研究）に基づけ、夜景では雨滴を通る光の散乱（屈折）まで再現する。他の天候システムのような大量の設定を辿らせる作りを避け、「雨だけを素早く置いてアートディレクションできる」barebones な形を本人が意図として明言する。EasyFog もフォグカードの密度・発光・色をカードごとに調整でき、幾何とシームレスに混ざってカード感で没入を壊さないことを売りにする。
- 出处: 80 Level EasyRain インタビュー（2025） https://80.lv/articles/william-faucher-on-easyrain-a-new-unreal-engine-5-add-on ／Epic 公式フォーラム本人投稿（EasyFog） https://forums.unrealengine.com/t/william-faucher-easyfog/2424107 ／同（EasyRain） https://forums.unrealengine.com/t/william-faucher-easyrain/2422456 ／可信度: 高

## C10 · ACES ワークフロー、色はパイプラインで管理する
- 状況: Unreal のビューポートと DaVinci Resolve 側の見た目が一致しないという、シネマティック制作の定番トラブル。
- 判断: Unreal から ACES 色空間で EXR を書き出し、OCIO プロファイルでビューポート表示とレンダー出力を一致させる手順を動画で体系化した（後に 2025／2026 年版へ更新）。色の崩れを個人の目の問題でなく、色空間の管理手順の問題として扱う。
- 出处: 本人動画「Unreal to DaVinci Resolve Workflow - ACES & sRGB」／Unreal Directive 開発者コレクション https://unrealdirective.com/community/developers/william-faucher/ ／第三者解説（手順の再現記事） https://www.versluis.com/2025/10/ocio-workflow-with-aces-in-unreal-engine/ ／可信度: 高

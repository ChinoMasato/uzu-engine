extends RefCounted
## Bilingual string table for the sample (B-501 prep, 2026-11-29).
##
## Japanese is the default and the original text; every call site reads
## through t(), so the Japanese game is unchanged unless English is
## selected. English is selected by the "hikari_en" export feature (the
## WebEN export preset) or by the user arg --uzu-lang-en for desktop
## checks. The English wording is the itch page draft's localization
## table, verbatim — do not re-translate here.
##
## Strings the draft's table does not cover stay Japanese in both modes:
## the loading notes ("読み込み中…" and the build-step labels) and the
## touch UI's own labels (決定, the touch help line).
class_name HikariLang

const JA := {
	"title": "灯りの欠片",
	"subtitle": "U.ZU Engine サンプルゲーム",
	"hint": "クリック・タップ・Eキー： はじめる",
	"objective_gather": "村に落ちた灯りの欠片を集めよう（%d/3）",
	"objective_return": "祠のランタンに欠片を戻そう",
	"objective_cleared": "村に灯りが戻った！",
	"hud_title": "灯りの欠片",
	"prompt_talk": "E： 話す",
	"prompt_pickup": "E： 欠片を拾う",
	"prompt_lantern": "E： ランタンに灯す",
	"help": "矢印 / WASD： 移動　E： 話す・拾う・灯す",
	"elder_name": "村長",
	"elder_1": "おお、旅の子か。村の灯りが消えて三日になる。",
	"elder_2": "灯りの欠片が三つ、村に落ちたんじゃ。光っておるから分かるはず。",
	"elder_3": "集めたら祠のランタンに戻しておくれ。祭りが開ける。",
	"midori_name": "ミドリ",
	"midori_1": "池のほとりで何か光ってたよ。水辺は足元に気をつけてね。",
	"sumire_name": "スミレ",
	"sumire_1": "木の陰って暗いけど、よーく見ると光るものがあるんだ。",
	"sumire_2": "北西の大きな木の裏、あやしいと思うなあ。",
	"lantern_name": "ランタン",
	"lantern_missing": "まだ暗い。欠片が %d つ足りない。",
	"clear_text": "村に灯りが戻った！\nクリア時間 %d 分 %d 秒\n\n遊んでくれてありがとう。",
}

const EN := {
	"title": "Shards of Light",
	"subtitle": "A U.ZU Engine sample game",
	"hint": "E / Space: Start",
	"objective_gather": "Gather the shards of light that fell on the village (%d/3)",
	"objective_return": "Bring the shards back to the shrine lantern",
	"objective_cleared": "The light has returned to the village!",
	"hud_title": "Shards of Light",
	"prompt_talk": "E: Talk",
	"prompt_pickup": "E: Pick up shard",
	"prompt_lantern": "E: Light the lantern",
	"help": "Arrows / WASD: Move　E: Talk · Pick up · Light",
	"elder_name": "Village Elder",
	"elder_1": "Ah, a young traveler. The village light went out three days ago.",
	"elder_2": "Three shards of light fell somewhere in the village. They glow — you'll know them when you see them.",
	"elder_3": "Bring them back to the lantern at the shrine, and the festival can begin.",
	"midori_name": "Midori",
	"midori_1": "I saw something glowing by the pond. Watch your step near the water!",
	"sumire_name": "Sumire",
	"sumire_1": "It's dark in the shade of the trees, but if you look closely, something glitters there.",
	"sumire_2": "Behind the big tree to the northwest, if you ask me. Suspicious, right?",
	"lantern_name": "Lantern",
	"lantern_missing": "Still dark. %d shard(s) missing.",
	"clear_text": "The light has returned to the village!\nClear time: %d min %d sec\n\nThank you for playing.",
}

static func is_en() -> bool:
	return OS.has_feature("hikari_en") or OS.get_cmdline_user_args().has("--uzu-lang-en")

static func t(key: String) -> String:
	var table: Dictionary = EN if is_en() else JA
	return String(table.get(key, key))

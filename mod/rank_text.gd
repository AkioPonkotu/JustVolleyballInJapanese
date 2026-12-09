extends RefCounted

# Translate presentation after the game has parsed the original rank label.
static func display_name(label: String) -> String:
	return String(TranslationServer.translate(Ranked.rank_name(label), &"ranks"))

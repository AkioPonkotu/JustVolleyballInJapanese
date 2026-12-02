extends Control

func _ready() -> void:
	var font := load("res://game/fonts/Nunito/Nunito-SemiBold.ttf") as FontFile
	var guide = JSON.parse_string(FileAccess.get_file_as_string("res://game/ui/how_to_text.json"))
	var checks := {
		"locale": TranslationServer.get_locale() == "ja",
		"known_message": TranslationServer.translate("settings") == "設定",
		"unknown_message": TranslationServer.translate("JVJA_NEW_UNTRANSLATED_MESSAGE") == "JVJA_NEW_UNTRANSLATED_MESSAGE",
		"changed_guide_preserved": guide.categories[0].name == "New English guide (compatibility probe)",
		"japanese_font": not font.fallbacks.is_empty() and font.fallbacks.back().has_char(0x8a2d),
	}
	var okay := true
	for key in checks:
		okay = okay and bool(checks[key])
	var result := {"passed": okay, "checks": checks}
	var report := FileAccess.open(OS.get_executable_path().get_base_dir().path_join("compatibility-probe.json"), FileAccess.WRITE)
	report.store_string(JSON.stringify(result))
	report.close()
	print("COMPATIBILITY_JSON ", JSON.stringify(result))
	get_tree().quit(0 if okay else 1)

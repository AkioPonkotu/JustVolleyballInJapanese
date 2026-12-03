extends Control

func _ready() -> void:
	var font := load("res://game/fonts/Nunito/Nunito-SemiBold.ttf") as FontFile
	var checks := {
		"isolated_user_data": "probe-user-data" in OS.get_user_data_dir(),
		"locale": TranslationServer.get_locale() == "ja",
		"existing_settings_translated": tr("settings") == "設定",
		"existing_unknown_message_stays_english": tr("JVJA_NEW_UNTRANSLATED_MESSAGE") == "JVJA_NEW_UNTRANSLATED_MESSAGE",
		"updated_game_version_preserved": GameConfig.VERSION == "1.0.6",
		"updated_network_protocol_preserved": Net.PROTO == 84,
		"japanese_font": not font.fallbacks.is_empty() and font.fallbacks.back().has_char(0x8a2d),
	}
	var passed := true
	for key in checks:
		passed = passed and bool(checks[key])
	var result := {"passed": passed, "checks": checks, "user_data_dir": OS.get_user_data_dir()}
	var report := FileAccess.open(OS.get_executable_path().get_base_dir().path_join("update-bootstrap-probe.json"), FileAccess.WRITE)
	report.store_string(JSON.stringify(result))
	report.close()
	print("UPDATE_BOOTSTRAP_JSON ", JSON.stringify(result))
	get_tree().quit(0 if passed else 1)

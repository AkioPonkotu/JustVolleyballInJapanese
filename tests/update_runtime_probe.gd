extends Control

# Runs against the release pack with an isolated user directory and fake profile.
var checks: Dictionary = {}

func _ready() -> void:
	checks["game_version_1_1_6"] = GameConfig.VERSION == "1.1.6"
	checks["network_protocol_90"] = Net.PROTO == 90
	checks["rank_pro_context"] = load("res://jvja/rank_text.gd").display_name("pro 3") == "プロ"
	checks["rank_label_parsing_preserved"] = Ranked.rank_name("pro 3") == "pro" and Ranked.division_of("pro 3") == 3
	checks["rank_progress_name"] = Ranked.next_text("semi-pro 1", "pro 3") == "プロ"
	checks["rank_entry_format"] = TranslationServer.translate("unlocks at level %d") % 10 == "レベル10で解放"
	checks["rank_terms"] = TranslationServer.translate(OnlineTerms.RANKED_BODY).contains("ランクモードへようこそ")
	checks["rank_terms_version_preserved"] = GameConfig.RANKED_TERMS_VERSION == 2
	checks["rank_division_format"] = Ranked.division_text("pro 3") == "ディビジョン3"
	checks["rank_beta_title"] = TranslationServer.translate("ranked mode (beta)") == "ランクモード（ベータ）"
	checks["rank_ping_classes_preserved"] = HostLine.MOST > 0 and load("res://game/net/link_log.gd").has_method("take")
	checks["rank_retry_api_preserved"] = load("res://game/net/ranked.gd").has_method("tell") and Ranked.SAY_TRIES == 4
	checks["rank_placement_format"] = Ranked.progress_text({"placed": false, "placement_left": 5}) == "順位決定戦 1／5試合目"
	# This probe uses a custom user directory; exercise the official hotfix migration.
	GameConfig.flush_saves()
	var settings_path: String = GameConfig._settings_path
	var saved_settings: Variant = AppData.read_json(settings_path)
	AppData.write_safely(settings_path, JSON.stringify({"game": {"quick_prefer_short": false}}))
	GameConfig._load_settings()
	checks["legacy_quick_pick_migration"] = GameConfig.quick_prefer_short
	checks["legacy_level_preference_preserved"] = GameConfig.quick_level_strict
	GameConfig.quick_prefer_short = false
	GameConfig._save_settings()
	var migrated: Dictionary = AppData.read_json(settings_path)
	checks["quick_pick_revision_saved"] = int(migrated.game.quick_pick_rev) == 1
	GameConfig._load_settings()
	checks["current_quick_pick_choice_preserved"] = not GameConfig.quick_prefer_short
	if saved_settings is Dictionary:
		AppData.write_safely(settings_path, JSON.stringify(saved_settings))
	Gifts.saving = false
	Gifts.seed_override = 105
	var p := SavedProfile.new()
	p.name = "日本語化テスト"
	ProfileStore.profiles.assign([p])
	ProfileStore.active_index = 0
	Gifts.add(p, 2)
	checks["locale"] = TranslationServer.get_locale() == "ja"
	checks["winter_title"] = load("res://game/titles/title_catalog.gd").by_id("jolly").text == "陽気"
	checks["winter_effect"] = load("res://game/titles/title_catalog.gd").effect("snowfall").label == "降雪"
	checks["winter_accessory"] = AccessoryCatalog.by_id("santahat").display_name == "サンタ帽子"
	checks["box_name"] = Gifts.box_name("red_tall") == "赤 縦長 ギフト"
	checks["reward_format"] = Gifts.entry_name({"k": "chips", "n": 250}) == "250チップ"
	checks["odds_format"] = Gifts._row_words({"k": "title", "price": 150}) == "150チップの称号"
	checks["history_time"] = GiftsPage._ago(int(Time.get_unix_time_from_system()) - 120) == "2分前"
	var guide = JSON.parse_string(FileAccess.get_file_as_string("res://game/ui/how_to_text.json"))
	var body: String = guide.categories[9].groups[1].sections[0].body[0]
	checks["guide_keys"] = body.contains("{kb:callout_9}") and body.contains("{kb:callout_10}") and body.contains("オンライン")
	checks["high_five_guide"] = String(guide.categories[9].groups[1].sections[0].body[1]).contains("ハイタッチ")
	checks["new_title"] = load("res://game/titles/title_catalog.gd").by_id("final_rally").text == "最後のラリー"
	checks["terms_button"] = TranslationServer.translate("i accept these terms") == "規約に同意します"
	await _check_callouts()
	var page := GiftsPage.new()
	page.position = Vector2(80, 80)
	page.size = Vector2(1100, 650)
	add_child(page)
	for i in range(12):
		await get_tree().process_frame
	checks["open_all_format"] = page.find_child("OpenAll", true, false).text == "すべて開封（2個）"
	checks["open_button_translation"] = page.tr(page.find_child("OpenGift", true, false).text) == "開封！"
	checks["opened_translation"] = page.tr("opened") == "開封済み"
	checks["composed_rarity"] = false
	for label in page.find_children("*", "Label", true, false):
		if label.text.begins_with("コモン "):
			checks["composed_rarity"] = true
	var reward := Gifts.open(p, false)
	checks["open_retains_gameplay"] = not reward.is_empty() and Gifts.have(p) == 1 and Gifts.opened(p) == 1
	page.refresh()
	for i in range(12):
		await get_tree().process_frame
	checks["history_badge_format"] = page.find_child("Tab_history", true, false).text == "履歴（新着1件）"
	page.cycle_tab(1)
	for i in range(12):
		await get_tree().process_frame
	checks["history_page"] = page.get_combined_minimum_size().x <= size.x
	var okay := true
	for key in checks:
		okay = okay and bool(checks[key])
	print("UPDATE_RUNTIME_JSON ", JSON.stringify({"passed": okay, "checks": checks}))
	get_tree().quit(0 if okay else 1)


# Exercise every dictionary entry; use a real renderer for Label3D display checks.
func _check_callouts() -> void:
	var expected := ["任せて！", "ナイス！", "ごめん！", "ドンマイ！", "ワンタッチ！", "やった！",
		"ありがとう！", "速攻！", "高く！", "ハイタッチ！", "来い！", "下がって！"]
	checks["callout_count"] = Player.CALLOUTS.size() == expected.size()
	checks["quick_setting"] = TranslationServer.translate("quick!") == "速攻！"
	for idx in Player.CALLOUTS.size():
		checks["callout_dictionary_%d" % idx] = TranslationServer.translate(String(Player.CALLOUTS[idx].t)) == expected[idx]
	# The dummy renderer can crash while updating Japanese Label3D geometry.
	if DisplayServer.get_name() == "headless":
		return
	var camera := Camera3D.new()
	camera.projection = Camera3D.PROJECTION_ORTHOGONAL
	camera.size = 10.0
	camera.position.z = 12.0
	add_child(camera)
	camera.make_current()
	var player: Player = load("res://game/player/player.tscn").instantiate()
	player.process_mode = Node.PROCESS_MODE_DISABLED
	add_child(player)
	var previews: Array[Label3D] = []
	for idx in Player.CALLOUTS.size():
		if idx == Player.CALLOUT_HIGH_FIVE:
			# The game intentionally shows only a gesture for this call.
			continue
		player.show_callout(idx, false, false, 0)
		checks["callout_display_%d" % idx] = player.callout_label.visible and player.callout_label.can_auto_translate() and player.callout_label.tr(player.callout_label.text) == expected[idx]
		var preview := player.callout_label.duplicate() as Label3D
		preview.position = Vector3((idx % 3 - 1) * 5.5, 3.5 - (idx / 3) * 2.0, 0.0)
		preview.scale = Vector3.ONE
		add_child(preview)
		previews.append(preview)
		var caption := Label3D.new()
		caption.auto_translate_mode = Node.AUTO_TRANSLATE_MODE_DISABLED
		caption.text = Player.CALLOUTS[idx].t
		caption.font_size = 24
		caption.position = preview.position + Vector3(0.0, -0.55, 0.0)
		add_child(caption)
		previews.append(caption)
		await get_tree().process_frame
	player.hide_callout()
	player.hide()
	for argument in OS.get_cmdline_user_args():
		if argument.begins_with("--callout-screenshot="):
			await RenderingServer.frame_post_draw
			var result := get_viewport().get_texture().get_image().save_png(argument.trim_prefix("--callout-screenshot="))
			checks["callout_screenshot"] = result == OK
	for preview in previews:
		preview.queue_free()
	camera.queue_free()

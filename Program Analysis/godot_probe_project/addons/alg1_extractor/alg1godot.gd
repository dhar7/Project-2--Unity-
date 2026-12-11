@tool
extends EditorImportPlugin

func _get_importer_name():
	return "alg1.extractor"

func _get_visible_name():
	return "Algorithm 1 Extractor"

func _get_recognized_extensions():
	return ["txt", "png"]

func _get_save_extension():
	return "res"

func _get_resource_type():
	return "Resource"

func _get_priority():
	return 1.0

func _get_import_order():
	return 0

func _get_preset_count():
	return 0

# --- FIX: Added Missing Required Methods ---
func _get_import_options(path, preset_index):
	# We must return an array, even if empty
	return []

func _get_option_visibility(path, option_name, options):
	return true
# -------------------------------------------

func _import(source_file, save_path, options, platform_variants, gen_files):
	print("[Alg1Godot][IMP] EditorImportPlugin._import | " + source_file)
	var trace = get_stack()
	for frame in trace:
		var function_name = str(frame.get("function", ""))
		var source_name = str(frame.get("source", ""))
		if function_name != "_import":
			print("[Alg1Godot][FRAME] " + source_name + " :: " + function_name)
	return ResourceSaver.save(Resource.new(), save_path + "." + _get_save_extension())

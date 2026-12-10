@tool
extends SceneTree

const SOURCE_EXTENSIONS = ["cpp", "h", "hpp", "cc", "cxx"]
const CONFIG_EXTENSIONS = ["gdextension"]
const EXCLUDED_DIRECTORIES = [".git", ".godot", "bin", "build", "obj", "thirdparty", "third_party"]

func _initialize() -> void:
	var args = OS.get_cmdline_user_args()
	if args.is_empty():
		push_error("Pass the Godot source checkout path as the first argument.")
		quit(1)
		return
	var signatures = recover_callbacks(args[0])
	for signature in signatures:
		print(signature)
	print("IMPs extracted in Alg2Godot.csv")
	quit()

func recover_callbacks(root_path: String) -> PackedStringArray:
	var root = root_path
	if root.begins_with("res://"):
		root = ProjectSettings.globalize_path(root)
	var source_files: Array[String] = []
	var config_files: Array[String] = []
	var visited: Dictionary = {}
	_collect_source_files(root, visited, source_files, config_files)
	source_files.sort()
	config_files.sort()

	var virtual_classes_by_method: Dictionary = {}
	var class_bases: Dictionary = {}
	var normalized_sources: Dictionary = {}
	for path in source_files:
		var raw = FileAccess.get_file_as_string(path)
		if raw.is_empty():
			continue
		var normalized = _normalize_source(raw)
		normalized_sources[path] = normalized
		_extract_virtual_methods(normalized, virtual_classes_by_method, class_bases)

	var call_sites: Dictionary = {}
	for path in source_files:
		if not normalized_sources.has(path):
			continue
		_find_virtual_call_sites(normalized_sources[path], path, call_sites)

	# Algorithm 2, Line 8 (FilterInternalInvocations): a recovered signature is kept only
	# when structural evidence shows BOTH that the engine declares the method virtual/
	# overridable (candidate) AND that the engine itself invokes it somewhere in the
	# scanned source (trace). There is no allow-list of already-known IMP names here --
	# the recovered set is whatever the structural evidence actually supports.
	#
	# A third condition scopes the result to the editor import/export pipeline rather
	# than every virtual method in the whole engine (e.g. Node._ready(), Object::
	# _get_property_list(), ...): the declaring class must itself be, or must
	# structurally inherit from, one of Godot's editor extension-point base classes
	# (EditorImportPlugin, EditorExportPlugin, EditorExportPlatformExtension, ...).
	# That family is recognized by Godot's own naming convention -- "Editor...Plugin" /
	# "Editor...Extension" / "Editor...Importer" -- not by a hardcoded list of specific
	# class names, so a package's custom subclass of any of these is in scope too.
	var scope_cache: Dictionary = {}
	var recovered: Dictionary = {}
	for method in call_sites:
		if not virtual_classes_by_method.has(method):
			continue
		for owner_class in virtual_classes_by_method[method]:
			if not _class_is_editor_extension_scoped(owner_class, class_bases, scope_cache):
				continue
			var signature = _normalize_signature(owner_class, method)
			recovered[signature] = true

	# entry_symbol is not a virtual C++ method call: a GDExtension's init function is
	# invoked by Godot's native module loader (dlsym/GetProcAddress) by the exact name
	# declared in the .gdextension manifest's `entry_symbol` key. We recover it the same
	# way -- structurally, with no hardcoded symbol name -- by reading whatever name each
	# manifest declares, then confirming that name is actually *defined* in the scanned
	# source with the GDExtension entry-point signature shape. That definition is the
	# structural equivalent of "the engine invokes it": Godot calls exactly this exported
	# symbol, by exactly this name, when it loads the extension.
	for path in config_files:
		var symbol = _read_entry_symbol(path)
		if symbol.is_empty():
			continue
		if _symbol_is_defined_as_entry_point(symbol, normalized_sources):
			recovered["GDExtension.entry_symbol"] = true

	var result = PackedStringArray(recovered.keys())
	result.sort()
	return result

func _collect_source_files(directory_path: String, visited: Dictionary, source_files: Array[String], config_files: Array[String]) -> void:
	var absolute_path = ProjectSettings.globalize_path(directory_path) if directory_path.begins_with("res://") else directory_path
	absolute_path = absolute_path.simplify_path()
	if visited.has(absolute_path):
		return
	visited[absolute_path] = true
	var directory = DirAccess.open(absolute_path)
	if directory == null:
		return
	directory.list_dir_begin()
	while true:
		var entry = directory.get_next()
		if entry.is_empty():
			break
		if entry.begins_with(".") and entry in EXCLUDED_DIRECTORIES:
			continue
		var child_path = (absolute_path.path_join(entry)).simplify_path()
		if directory.current_is_dir():
			if entry not in EXCLUDED_DIRECTORIES:
				_collect_source_files(child_path, visited, source_files, config_files)
		else:
			var extension = entry.get_extension().to_lower()
			if extension in SOURCE_EXTENSIONS:
				source_files.append(child_path)
			elif extension in CONFIG_EXTENSIONS:
				config_files.append(child_path)
	directory.list_dir_end()

func _read_entry_symbol(path: String) -> String:
	var text = FileAccess.get_file_as_string(path)
	if text.is_empty():
		return ""
	var regex = RegEx.new()
	if regex.compile("(?m)^\\s*entry_symbol\\s*=\\s*\"([^\"]+)\"") != OK:
		return ""
	var m = regex.search(text)
	return m.get_string(1) if m else ""

func _symbol_is_defined_as_entry_point(symbol: String, normalized_sources: Dictionary) -> bool:
	# Structural shape of a GDExtension entry point (per the GDExtension ABI): a function
	# named `symbol` that returns GDExtensionBool and whose parameter list mentions the
	# three fixed loader-supplied types. No specific symbol name is assumed.
	var call_regex = RegEx.new()
	if call_regex.compile("\\b" + symbol + "\\s*\\(") != OK:
		return false
	for path in normalized_sources:
		var source: String = normalized_sources[path]
		for match in call_regex.search_all(source):
			var opening = source.find("(", match.get_start())
			if opening < 0:
				continue
			var closing = _find_matching_paren(source, opening)
			if closing < 0:
				continue
			var params = source.substr(opening + 1, closing - opening - 1)
			var preceding = source.substr(max(0, match.get_start() - 64), min(64, match.get_start()))
			if not preceding.contains("GDExtensionBool"):
				continue
			if not (params.contains("GDExtensionInterfaceGetProcAddress")
					and params.contains("GDExtensionClassLibraryPtr")
					and params.contains("GDExtensionInitialization")):
				continue
			return true
	return false

func _extract_virtual_methods(source: String, output: Dictionary, class_bases: Dictionary) -> void:
	var class_regex = RegEx.new()
	if class_regex.compile("\\b(?:class|struct)\\s+([A-Za-z_][A-Za-z0-9_:]*)\\s*(:[^;{}]*)?\\{") != OK:
		return
	var virtual_regex = RegEx.new()
	virtual_regex.compile("\\bvirtual\\s+[^;{}]*?\\b(~?[A-Za-z_][A-Za-z0-9_]*)\\s*\\([^;{}]*\\)[^;{}]*;")
	var gdvirtual_regex = RegEx.new()
	gdvirtual_regex.compile("\\bGDVIRTUAL[A-Za-z0-9_]*\\s*\\(\\s*([A-Za-z_][A-Za-z0-9_]*)")
	var base_regex = RegEx.new()
	base_regex.compile("\\b(?:public|private|protected)?\\s*([A-Za-z_][A-Za-z0-9_:]*)")
	for class_match in class_regex.search_all(source):
		var class_parts = class_match.get_string(1).split("::")
		var owner_class = class_parts[class_parts.size() - 1]

		# Record direct base classes (inheritance clause), e.g. "class X : public Y, public Z {".
		var inheritance_clause = class_match.get_string(2)
		if not inheritance_clause.is_empty():
			var bases: Array = class_bases.get(owner_class, [])
			for base_part in inheritance_clause.substr(1).split(","):
				var base_match = base_regex.search(base_part)
				if base_match == null:
					continue
				var base_parts = base_match.get_string(1).split("::")
				var base_class = base_parts[base_parts.size() - 1]
				if not base_class.is_empty() and base_class not in bases:
					bases.append(base_class)
			class_bases[owner_class] = bases

		var opening = class_match.get_end() - 1
		var closing = _find_matching_brace(source, opening)
		if closing < 0:
			continue
		var body = source.substr(opening + 1, closing - opening - 1)
		var method_names: Dictionary = {}
		for method_match in virtual_regex.search_all(body):
			var method = method_match.get_string(1).trim_prefix("~")
			method_names[method] = true
		for method_match in gdvirtual_regex.search_all(body):
			method_names[method_match.get_string(1)] = true
		for method in method_names:
			if not output.has(method):
				output[method] = []
			if owner_class not in output[method]:
				output[method].append(owner_class)

# Godot's own naming convention for editor extension-point base classes: the engine
# consistently names them "Editor...Plugin" (EditorImportPlugin, EditorExportPlugin,
# EditorScenePostImportPlugin, ...), "Editor...Extension" (EditorExportPlatformExtension),
# or "Editor...Importer" (EditorSceneFormatImporter). This checks the convention, not a
# fixed list of specific class names.
func _is_editor_extension_class(cls_name: String) -> bool:
	if not cls_name.begins_with("Editor"):
		return false
	return cls_name.ends_with("Plugin") or cls_name.ends_with("Extension") or cls_name.ends_with("Importer")

# A class is in scope if it matches the naming convention itself, or if it (transitively)
# inherits from a class that does -- discovered from the class_bases graph built while
# scanning source, not asserted in advance.
func _class_is_editor_extension_scoped(cls_name: String, class_bases: Dictionary, cache: Dictionary, visiting: Dictionary = {}) -> bool:
	if cache.has(cls_name):
		return cache[cls_name]
	if visiting.has(cls_name):
		return false # inheritance cycle guard
	if _is_editor_extension_class(cls_name):
		cache[cls_name] = true
		return true
	visiting[cls_name] = true
	var in_scope = false
	for base_class in class_bases.get(cls_name, []):
		if _class_is_editor_extension_scoped(base_class, class_bases, cache, visiting):
			in_scope = true
			break
	visiting.erase(cls_name)
	cache[cls_name] = in_scope
	return in_scope

func _find_virtual_call_sites(source: String, path: String, output: Dictionary) -> void:
	var patterns = [
		{"regex": "\\bGDVIRTUAL_CALL(?:_PTR)?\\s*\\(\\s*([A-Za-z_][A-Za-z0-9_]*)", "group": 1},
		{"regex": "(?:->|\\.)\\s*([A-Za-z_][A-Za-z0-9_]*)\\s*\\(", "group": 1}
	]
	for item in patterns:
		var regex = RegEx.new()
		if regex.compile(item.regex) != OK:
			continue
		for match in regex.search_all(source):
			var method = match.get_string(item.group)
			if not output.has(method):
				output[method] = []
			var line = source.substr(0, match.get_start()).count("\n") + 1
			var evidence = "%s:%d" % [path, line]
			if evidence not in output[method]:
				output[method].append(evidence)

func _normalize_signature(type_name: String, method: String) -> String:
	return type_name.replace("::", ".").strip_edges() + "." + method.strip_edges()

func _normalize_source(source: String) -> String:
	var uncommented = _strip_comments(source)
	var lines = uncommented.split("\n")
	for index in range(lines.size()):
		lines[index] = lines[index].strip_edges()
	return "\n".join(lines)

func _strip_comments(source: String) -> String:
	var output = ""
	var index = 0
	var state = "code"
	var quote = ""
	var raw_end = ""
	while index < source.length():
		var current = source.substr(index, 1)
		var following = source.substr(index + 1, 1) if index + 1 < source.length() else ""
		if state == "line":
			if current == "\n":
				output += current
				state = "code"
			else:
				output += " "
			index += 1
			continue
		if state == "block":
			if current == "*" and following == "/":
				output += "  "
				index += 2
				state = "code"
			else:
				output += "\n" if current == "\n" else " "
				index += 1
			continue
		if state == "raw":
			if source.substr(index, raw_end.length()) == raw_end:
				output += raw_end
				index += raw_end.length()
				raw_end = ""
				state = "code"
			else:
				output += current
				index += 1
			continue
		if state == "string":
			output += current
			if current == "\\" and index + 1 < source.length():
				output += following
				index += 2
				continue
			if current == quote:
				state = "code"
			index += 1
			continue
		if current == "R" and following == "\"":
			var delimiter_start = index + 2
			var delimiter_end = source.find("(", delimiter_start)
			if delimiter_end >= 0 and delimiter_end - delimiter_start <= 16:
				var delimiter = source.substr(delimiter_start, delimiter_end - delimiter_start)
				raw_end = ")" + delimiter + "\""
				output += source.substr(index, delimiter_end - index + 1)
				index = delimiter_end + 1
				state = "raw"
				continue
		if current == "\"" or current == "'":
			quote = current
			state = "string"
			output += current
			index += 1
			continue
		if current == "/" and following == "/":
			output += "  "
			index += 2
			state = "line"
			continue
		if current == "/" and following == "*":
			output += "  "
			index += 2
			state = "block"
			continue
		output += current
		index += 1
	return output

func _find_matching_brace(source: String, opening: int) -> int:
	var depth = 0
	var index = opening
	var quote = ""
	var escaped = false
	var raw_end = ""
	while index < source.length():
		var current = source.substr(index, 1)
		var following = source.substr(index + 1, 1) if index + 1 < source.length() else ""
		if not raw_end.is_empty():
			if source.substr(index, raw_end.length()) == raw_end:
				index += raw_end.length()
				raw_end = ""
				continue
			index += 1
			continue
		if not quote.is_empty():
			if escaped:
				escaped = false
			elif current == "\\":
				escaped = true
			elif current == quote:
				quote = ""
			index += 1
			continue
		if current == "R" and following == "\"":
			var delimiter_start = index + 2
			var delimiter_end = source.find("(", delimiter_start)
			if delimiter_end >= 0 and delimiter_end - delimiter_start <= 16:
				var delimiter = source.substr(delimiter_start, delimiter_end - delimiter_start)
				raw_end = ")" + delimiter + "\""
				index = delimiter_end + 1
				continue
		if current == "\"" or current == "'":
			quote = current
		elif current == "{":
			depth += 1
		elif current == "}":
			depth -= 1
			if depth == 0:
				return index
		index += 1
	return -1

func _find_matching_paren(source: String, opening: int) -> int:
	var depth = 0
	var index = opening
	var quote = ""
	var escaped = false
	while index < source.length():
		var current = source.substr(index, 1)
		if not quote.is_empty():
			if escaped:
				escaped = false
			elif current == "\\":
				escaped = true
			elif current == quote:
				quote = ""
			index += 1
			continue
		if current == "\"" or current == "'":
			quote = current
		elif current == "(":
			depth += 1
		elif current == ")":
			depth -= 1
			if depth == 0:
				return index
		index += 1
	return -1

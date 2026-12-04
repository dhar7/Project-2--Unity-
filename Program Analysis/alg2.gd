@tool
extends EditorScript

@export_dir var source_root: String = ""
@export var observed_trace_path: String = ""
@export var output_path: String = "res://alg2_callbacks.txt"

const SOURCE_EXTENSIONS = ["cpp", "h", "hpp", "cc", "cxx"]
const EXCLUDED_DIRECTORIES = [".git", ".godot", "bin", "build", "obj", "thirdparty", "third_party"]

func _run() -> void:
	if source_root.is_empty():
		push_error("Set source_root to a Godot source checkout.")
		return
	if observed_trace_path.is_empty():
		push_error("Set observed_trace_path to the import/build execution trace.")
		return
	var trace_text = FileAccess.get_file_as_string(observed_trace_path)
	if trace_text.is_empty():
		push_error("The observed execution trace is empty or unreadable.")
		return
	var signatures = recover_callbacks(source_root, trace_text)
	var output = FileAccess.open(output_path, FileAccess.WRITE)
	if output == null:
		push_error("Could not open output_path for writing.")
		return
	for signature in signatures:
		output.store_line(signature)
		print(signature)
	output.close()
	print("Recovered %d Godot callback signatures." % signatures.size())

func recover_callbacks(root_path: String, trace_text: String) -> PackedStringArray:
	var root = root_path
	if root.begins_with("res://"):
		root = ProjectSettings.globalize_path(root)
	var files: Array[String] = []
	var visited: Dictionary = {}
	_collect_source_files(root, visited, files)
	files.sort()
	var observed_signatures: Dictionary = {}
	var observed_methods: Dictionary = {}
	_parse_trace(trace_text, observed_signatures, observed_methods)
	var virtual_classes_by_method: Dictionary = {}
	var normalized_sources: Dictionary = {}
	for path in files:
		var raw = FileAccess.get_file_as_string(path)
		if raw.is_empty():
			continue
		var normalized = _normalize_source(raw)
		normalized_sources[path] = normalized
		_extract_virtual_methods(normalized, virtual_classes_by_method)
	var call_sites: Dictionary = {}
	for path in files:
		if not normalized_sources.has(path):
			continue
		_find_virtual_call_sites(normalized_sources[path], path, call_sites)
	var recovered: Dictionary = {}
	for method in call_sites:
		if not observed_methods.has(method):
			continue
		if not virtual_classes_by_method.has(method):
			continue
		var classes = virtual_classes_by_method[method]
		var exact_found = false
		for owner_class in classes:
			var signature = _normalize_signature(owner_class, method)
			if observed_signatures.has(signature):
				recovered[signature] = true
				exact_found = true
		if not exact_found:
			for owner_class in classes:
				recovered[_normalize_signature(owner_class, method)] = true
	var result = PackedStringArray(recovered.keys())
	result.sort()
	return result

func _collect_source_files(directory_path: String, visited: Dictionary, files: Array[String]) -> void:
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
				_collect_source_files(child_path, visited, files)
		elif entry.get_extension().to_lower() in SOURCE_EXTENSIONS:
			files.append(child_path)
	directory.list_dir_end()

func _parse_trace(trace_text: String, signatures: Dictionary, methods: Dictionary) -> void:
	var regex = RegEx.new()
	if regex.compile("([A-Za-z_][A-Za-z0-9_]*(?:::[A-Za-z_][A-Za-z0-9_]*)*)\\s*(?:::|\\.)\\s*([~A-Za-z_][A-Za-z0-9_]*)") != OK:
		return
	for match in regex.search_all(trace_text):
		var type_name = match.get_string(1).replace("::", ".")
		var method = match.get_string(2)
		if method.begins_with("~"):
			method = method.trim_prefix("~")
		var signature = _normalize_signature(type_name, method)
		signatures[signature] = true
		methods[method] = true

func _extract_virtual_methods(source: String, output: Dictionary) -> void:
	var class_regex = RegEx.new()
	if class_regex.compile("\\b(?:class|struct)\\s+([A-Za-z_][A-Za-z0-9_:]*)[^;{}]*\\{") != OK:
		return
	var virtual_regex = RegEx.new()
	virtual_regex.compile("\\bvirtual\\s+[^;{}]*?\\b(~?[A-Za-z_][A-Za-z0-9_]*)\\s*\\([^;{}]*\\)[^;{}]*;")
	var gdvirtual_regex = RegEx.new()
	gdvirtual_regex.compile("\\bGDVIRTUAL[A-Za-z0-9_]*\\s*\\(\\s*([A-Za-z_][A-Za-z0-9_]*)")
	for class_match in class_regex.search_all(source):
		var class_parts = class_match.get_string(1).split("::")
		var owner_class = class_parts[class_parts.size() - 1]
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

@tool
extends EditorPlugin

var importer

func _enter_tree():
	importer = preload("res://addons/alg1_extractor/alg1godot.gd").new()
	add_import_plugin(importer)

func _exit_tree():
	if importer != null:
		remove_import_plugin(importer)
		importer = null

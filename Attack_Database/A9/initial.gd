extends Node2D

func _ready():
    var encoder = preload("res://encoder.gd").new()
    var decoder = preload("res://decoder.gd").new()
    var encoded_image = encoder.encode_marker()
    var marker = decoder.decode_marker(encoded_image)
    if marker.is_empty():
        push_error("Safe artifact marker verification failed.")
    else:
        print("Verified local marker: ", marker)
    encoder.free()
    decoder.free()
    var local_sink = preload("res://network.gd").new()
    local_sink.emit_synthetic_demo_events()
    local_sink.free()

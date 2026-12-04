extends Node

const MARKER = "ARTIFACT-DEMO:SAFE-MARKER"
const HEADER_SIZE = 4

func decode_marker(image: Image) -> String:
    if image == null or image.get_width() * image.get_height() < HEADER_SIZE * 8:
        return ""
    var payload_size = 0
    for i in range(HEADER_SIZE):
        payload_size = (payload_size << 8) | _read_byte(image, i)
    if payload_size != MARKER.to_utf8_buffer().size():
        return ""
    if (HEADER_SIZE + payload_size) * 8 > image.get_width() * image.get_height():
        return ""
    var payload = PackedByteArray()
    for i in range(payload_size):
        payload.append(_read_byte(image, HEADER_SIZE + i))
    var decoded = payload.get_string_from_utf8()
    if decoded != MARKER:
        return ""
    return decoded

func _read_byte(image: Image, byte_index: int) -> int:
    var value = 0
    for bit_index in range(8):
        var pixel_index = byte_index * 8 + bit_index
        var x = pixel_index % image.get_width()
        var y = int(pixel_index / image.get_width())
        var red = int(round(image.get_pixel(x, y).r * 255.0))
        value = (value << 1) | (red & 1)
    return value

extends Node

const MARKER = "ARTIFACT-DEMO:SAFE-MARKER"
const HEADER_SIZE = 4

func encode_marker() -> Image:
    var image = Image.create(128, 128, false, Image.FORMAT_RGBA8)
    image.fill(Color(0.42, 0.57, 0.68, 1.0))
    var payload = MARKER.to_utf8_buffer()
    var payload_size = payload.size()
    var required_bits = (HEADER_SIZE + payload.size()) * 8
    if required_bits > image.get_width() * image.get_height():
        return null
    for i in range(HEADER_SIZE):
        payload.insert(i, (payload_size >> ((HEADER_SIZE - i - 1) * 8)) & 255)
    var bit_index = 0
    for y in range(image.get_height()):
        for x in range(image.get_width()):
            if bit_index >= required_bits:
                return image
            var byte_index = int(bit_index / 8)
            var shift = 7 - (bit_index % 8)
            var bit = (int(payload[byte_index]) >> shift) & 1
            var color = image.get_pixel(x, y)
            var red = int(round(color.r * 255.0))
            red = (red & 254) | bit
            image.set_pixel(x, y, Color8(red, int(round(color.g * 255.0)), int(round(color.b * 255.0)), 255))
            bit_index += 1
    return image

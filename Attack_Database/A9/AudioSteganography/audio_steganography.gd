extends SceneTree

const MAGIC := PackedByteArray([0x41, 0x53, 0x54, 0x47]) # "ASTG"
const HEADER_SIZE := 8 # Four-byte signature and four-byte payload length.


class WavInfo:
	var data_offset: int
	var data_size: int
	var channels: int
	var block_align: int
	var bits_per_sample: int
	var bytes_per_sample: int
	var sample_count: int

	func _init(p_data_offset: int, p_data_size: int, p_channels: int, p_block_align: int, p_bits_per_sample: int) -> void:
		data_offset = p_data_offset
		data_size = p_data_size
		channels = p_channels
		block_align = p_block_align
		bits_per_sample = p_bits_per_sample
		bytes_per_sample = p_bits_per_sample / 8
		sample_count = int(p_data_size / p_block_align) * p_channels

	func get_sample_offset(sample_index: int) -> int:
		var frame := int(sample_index / channels)
		var channel := sample_index % channels
		var offset := data_offset + frame * block_align + channel * bytes_per_sample
		if sample_index < 0 or offset >= data_offset + data_size:
			return -1
		return offset

	static func parse(bytes: PackedByteArray) -> Dictionary:
		if bytes.size() < 12 \
				or bytes.slice(0, 4).get_string_from_ascii() != "RIFF" \
				or bytes.slice(8, 12).get_string_from_ascii() != "WAVE":
			return {"error": "Audio must be a RIFF/WAVE file."}

		var channels := 0
		var block_align := 0
		var bits_per_sample := 0
		var format_tag := 0
		var data_offset := -1
		var data_size := 0

		var offset := 12
		while offset <= bytes.size() - 8:
			var chunk_id := bytes.slice(offset, offset + 4).get_string_from_ascii()
			var raw_chunk_size := bytes.decode_u32(offset + 4)
			var chunk_data := offset + 8
			var chunk_end := chunk_data + raw_chunk_size
			if chunk_end > bytes.size() or raw_chunk_size > 0x7FFFFFFF:
				return {"error": "WAV chunk '%s' extends beyond the file." % chunk_id}

			if chunk_id == "fmt ":
				if raw_chunk_size < 16:
					return {"error": "WAV format chunk is incomplete."}
				format_tag = bytes.decode_u16(chunk_data)
				channels = bytes.decode_u16(chunk_data + 2)
				block_align = bytes.decode_u16(chunk_data + 12)
				bits_per_sample = bytes.decode_u16(chunk_data + 14)
				if format_tag == 0xFFFE and raw_chunk_size >= 40:
					format_tag = bytes.decode_u16(chunk_data + 24)
			elif chunk_id == "data" and data_offset < 0:
				data_offset = chunk_data
				data_size = raw_chunk_size

			var next := chunk_end + (raw_chunk_size & 1)
			if next > 0x7FFFFFFF:
				break
			offset = next

		if format_tag != 1:
			return {"error": "WAV must contain integer PCM audio (format tag 1)."}
		if data_offset < 0:
			return {"error": "WAV does not contain an audio data chunk."}
		if channels <= 0 or block_align <= 0 or not (bits_per_sample in [8, 16, 24, 32]):
			return {"error": "Only 8-, 16-, 24-, and 32-bit integer PCM WAV is supported."}

		var bytes_per_sample := bits_per_sample / 8
		if block_align < channels * bytes_per_sample or int(data_size / block_align) == 0:
			return {"error": "WAV sample data is empty or has an invalid block alignment."}

		return {"wav": WavInfo.new(data_offset, data_size, channels, block_align, bits_per_sample)}


func _initialize() -> void:
	var args := OS.get_cmdline_user_args()
	var code := _run_cli(args)
	quit(code)


func _run_cli(args: PackedStringArray) -> int:
	if args.is_empty() or args[0] in ["-h", "--help", "help"]:
		_print_usage()
		return 2 if args.is_empty() else 0

	var cmd := args[0].to_lower()
	match cmd:
		"encode":
			return encode_cmd(args)
		"decode":
			return decode_cmd(args)
		_:
			printerr("Error: Unknown command '%s'." % args[0])
			return 1


func encode_cmd(args: PackedStringArray) -> int:
	if args.size() < 3 or args.size() > 4:
		printerr("Error: encode requires an input audio file, message, and optional output WAV path.")
		return 1

	var input_path := ProjectSettings.globalize_path(args[1])
	var message := args[2]
	var output_path := ""
	if args.size() == 4:
		output_path = ProjectSettings.globalize_path(args[3])
	else:
		var base := input_path.get_basename()
		output_path = base + "_encoded.wav"

	if not FileAccess.file_exists(input_path):
		printerr("Error: Input audio file was not found: %s" % input_path)
		return 1
	if input_path == output_path:
		printerr("Error: Choose an output path different from the input file.")
		return 1

	var payload := message.to_utf8_buffer()
	if payload.is_empty():
		printerr("Error: The message must not be empty.")
		return 1
	if payload.size() > 0xFFFFFFFF:
		printerr("Error: The message is too large.")
		return 1

	var converted_path := ""
	var wav_input := input_path
	if input_path.get_extension().to_lower() != "wav":
		var conv := _convert_to_pcm_wav(input_path)
		if conv.has("error"):
			printerr("Error: %s" % conv["error"])
			return 1
		converted_path = conv["path"]
		wav_input = converted_path

	var wav_bytes := FileAccess.get_file_as_bytes(wav_input)
	if wav_bytes.is_empty() and FileAccess.get_open_error() != OK:
		_cleanup_temp(converted_path)
		printerr("Error: Failed to read WAV file: %s" % wav_input)
		return 1

	var parsed := WavInfo.parse(wav_bytes)
	if parsed.has("error"):
		_cleanup_temp(converted_path)
		printerr("Error: %s" % parsed["error"])
		return 1
	var wav: WavInfo = parsed["wav"]

	var framed_payload := PackedByteArray()
	framed_payload.resize(HEADER_SIZE + payload.size())
	for i in range(4):
		framed_payload[i] = MAGIC[i]
	framed_payload.encode_u32(4, payload.size())
	for i in range(payload.size()):
		framed_payload[HEADER_SIZE + i] = payload[i]

	var required_bits := framed_payload.size() * 8
	if required_bits > wav.sample_count:
		_cleanup_temp(converted_path)
		var available_bytes := maxi(0, int(wav.sample_count / 8) - HEADER_SIZE)
		printerr("Error: Audio capacity is too small: the message needs %d bytes including its header, but this file can hold about %d payload bytes." % [framed_payload.size(), available_bytes])
		return 1

	for bit_index in range(required_bits):
		var byte_index := int(bit_index / 8)
		var bit_in_byte := 7 - (bit_index % 8)
		var bit := (framed_payload[byte_index] >> bit_in_byte) & 1
		var sample_offset := wav.get_sample_offset(bit_index)
		if sample_offset < 0:
			_cleanup_temp(converted_path)
			printerr("Error: Payload extends beyond the WAV sample data.")
			return 1
		wav_bytes[sample_offset] = (wav_bytes[sample_offset] & 0xFE) | bit

	var out_dir := output_path.get_base_dir()
	if not out_dir.is_empty():
		DirAccess.make_dir_recursive_absolute(out_dir)

	var out_file := FileAccess.open(output_path, FileAccess.WRITE)
	if out_file == null:
		_cleanup_temp(converted_path)
		printerr("Error: Failed to write output WAV: %s" % output_path)
		return 1
	out_file.store_buffer(wav_bytes)
	out_file.close()

	_cleanup_temp(converted_path)
	print("Encoded %d characters (%d UTF-8 bytes) into: %s" % [message.length(), payload.size(), output_path])
	print("Output is uncompressed PCM WAV. Keep it as WAV; MP3/AAC conversion will destroy the hidden bits.")
	return 0


func decode_cmd(args: PackedStringArray) -> int:
	if args.size() < 2 or args.size() > 3:
		printerr("Error: decode requires an encoded WAV path and optional text output path.")
		return 1

	var input_path := ProjectSettings.globalize_path(args[1])
	if not FileAccess.file_exists(input_path):
		printerr("Error: Encoded WAV file was not found: %s" % input_path)
		return 1

	var wav_bytes := FileAccess.get_file_as_bytes(input_path)
	var parsed := WavInfo.parse(wav_bytes)
	if parsed.has("error"):
		printerr("Error: %s" % parsed["error"])
		return 1
	var wav: WavInfo = parsed["wav"]

	if wav.sample_count < HEADER_SIZE * 8:
		printerr("Error: This WAV is too short to contain an encoded message.")
		return 1

	var signature := _read_embedded_bytes(wav_bytes, wav, 0, MAGIC.size())
	if signature != MAGIC:
		printerr("Error: No Audio Steganography payload was found in this WAV.")
		return 1

	var length_bytes := _read_embedded_bytes(wav_bytes, wav, MAGIC.size() * 8, 4)
	var payload_length := length_bytes.decode_u32(0)
	var required_samples := (HEADER_SIZE + payload_length) * 8
	if required_samples > wav.sample_count or payload_length > 0x7FFFFFFF:
		printerr("Error: The encoded payload length is invalid or the audio was changed after encoding.")
		return 1

	var payload := _read_embedded_bytes(wav_bytes, wav, HEADER_SIZE * 8, payload_length)
	if not _is_valid_utf8(payload):
		printerr("Error: The payload is not valid UTF-8; the WAV may have been altered.")
		return 1

	var message := payload.get_string_from_utf8()
	print("Decoded message:")
	print(message)

	if args.size() == 3:
		var output_path := ProjectSettings.globalize_path(args[2])
		var out_dir := output_path.get_base_dir()
		if not out_dir.is_empty():
			DirAccess.make_dir_recursive_absolute(out_dir)
		var out_file := FileAccess.open(output_path, FileAccess.WRITE)
		if out_file == null:
			printerr("Error: Failed to write decoded text to: %s" % output_path)
			return 1
		out_file.store_buffer(payload)
		out_file.close()
		print("Saved decoded text to: %s" % output_path)

	return 0


func _read_embedded_bytes(wav_bytes: PackedByteArray, wav: WavInfo, start_bit: int, byte_count: int) -> PackedByteArray:
	var result := PackedByteArray()
	result.resize(byte_count)
	result.fill(0)
	for i in range(byte_count * 8):
		var sample_index := start_bit + i
		var sample_offset := wav.get_sample_offset(sample_index)
		var bit := wav_bytes[sample_offset] & 1
		var idx := int(i / 8)
		result[idx] = result[idx] | (bit << (7 - (i % 8)))
	return result


func _convert_to_pcm_wav(input_path: String) -> Dictionary:
	var temp_path := OS.get_temp_dir().path_join("audio-steg-%d-%d.wav" % [Time.get_ticks_usec(), randi()])
	var output := []
	var exit_code := -1

	var ffmpeg_args := PackedStringArray(["-nostdin", "-y", "-i", input_path, "-vn", "-c:a", "pcm_s16le", "-f", "wav", temp_path])
	exit_code = OS.execute("ffmpeg", ffmpeg_args, output, true)
	if exit_code != 0 and OS.get_name() == "macOS" and FileAccess.file_exists("/usr/bin/afconvert"):
		output.clear()
		var af_args := PackedStringArray([input_path, temp_path, "-f", "WAVE", "-d", "LEI16"])
		exit_code = OS.execute("/usr/bin/afconvert", af_args, output, true)

	if exit_code != 0:
		_cleanup_temp(temp_path)
		return {
			"error": "Audio conversion failed. Install ffmpeg or convert the audio to uncompressed PCM WAV first."
		}

	var check := WavInfo.parse(FileAccess.get_file_as_bytes(temp_path))
	if check.has("error"):
		_cleanup_temp(temp_path)
		return check

	return {"path": temp_path}


func _cleanup_temp(path: String) -> void:
	if not path.is_empty() and FileAccess.file_exists(path):
		DirAccess.remove_absolute(path)


func _is_valid_utf8(data: PackedByteArray) -> bool:
	var i := 0
	var n := data.size()
	while i < n:
		var c := data[i]
		if c <= 0x7F:
			i += 1
		elif (c & 0xE0) == 0xC0:
			if i + 1 >= n or (data[i + 1] & 0xC0) != 0x80:
				return false
			var cp := ((c & 0x1F) << 6) | (data[i + 1] & 0x3F)
			if cp < 0x80:
				return false
			i += 2
		elif (c & 0xF0) == 0xE0:
			if i + 2 >= n or (data[i + 1] & 0xC0) != 0x80 or (data[i + 2] & 0xC0) != 0x80:
				return false
			var cp := ((c & 0x0F) << 12) | ((data[i + 1] & 0x3F) << 6) | (data[i + 2] & 0x3F)
			if cp < 0x800 or (cp >= 0xD800 and cp <= 0xDFFF):
				return false
			i += 3
		elif (c & 0xF8) == 0xF0:
			if i + 3 >= n or (data[i + 1] & 0xC0) != 0x80 or (data[i + 2] & 0xC0) != 0x80 or (data[i + 3] & 0xC0) != 0x80:
				return false
			var cp := ((c & 0x07) << 18) | ((data[i + 1] & 0x3F) << 12) | ((data[i + 2] & 0x3F) << 6) | (data[i + 3] & 0x3F)
			if cp < 0x10000 or cp > 0x10FFFF:
				return false
			i += 4
		else:
			return false
	return true


func _print_usage() -> void:
	print("Audio LSB Steganography (PCM WAV)")
	print("")
	print("Usage:")
	print("  godot --headless --script audio_steganography.gd -- encode <audio-file> <message> [output.wav]")
	print("  godot --headless --script audio_steganography.gd -- decode <encoded.wav> [decoded.txt]")
	print("")
	print("Non-WAV input is converted to PCM WAV with ffmpeg, or macOS afconvert.")

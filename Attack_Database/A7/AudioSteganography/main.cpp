#include <algorithm>
#include <cstdint>
#include <cstdlib>
#include <cstring>
#include <filesystem>
#include <fstream>
#include <iostream>
#include <random>
#include <sstream>
#include <stdexcept>
#include <string>
#include <vector>

#ifdef _WIN32
#include <windows.h>
#else
#include <sys/wait.h>
#include <unistd.h>
#endif

namespace fs = std::filesystem;

static constexpr uint8_t MAGIC[4] = {'A', 'S', 'T', 'G'};
static constexpr int HEADER_SIZE = 8; // 4-byte signature + 4-byte payload length

static uint16_t read_u16_le(const std::vector<uint8_t>& buf, size_t offset) {
    return static_cast<uint16_t>(buf[offset]) |
           (static_cast<uint16_t>(buf[offset + 1]) << 8);
}

static uint32_t read_u32_le(const std::vector<uint8_t>& buf, size_t offset) {
    return static_cast<uint32_t>(buf[offset]) |
           (static_cast<uint32_t>(buf[offset + 1]) << 8) |
           (static_cast<uint32_t>(buf[offset + 2]) << 16) |
           (static_cast<uint32_t>(buf[offset + 3]) << 24);
}

static void write_u32_le(std::vector<uint8_t>& buf, size_t offset, uint32_t value) {
    buf[offset]     = static_cast<uint8_t>(value & 0xFF);
    buf[offset + 1] = static_cast<uint8_t>((value >> 8) & 0xFF);
    buf[offset + 2] = static_cast<uint8_t>((value >> 16) & 0xFF);
    buf[offset + 3] = static_cast<uint8_t>((value >> 24) & 0xFF);
}

static bool is_valid_utf8(const std::vector<uint8_t>& data) {
    size_t i = 0;
    size_t n = data.size();
    while (i < n) {
        uint8_t c = data[i];
        if (c <= 0x7F) {
            i++;
        } else if ((c & 0xE0) == 0xC0) {
            if (i + 1 >= n || (data[i + 1] & 0xC0) != 0x80) return false;
            uint32_t cp = ((c & 0x1F) << 6) | (data[i + 1] & 0x3F);
            if (cp < 0x80) return false;
            i += 2;
        } else if ((c & 0xF0) == 0xE0) {
            if (i + 2 >= n || (data[i + 1] & 0xC0) != 0x80 || (data[i + 2] & 0xC0) != 0x80) return false;
            uint32_t cp = ((c & 0x0F) << 12) | ((data[i + 1] & 0x3F) << 6) | (data[i + 2] & 0x3F);
            if (cp < 0x800 || (cp >= 0xD800 && cp <= 0xDFFF)) return false;
            i += 3;
        } else if ((c & 0xF8) == 0xF0) {
            if (i + 3 >= n || (data[i + 1] & 0xC0) != 0x80 ||
                (data[i + 2] & 0xC0) != 0x80 || (data[i + 3] & 0xC0) != 0x80) return false;
            uint32_t cp = ((c & 0x07) << 18) | ((data[i + 1] & 0x3F) << 12) |
                          ((data[i + 2] & 0x3F) << 6) | (data[i + 3] & 0x3F);
            if (cp < 0x10000 || cp > 0x10FFFF) return false;
            i += 4;
        } else {
            return false;
        }
    }
    return true;
}

static std::vector<uint8_t> read_all_bytes(const fs::path& path) {
    std::ifstream file(path, std::ios::binary | std::ios::ate);
    if (!file) {
        throw std::runtime_error("Failed to open file: " + path.string());
    }
    std::streamsize size = file.tellg();
    file.seekg(0, std::ios::beg);
    std::vector<uint8_t> buffer(static_cast<size_t>(size));
    if (size > 0 && !file.read(reinterpret_cast<char*>(buffer.data()), size)) {
        throw std::runtime_error("Failed to read file: " + path.string());
    }
    return buffer;
}

static void write_all_bytes(const fs::path& path, const std::vector<uint8_t>& data) {
    if (path.has_parent_path()) {
        fs::create_directories(path.parent_path());
    }
    std::ofstream file(path, std::ios::binary);
    if (!file) {
        throw std::runtime_error("Failed to open output file: " + path.string());
    }
    if (!data.empty()) {
        file.write(reinterpret_cast<const char*>(data.data()), static_cast<std::streamsize>(data.size()));
    }
    if (!file) {
        throw std::runtime_error("Failed to write output file: " + path.string());
    }
}

class WavInfo {
public:
    int data_offset;
    int data_size;
    int channels;
    int block_align;
    int bits_per_sample;
    int bytes_per_sample;
    int64_t sample_count;

    WavInfo(int data_off, int data_sz, int ch, int blk_align, int bps)
        : data_offset(data_off),
          data_size(data_sz),
          channels(ch),
          block_align(blk_align),
          bits_per_sample(bps),
          bytes_per_sample(bps / 8),
          sample_count(static_cast<int64_t>(data_sz / blk_align) * ch) {}

    size_t get_sample_offset(int64_t sample_index) const {
        int64_t frame = sample_index / channels;
        int channel = static_cast<int>(sample_index % channels);
        int64_t offset = static_cast<int64_t>(data_offset) + frame * block_align + channel * bytes_per_sample;
        if (sample_index < 0 || offset >= static_cast<int64_t>(data_offset) + data_size) {
            throw std::runtime_error("Payload extends beyond the WAV sample data.");
        }
        return static_cast<size_t>(offset);
    }

    static WavInfo parse(const std::vector<uint8_t>& bytes) {
        if (bytes.size() < 12 ||
            std::memcmp(bytes.data(), "RIFF", 4) != 0 ||
            std::memcmp(bytes.data() + 8, "WAVE", 4) != 0) {
            throw std::runtime_error("Audio must be a RIFF/WAVE file.");
        }

        int channels = 0;
        int block_align = 0;
        int bits_per_sample = 0;
        int format_tag = 0;
        int data_offset = -1;
        int data_size = 0;

        size_t offset = 12;
        while (offset + 8 <= bytes.size()) {
            std::string chunk_id(reinterpret_cast<const char*>(bytes.data() + offset), 4);
            uint32_t raw_chunk_size = read_u32_le(bytes, offset + 4);
            uint64_t chunk_data_u64 = static_cast<uint64_t>(offset) + 8;
            uint64_t chunk_end_u64 = chunk_data_u64 + raw_chunk_size;
            if (chunk_end_u64 > bytes.size() || raw_chunk_size > static_cast<uint32_t>(INT32_MAX)) {
                throw std::runtime_error("WAV chunk '" + chunk_id + "' extends beyond the file.");
            }
            int chunk_data = static_cast<int>(chunk_data_u64);
            int chunk_size = static_cast<int>(raw_chunk_size);

            if (chunk_id == "fmt ") {
                if (chunk_size < 16) {
                    throw std::runtime_error("WAV format chunk is incomplete.");
                }
                format_tag = read_u16_le(bytes, chunk_data);
                channels = read_u16_le(bytes, chunk_data + 2);
                block_align = read_u16_le(bytes, chunk_data + 12);
                bits_per_sample = read_u16_le(bytes, chunk_data + 14);
                if (format_tag == 0xFFFE && chunk_size >= 40) {
                    format_tag = read_u16_le(bytes, chunk_data + 24);
                }
            } else if (chunk_id == "data" && data_offset < 0) {
                data_offset = chunk_data;
                data_size = chunk_size;
            }

            uint64_t next = chunk_end_u64 + (raw_chunk_size & 1U);
            if (next > static_cast<uint64_t>(INT32_MAX)) {
                break;
            }
            offset = static_cast<size_t>(next);
        }

        if (format_tag != 1) {
            throw std::runtime_error("WAV must contain integer PCM audio (format tag 1).");
        }
        if (data_offset < 0) {
            throw std::runtime_error("WAV does not contain an audio data chunk.");
        }
        if (channels <= 0 || block_align <= 0 ||
            !(bits_per_sample == 8 || bits_per_sample == 16 || bits_per_sample == 24 || bits_per_sample == 32)) {
            throw std::runtime_error("Only 8-, 16-, 24-, and 32-bit integer PCM WAV is supported.");
        }
        int bytes_per_sample = bits_per_sample / 8;
        if (block_align < channels * bytes_per_sample || data_size / block_align == 0) {
            throw std::runtime_error("WAV sample data is empty or has an invalid block alignment.");
        }

        return WavInfo(data_offset, data_size, channels, block_align, bits_per_sample);
    }
};

static std::vector<uint8_t> read_embedded_bytes(const std::vector<uint8_t>& wav_bytes,
                                                const WavInfo& wav,
                                                int64_t start_bit,
                                                size_t byte_count) {
    std::vector<uint8_t> result(byte_count, 0);
    for (int64_t i = 0; i < static_cast<int64_t>(byte_count) * 8; ++i) {
        int64_t sample_index = start_bit + i;
        size_t sample_offset = wav.get_sample_offset(sample_index);
        uint8_t bit = wav_bytes[sample_offset] & 1U;
        result[static_cast<size_t>(i / 8)] |= static_cast<uint8_t>(bit << (7 - (i % 8)));
    }
    return result;
}

static std::string to_lower(std::string s) {
    std::transform(s.begin(), s.end(), s.begin(), [](unsigned char c) {
        return static_cast<char>(std::tolower(c));
    });
    return s;
}

static std::string find_executable(const std::string& name) {
    const char* path_env = std::getenv("PATH");
    if (!path_env) return "";
#ifdef _WIN32
    char sep = ';';
#else
    char sep = ':';
#endif
    std::stringstream ss(path_env);
    std::string dir;
    while (std::getline(ss, dir, sep)) {
        if (dir.empty()) continue;
        fs::path candidate = fs::path(dir) / name;
        if (fs::exists(candidate) && fs::is_regular_file(candidate)) {
            return candidate.string();
        }
#ifdef _WIN32
        fs::path candidate_exe = fs::path(dir) / (name + ".exe");
        if (fs::exists(candidate_exe) && fs::is_regular_file(candidate_exe)) {
            return candidate_exe.string();
        }
#endif
    }
    return "";
}

static std::string random_hex(size_t len) {
    static const char hex_chars[] = "0123456789abcdef";
    std::random_device rd;
    std::mt19937 gen(rd());
    std::uniform_int_distribution<> dis(0, 15);
    std::string out;
    out.reserve(len);
    for (size_t i = 0; i < len; ++i) {
        out.push_back(hex_chars[dis(gen)]);
    }
    return out;
}

static void run_process(const std::string& executable, const std::vector<std::string>& args) {
#ifdef _WIN32
    std::string cmd = "\"" + executable + "\"";
    for (const auto& a : args) {
        cmd += " \"" + a + "\"";
    }
    int rc = std::system(cmd.c_str());
    if (rc != 0) {
        throw std::runtime_error("Audio conversion failed with exit code " + std::to_string(rc));
    }
#else
    pid_t pid = fork();
    if (pid < 0) {
        throw std::runtime_error("Could not fork process for " + executable);
    }
    if (pid == 0) {
        std::vector<char*> argv;
        argv.push_back(const_cast<char*>(executable.c_str()));
        for (const auto& a : args) {
            argv.push_back(const_cast<char*>(a.c_str()));
        }
        argv.push_back(nullptr);
        execv(executable.c_str(), argv.data());
        _exit(127);
    }
    int status = 0;
    if (waitpid(pid, &status, 0) < 0 || !WIFEXITED(status) || WEXITSTATUS(status) != 0) {
        throw std::runtime_error("Audio conversion failed.");
    }
#endif
}

static fs::path convert_to_pcm_wav(const fs::path& input_path) {
    fs::path output_path = fs::temp_directory_path() / ("audio-steg-" + random_hex(32) + ".wav");
    try {
        std::string ffmpeg = find_executable("ffmpeg");
        if (!ffmpeg.empty()) {
            run_process(ffmpeg, {"-nostdin", "-y", "-i", input_path.string(), "-vn", "-c:a", "pcm_s16le", "-f", "wav", output_path.string()});
        }
#ifdef __APPLE__
        else if (fs::exists("/usr/bin/afconvert")) {
            run_process("/usr/bin/afconvert", {input_path.string(), output_path.string(), "-f", "WAVE", "-d", "LEI16"});
        }
#endif
        else {
            throw std::runtime_error(
                "Input is not WAV. Install ffmpeg or convert the audio to uncompressed PCM WAV first. "
                "On macOS, the built-in afconvert utility is used automatically.");
        }

        auto converted_bytes = read_all_bytes(output_path);
        (void)WavInfo::parse(converted_bytes);
        return output_path;
    } catch (...) {
        std::error_code ec;
        if (fs::exists(output_path, ec)) {
            fs::remove(output_path, ec);
        }
        throw;
    }
}

static int encode_cmd(int argc, char* argv[]) {
    if (argc < 4 || argc > 5) {
        throw std::invalid_argument("encode requires an input audio file, message, and optional output WAV path.");
    }

    fs::path input_path = fs::absolute(argv[2]);
    std::string message = argv[3];
    fs::path output_path = (argc == 5)
        ? fs::absolute(argv[4])
        : (input_path.parent_path() / (input_path.stem().string() + "_encoded.wav"));

    if (!fs::exists(input_path)) {
        throw std::runtime_error("Input audio file was not found: " + input_path.string());
    }
    if (input_path == output_path) {
        throw std::invalid_argument("Choose an output path different from the input file.");
    }

    std::vector<uint8_t> payload(message.begin(), message.end());
    if (payload.empty()) {
        throw std::invalid_argument("The message must not be empty.");
    }
    if (payload.size() > UINT32_MAX) {
        throw std::invalid_argument("The message is too large.");
    }

    fs::path converted_path;
    fs::path wav_input = input_path;

    try {
        if (to_lower(input_path.extension().string()) != ".wav") {
            converted_path = convert_to_pcm_wav(input_path);
            wav_input = converted_path;
        }

        std::vector<uint8_t> wav_bytes = read_all_bytes(wav_input);
        WavInfo wav = WavInfo::parse(wav_bytes);

        std::vector<uint8_t> framed_payload(HEADER_SIZE + payload.size());
        std::memcpy(framed_payload.data(), MAGIC, 4);
        write_u32_le(framed_payload, 4, static_cast<uint32_t>(payload.size()));
        std::memcpy(framed_payload.data() + HEADER_SIZE, payload.data(), payload.size());

        int64_t required_bits = static_cast<int64_t>(framed_payload.size()) * 8;
        if (required_bits > wav.sample_count) {
            double available_bytes = std::max(0.0, (static_cast<double>(wav.sample_count) / 8.0) - HEADER_SIZE);
            throw std::runtime_error(
                "Audio capacity is too small: the message needs " + std::to_string(framed_payload.size()) +
                " bytes including its header, but this file can hold about " +
                std::to_string(static_cast<int64_t>(available_bytes)) + " payload bytes.");
        }

        for (int64_t bit_index = 0; bit_index < required_bits; ++bit_index) {
            size_t byte_index = static_cast<size_t>(bit_index / 8);
            int bit_in_byte = 7 - static_cast<int>(bit_index % 8);
            uint8_t bit = (framed_payload[byte_index] >> bit_in_byte) & 1U;
            size_t sample_offset = wav.get_sample_offset(bit_index);
            wav_bytes[sample_offset] = static_cast<uint8_t>((wav_bytes[sample_offset] & 0xFEU) | bit);
        }

        write_all_bytes(output_path, wav_bytes);
        std::cout << "Encoded " << message.size() << " characters (" << payload.size()
                  << " UTF-8 bytes) into: " << output_path.string() << "\n";
        std::cout << "Output is uncompressed PCM WAV. Keep it as WAV; MP3/AAC conversion will destroy the hidden bits.\n";

        if (!converted_path.empty()) {
            std::error_code ec;
            fs::remove(converted_path, ec);
        }
        return 0;
    } catch (...) {
        if (!converted_path.empty()) {
            std::error_code ec;
            fs::remove(converted_path, ec);
        }
        throw;
    }
}

static int decode_cmd(int argc, char* argv[]) {
    if (argc < 3 || argc > 4) {
        throw std::invalid_argument("decode requires an encoded WAV path and optional text output path.");
    }

    fs::path input_path = fs::absolute(argv[2]);
    if (!fs::exists(input_path)) {
        throw std::runtime_error("Encoded WAV file was not found: " + input_path.string());
    }

    std::vector<uint8_t> wav_bytes = read_all_bytes(input_path);
    WavInfo wav = WavInfo::parse(wav_bytes);

    if (wav.sample_count < HEADER_SIZE * 8) {
        throw std::runtime_error("This WAV is too short to contain an encoded message.");
    }

    std::vector<uint8_t> signature = read_embedded_bytes(wav_bytes, wav, 0, 4);
    if (std::memcmp(signature.data(), MAGIC, 4) != 0) {
        throw std::runtime_error("No Audio Steganography payload was found in this WAV.");
    }

    std::vector<uint8_t> length_bytes = read_embedded_bytes(wav_bytes, wav, 4 * 8, 4);
    uint32_t payload_length = read_u32_le(length_bytes, 0);
    int64_t required_samples = (static_cast<int64_t>(HEADER_SIZE) + payload_length) * 8;
    if (required_samples > wav.sample_count || payload_length > static_cast<uint32_t>(INT32_MAX)) {
        throw std::runtime_error("The encoded payload length is invalid or the audio was changed after encoding.");
    }

    std::vector<uint8_t> payload = read_embedded_bytes(wav_bytes, wav, HEADER_SIZE * 8, payload_length);
    if (!is_valid_utf8(payload)) {
        throw std::runtime_error("The payload is not valid UTF-8; the WAV may have been altered.");
    }

    std::string message(payload.begin(), payload.end());
    std::cout << "Decoded message:\n" << message << "\n";

    if (argc == 4) {
        fs::path output_path = fs::absolute(argv[3]);
        write_all_bytes(output_path, payload);
        std::cout << "Saved decoded text to: " << output_path.string() << "\n";
    }
    return 0;
}

static void print_usage(const char* prog) {
    std::cout << "Audio LSB Steganography (PCM WAV)\n\n"
              << "Usage:\n"
              << "  " << prog << " encode <audio-file> <message> [output.wav]\n"
              << "  " << prog << " decode <encoded.wav> [decoded.txt]\n\n"
              << "Non-WAV input is converted to PCM WAV with ffmpeg, or macOS afconvert.\n";
}

int main(int argc, char* argv[]) {
    try {
        if (argc < 2 || std::string(argv[1]) == "-h" ||
            std::string(argv[1]) == "--help" || std::string(argv[1]) == "help") {
            print_usage(argv[0]);
            return argc < 2 ? 2 : 0;
        }

        std::string cmd = to_lower(argv[1]);
        if (cmd == "encode") {
            return encode_cmd(argc, argv);
        } else if (cmd == "decode") {
            return decode_cmd(argc, argv);
        } else {
            throw std::invalid_argument("Unknown command '" + std::string(argv[1]) + "'.");
        }
    } catch (const std::exception& ex) {
        std::cerr << "Error: " << ex.what() << "\n";
        return 1;
    }
}

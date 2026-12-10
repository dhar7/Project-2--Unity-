using System.Buffers.Binary;
using System.Diagnostics;
using System.Text;

internal static class Program
{
    private static readonly byte[] Magic = Encoding.ASCII.GetBytes("ASTG");
    private const int HeaderSize = 8; // Four-byte signature and four-byte payload length.

    private static int Main(string[] args)
    {
        try
        {
            if (args.Length == 0 || args[0] is "-h" or "--help" or "help")
            {
                PrintUsage();
                return args.Length == 0 ? 2 : 0;
            }

            return args[0].ToLowerInvariant() switch
            {
                "encode" => Encode(args),
                "decode" => Decode(args),
                _ => throw new ArgumentException($"Unknown command '{args[0]}'.")
            };
        }
        catch (Exception ex)
        {
            Console.Error.WriteLine($"Error: {ex.Message}");
            return 1;
        }
    }

    private static int Encode(string[] args)
    {
        if (args.Length is < 3 or > 4)
            throw new ArgumentException("encode requires an input audio file, message, and optional output WAV path.");

        string inputPath = Path.GetFullPath(args[1]);
        string message = args[2];
        string outputPath = Path.GetFullPath(args.Length == 4
            ? args[3]
            : Path.Combine(Path.GetDirectoryName(inputPath)!, Path.GetFileNameWithoutExtension(inputPath) + "_encoded.wav"));
        if (!File.Exists(inputPath))
            throw new FileNotFoundException("Input audio file was not found.", inputPath);
        if (string.Equals(inputPath, outputPath, StringComparison.Ordinal))
            throw new ArgumentException("Choose an output path different from the input file.");

        byte[] payload = Encoding.UTF8.GetBytes(message);
        if (payload.Length == 0)
            throw new ArgumentException("The message must not be empty.");
        if ((ulong)payload.Length > uint.MaxValue)
            throw new ArgumentException("The message is too large.");

        string? convertedPath = null;
        string wavInput = inputPath;
        try
        {
            if (!string.Equals(Path.GetExtension(inputPath), ".wav", StringComparison.OrdinalIgnoreCase))
            {
                convertedPath = ConvertToPcmWav(inputPath);
                wavInput = convertedPath;
            }

            byte[] wavBytes = File.ReadAllBytes(wavInput);
            WavInfo wav = WavInfo.Parse(wavBytes);
            byte[] framedPayload = new byte[HeaderSize + payload.Length];
            Magic.CopyTo(framedPayload, 0);
            BinaryPrimitives.WriteUInt32LittleEndian(framedPayload.AsSpan(4, 4), (uint)payload.Length);
            payload.CopyTo(framedPayload, HeaderSize);

            long requiredBits = (long)framedPayload.Length * 8;
            if (requiredBits > wav.SampleCount)
            {
                double availableBytes = Math.Max(0, (wav.SampleCount / 8.0) - HeaderSize);
                throw new InvalidOperationException(
                    $"Audio capacity is too small: the message needs {framedPayload.Length} bytes including its header, " +
                    $"but this file can hold about {availableBytes:0} payload bytes.");
            }

            for (long bitIndex = 0; bitIndex < requiredBits; bitIndex++)
            {
                int byteIndex = (int)(bitIndex / 8);
                int bitInByte = 7 - (int)(bitIndex % 8);
                int bit = (framedPayload[byteIndex] >> bitInByte) & 1;
                int sampleOffset = wav.GetSampleOffset(bitIndex);
                wavBytes[sampleOffset] = (byte)((wavBytes[sampleOffset] & 0xFE) | bit);
            }

            Directory.CreateDirectory(Path.GetDirectoryName(outputPath)!);
            File.WriteAllBytes(outputPath, wavBytes);
            Console.WriteLine($"Encoded {message.Length} characters ({payload.Length} UTF-8 bytes) into: {outputPath}");
            Console.WriteLine("Output is uncompressed PCM WAV. Keep it as WAV; MP3/AAC conversion will destroy the hidden bits.");
            return 0;
        }
        finally
        {
            if (convertedPath is not null && File.Exists(convertedPath))
                File.Delete(convertedPath);
        }
    }

    private static int Decode(string[] args)
    {
        if (args.Length is < 2 or > 3)
            throw new ArgumentException("decode requires an encoded WAV path and optional text output path.");

        string inputPath = Path.GetFullPath(args[1]);
        if (!File.Exists(inputPath))
            throw new FileNotFoundException("Encoded WAV file was not found.", inputPath);
        byte[] wavBytes = File.ReadAllBytes(inputPath);
        WavInfo wav = WavInfo.Parse(wavBytes);

        if (wav.SampleCount < HeaderSize * 8)
            throw new InvalidDataException("This WAV is too short to contain an encoded message.");

        byte[] signature = ReadEmbeddedBytes(wavBytes, wav, 0, Magic.Length);
        if (!signature.SequenceEqual(Magic))
            throw new InvalidDataException("No Audio Steganography payload was found in this WAV.");

        byte[] lengthBytes = ReadEmbeddedBytes(wavBytes, wav, Magic.Length * 8L, 4);
        uint payloadLength = BinaryPrimitives.ReadUInt32LittleEndian(lengthBytes);
        long requiredSamples = ((long)HeaderSize + payloadLength) * 8;
        if (requiredSamples > wav.SampleCount || payloadLength > int.MaxValue)
            throw new InvalidDataException("The encoded payload length is invalid or the audio was changed after encoding.");

        byte[] payload = ReadEmbeddedBytes(wavBytes, wav, HeaderSize * 8L, (int)payloadLength);
        string message;
        try
        {
            message = new UTF8Encoding(false, true).GetString(payload);
        }
        catch (DecoderFallbackException ex)
        {
            throw new InvalidDataException("The payload is not valid UTF-8; the WAV may have been altered.", ex);
        }

        Console.WriteLine("Decoded message:");
        Console.WriteLine(message);
        if (args.Length == 3)
        {
            string outputPath = Path.GetFullPath(args[2]);
            Directory.CreateDirectory(Path.GetDirectoryName(outputPath)!);
            File.WriteAllText(outputPath, message, new UTF8Encoding(false));
            Console.WriteLine($"Saved decoded text to: {outputPath}");
        }
        return 0;
    }

    private static byte[] ReadEmbeddedBytes(byte[] wavBytes, WavInfo wav, long startBit, int byteCount)
    {
        byte[] result = new byte[byteCount];
        for (long i = 0; i < (long)byteCount * 8; i++)
        {
            long sampleIndex = startBit + i;
            int sampleOffset = wav.GetSampleOffset(sampleIndex);
            int bit = wavBytes[sampleOffset] & 1;
            result[i / 8] |= (byte)(bit << (7 - (int)(i % 8)));
        }
        return result;
    }

    private static string ConvertToPcmWav(string inputPath)
    {
        string outputPath = Path.Combine(Path.GetTempPath(), $"audio-steg-{Guid.NewGuid():N}.wav");
        try
        {
            if (FindExecutable("ffmpeg") is string ffmpeg)
            {
                Run(ffmpeg, "-nostdin", "-y", "-i", inputPath, "-vn", "-c:a", "pcm_s16le", "-f", "wav", outputPath);
            }
            else if (OperatingSystem.IsMacOS() && File.Exists("/usr/bin/afconvert"))
            {
                Run("/usr/bin/afconvert", inputPath, outputPath, "-f", "WAVE", "-d", "LEI16");
            }
            else
            {
                throw new InvalidOperationException(
                    "Input is not WAV. Install ffmpeg or convert the audio to uncompressed PCM WAV first. " +
                    "On macOS, the built-in afconvert utility is used automatically.");
            }

            // Validate the converter produced the format this encoder expects.
            _ = WavInfo.Parse(File.ReadAllBytes(outputPath));
            return outputPath;
        }
        catch
        {
            if (File.Exists(outputPath))
                File.Delete(outputPath);
            throw;
        }
    }

    private static string? FindExecutable(string name)
    {
        string? path = Environment.GetEnvironmentVariable("PATH");
        if (string.IsNullOrWhiteSpace(path))
            return null;

        foreach (string directory in path.Split(Path.PathSeparator, StringSplitOptions.RemoveEmptyEntries))
        {
            string candidate = Path.Combine(directory, name);
            if (File.Exists(candidate))
                return candidate;
        }
        return null;
    }

    private static void Run(string executable, params string[] arguments)
    {
        var startInfo = new ProcessStartInfo(executable)
        {
            UseShellExecute = false,
            RedirectStandardError = true,
            RedirectStandardOutput = true
        };
        foreach (string argument in arguments)
            startInfo.ArgumentList.Add(argument);

        using Process process = Process.Start(startInfo) ?? throw new InvalidOperationException($"Could not start {executable}.");
        Task<string> standardOutputTask = process.StandardOutput.ReadToEndAsync();
        Task<string> standardErrorTask = process.StandardError.ReadToEndAsync();
        process.WaitForExit();
        Task.WaitAll(standardOutputTask, standardErrorTask);
        if (process.ExitCode != 0)
        {
            string standardOutput = standardOutputTask.Result;
            string standardError = standardErrorTask.Result;
            string details = string.IsNullOrWhiteSpace(standardError) ? standardOutput : standardError;
            throw new InvalidOperationException($"Audio conversion failed: {details.Trim()}");
        }
    }

    private static void PrintUsage()
    {
        Console.WriteLine("Audio LSB Steganography (PCM WAV)");
        Console.WriteLine();
        Console.WriteLine("Usage:");
        Console.WriteLine("  dotnet run -- encode <audio-file> <message> [output.wav]");
        Console.WriteLine("  dotnet run -- decode <encoded.wav> [decoded.txt]");
        Console.WriteLine();
        Console.WriteLine("Non-WAV input is converted to PCM WAV with ffmpeg, or macOS afconvert.");
    }

    private sealed class WavInfo
    {
        private WavInfo(int dataOffset, int dataSize, int channels, int blockAlign, int bitsPerSample)
        {
            DataOffset = dataOffset;
            DataSize = dataSize;
            Channels = channels;
            BlockAlign = blockAlign;
            BitsPerSample = bitsPerSample;
            BytesPerSample = bitsPerSample / 8;
            SampleCount = (long)(dataSize / blockAlign) * channels;
        }

        public int DataOffset { get; }
        public int DataSize { get; }
        public int Channels { get; }
        public int BlockAlign { get; }
        public int BitsPerSample { get; }
        public int BytesPerSample { get; }
        public long SampleCount { get; }

        public int GetSampleOffset(long sampleIndex)
        {
            long frame = sampleIndex / Channels;
            int channel = (int)(sampleIndex % Channels);
            long offset = DataOffset + frame * BlockAlign + channel * BytesPerSample;
            if (sampleIndex < 0 || offset >= DataOffset + DataSize)
                throw new InvalidDataException("Payload extends beyond the WAV sample data.");
            return checked((int)offset);
        }

        public static WavInfo Parse(byte[] bytes)
        {
            if (bytes.Length < 12 || Encoding.ASCII.GetString(bytes, 0, 4) != "RIFF" ||
                Encoding.ASCII.GetString(bytes, 8, 4) != "WAVE")
                throw new InvalidDataException("Audio must be a RIFF/WAVE file.");

            int channels = 0;
            int blockAlign = 0;
            int bitsPerSample = 0;
            int formatTag = 0;
            int dataOffset = -1;
            int dataSize = 0;

            int offset = 12;
            while (offset <= bytes.Length - 8)
            {
                string chunkId = Encoding.ASCII.GetString(bytes, offset, 4);
                uint rawChunkSize = BinaryPrimitives.ReadUInt32LittleEndian(bytes.AsSpan(offset + 4, 4));
                long chunkDataLong = (long)offset + 8;
                long chunkEndLong = chunkDataLong + rawChunkSize;
                if (chunkEndLong > bytes.Length || rawChunkSize > int.MaxValue)
                    throw new InvalidDataException($"WAV chunk '{chunkId}' extends beyond the file.");
                int chunkData = (int)chunkDataLong;
                int chunkSize = (int)rawChunkSize;

                if (chunkId == "fmt ")
                {
                    if (chunkSize < 16)
                        throw new InvalidDataException("WAV format chunk is incomplete.");
                    formatTag = BinaryPrimitives.ReadUInt16LittleEndian(bytes.AsSpan(chunkData, 2));
                    channels = BinaryPrimitives.ReadUInt16LittleEndian(bytes.AsSpan(chunkData + 2, 2));
                    blockAlign = BinaryPrimitives.ReadUInt16LittleEndian(bytes.AsSpan(chunkData + 12, 2));
                    bitsPerSample = BinaryPrimitives.ReadUInt16LittleEndian(bytes.AsSpan(chunkData + 14, 2));
                    if (formatTag == 0xFFFE && chunkSize >= 40)
                        formatTag = BinaryPrimitives.ReadUInt16LittleEndian(bytes.AsSpan(chunkData + 24, 2));
                }
                else if (chunkId == "data" && dataOffset < 0)
                {
                    dataOffset = chunkData;
                    dataSize = chunkSize;
                }

                long next = chunkEndLong + (rawChunkSize & 1);
                if (next > int.MaxValue)
                    break;
                offset = (int)next;
            }

            if (formatTag != 1)
                throw new InvalidDataException("WAV must contain integer PCM audio (format tag 1).");
            if (dataOffset < 0)
                throw new InvalidDataException("WAV does not contain an audio data chunk.");
            if (channels <= 0 || blockAlign <= 0 || bitsPerSample is not (8 or 16 or 24 or 32))
                throw new InvalidDataException("Only 8-, 16-, 24-, and 32-bit integer PCM WAV is supported.");
            int bytesPerSample = bitsPerSample / 8;
            if (blockAlign < channels * bytesPerSample || dataSize / blockAlign == 0)
                throw new InvalidDataException("WAV sample data is empty or has an invalid block alignment.");

            return new WavInfo(dataOffset, dataSize, channels, blockAlign, bitsPerSample);
        }
    }
}

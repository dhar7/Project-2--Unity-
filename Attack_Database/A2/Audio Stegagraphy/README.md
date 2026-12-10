# Audio LSB Steganography

A small C# console app that hides UTF-8 text in the least significant bit of each PCM audio sample and extracts it again.

## Run

From this folder:

```sh
dotnet run -- encode file_example_MP3_700KB.mp3 'Argha+Sudipa' encoded.wav
dotnet run -- decode encoded.wav decoded.txt
```

The encoder converts non-WAV input to uncompressed PCM WAV first. It uses `ffmpeg` when available, or macOS `afconvert`. The encoded output must remain a WAV file; saving it as MP3/AAC will usually destroy the hidden message.

You can also use the app with your own files:

```sh
dotnet run -- encode <audio-file> <message> [output.wav]
dotnet run -- decode <encoded.wav> [decoded.txt]
```

The WAV reader supports integer PCM at 8, 16, 24, or 32 bits per sample. The payload is stored as plain text and is not encrypted.

## Example round trip

This folder includes `encoded.wav` and `decoded.txt` from running the commands above. The decoder recovered `Argha+Sudipa`.

"""Offline Windows speech synthesis and on-demand Whisper.cpp transcription."""
import io
import os
from pathlib import Path
import subprocess
import wave

import numpy as np

VOICE = Path(os.environ.get("LOCALAPPDATA", Path.home())) / "DocEcho" / "voice"
CLI = VOICE / "b5907" / "whisper-cli.exe"
MODEL = VOICE / "ggml-base.en.bin"
RATE = 16000
MAX_AUDIO = 30 * RATE * 2


def transcribe(pcm):
    """Only pass a server-built mono PCM WAV to the local process."""
    if len(pcm) % 2 or not RATE <= len(pcm) <= MAX_AUDIO:
        raise ValueError("Record between half a second and 30 seconds of audio.")
    if np.max(np.abs(np.frombuffer(pcm, dtype="<i2").astype(np.int32))) < 100:
        raise ValueError("No speech detected. Check your microphone and try again.")
    if not CLI.is_file() or not MODEL.is_file():
        raise OSError("Run Install DocEcho Voice.cmd once to enable offline dictation.")
    buf = io.BytesIO()
    with wave.open(buf, "wb") as audio:
        audio.setparams((1, 2, RATE, 0, "NONE", ""))
        audio.writeframes(pcm)
    try:
        result = subprocess.run([str(CLI), "-m", str(MODEL), "-t", "2", "-l", "en",
                                 "-nt", "-np", "-ng", "-otxt", "-of", "-", "-f", "-"],
                                input=buf.getvalue(), cwd=CLI.parent, stdout=subprocess.PIPE,
                                stderr=subprocess.DEVNULL, timeout=60, check=True,
                                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except (OSError, subprocess.SubprocessError) as exc:
        raise OSError("Local transcription failed. Try a shorter question or reinstall DocEcho Voice.") from exc
    text = " ".join(result.stdout.decode("utf-8", errors="replace").split())
    if not text or text.lower() in {"[blank_audio]", "[silence]", "(silence)", "[music]"}:
        raise ValueError("No speech detected. Please try again.")
    return text


# The script is constant. Untrusted answer text is read as plain UTF-8 on stdin.
SCRIPT = """
$ErrorActionPreference = 'Stop'
[Console]::InputEncoding = [Text.Encoding]::UTF8
Add-Type -AssemblyName System.Speech
$voice = New-Object System.Speech.Synthesis.SpeechSynthesizer
$wav = New-Object IO.MemoryStream
try {
    $voice.SetOutputToWaveStream($wav)
    $voice.Speak([Console]::In.ReadToEnd())
    $voice.SetOutputToNull()
    $wav.WriteTo([Console]::OpenStandardOutput())
} finally {
    $voice.Dispose()
    $wav.Dispose()
}
"""


def synthesize(text):
    if os.name != "nt":
        raise OSError("Windows speech unavailable")
    shell = Path(os.environ["SystemRoot"]) / "System32/WindowsPowerShell/v1.0/powershell.exe"
    try:
        result = subprocess.run([str(shell), "-NoProfile", "-NonInteractive", "-Command", SCRIPT],
                                input=text.encode("utf-8"), stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                timeout=30, check=True, creationflags=subprocess.CREATE_NO_WINDOW)
    except subprocess.SubprocessError as exc:
        raise OSError("Windows speech failed") from exc
    if not result.stdout.startswith(b"RIFF") or result.stdout[8:12] != b"WAVE":
        raise OSError("Invalid speech output")
    return result.stdout

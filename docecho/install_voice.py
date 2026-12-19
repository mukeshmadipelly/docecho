"""Explicit one-time download. The server never fetches voice assets."""
import hashlib
import subprocess
from zipfile import ZipFile

from .speech import CLI, MODEL, VOICE


def fetch(url, path, expected):
    def verified(item):
        if not item.is_file():
            return False
        with item.open("rb") as data:
            return hashlib.file_digest(data, "sha256").hexdigest() == expected

    if verified(path):
        return
    tmp = path.with_suffix(".part")
    subprocess.run(["curl.exe", "--fail", "--location", "--proto", "=https", "--max-time", "300",
                    "--retry", "2", "--output", str(tmp), url], check=True)
    if not verified(tmp):
        raise SystemExit("Checksum mismatch. Voice setup stopped.")
    tmp.replace(path)


def install():
    VOICE.mkdir(parents=True, exist_ok=True)
    archive = VOICE / "whisper-b5907.zip"
    fetch("https://github.com/ggml-org/whisper.cpp/releases/download/b5907/whisper-bin-x64.zip",
          archive, "ecca07b277d943e9b9f4712856a144b857271a6b333104e511e1988e80db582b")
    fetch("https://huggingface.co/ggerganov/whisper.cpp/resolve/5359861c739e955e79d9a303bcbc70fb988958b1/ggml-base.en.bin",
          MODEL, "a03779c86df3323075f5e796cb2ce5029f00ec8869eee3fdfb897afe36c6d002")
    CLI.parent.mkdir(exist_ok=True)
    with ZipFile(archive) as bundle:
        for member in bundle.namelist():
            if member == "Release/whisper-cli.exe" or member.endswith(".dll"):
                (CLI.parent / member.split("/")[-1]).write_bytes(bundle.read(member))
    subprocess.run([str(CLI), "--help"], cwd=CLI.parent, check=True, capture_output=True)
    print("English dictation is ready. DocEcho will use Whisper locally.")


if __name__ == "__main__":
    install()

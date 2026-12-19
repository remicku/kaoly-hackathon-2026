"""Generate one MP3 per scene of script.json with ElevenLabs.

Usage (from video/):  python3 generate_voice.py [scene_id ...]
Config from video/.env: ELEVENLABS_API_KEY, ELEVENLABS_VOICE_ID,
ELEVENLABS_MODEL_ID, ELEVENLABS_OUTPUT_FORMAT.
"""

import json
import os
import sys
import urllib.request
from pathlib import Path

HERE = Path(__file__).parent


def load_env(path: Path) -> None:
    for line in path.read_text().splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            key, value = line.split("=", 1)
            os.environ.setdefault(key.strip(), value.strip().strip('"'))


def synthesize(text: str, previous: str, following: str, out: Path) -> None:
    voice = os.environ["ELEVENLABS_VOICE_ID"]
    fmt = os.environ.get("ELEVENLABS_OUTPUT_FORMAT", "mp3_44100_128")
    body = {
        "text": text,
        "model_id": os.environ.get("ELEVENLABS_MODEL_ID", "eleven_multilingual_v2"),
        "voice_settings": {"stability": 0.5, "similarity_boost": 0.8, "style": 0.25, "use_speaker_boost": True},
        # neighbouring scenes keep the intonation continuous across files
        "previous_text": previous,
        "next_text": following,
    }
    req = urllib.request.Request(
        f"https://api.elevenlabs.io/v1/text-to-speech/{voice}?output_format={fmt}",
        data=json.dumps(body).encode(),
        headers={"xi-api-key": os.environ["ELEVENLABS_API_KEY"], "Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=120) as resp:
        out.write_bytes(resp.read())


def main() -> None:
    load_env(HERE / ".env")
    scenes = json.loads((HERE / "script.json").read_text())["scenes"]
    only = set(sys.argv[1:])
    out_dir = HERE / "voice"
    out_dir.mkdir(exist_ok=True)
    for i, scene in enumerate(scenes):
        if only and scene["id"] not in only:
            continue
        prev = scenes[i - 1]["text"] if i else ""
        nxt = scenes[i + 1]["text"] if i + 1 < len(scenes) else ""
        out = out_dir / f"{scene['id']}.mp3"
        synthesize(scene["text"], prev, nxt, out)
        print(f"{out.name}: {out.stat().st_size // 1024} KB")


if __name__ == "__main__":
    main()

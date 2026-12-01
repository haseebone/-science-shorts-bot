"""
Voiceover: tries edge-tts first, falls back to gTTS if Microsoft blocks us.
Reads the script text from script.json and saves the audio to OUTPUT_FILE.
"""

import asyncio
import json
import os
import subprocess
import sys

OUTPUT_FILE = "voiceover.mp3"      # <-- must match the name your video step expects
VOICE = "en-US-AndrewNeural"       # edge-tts voice
SPEED = 1.1                        # gTTS is slow; 1.1 = 10% faster


def load_text():
    with open("script.json", "r", encoding="utf-8") as f:
        data = json.load(f)
    for key in ("script", "text", "voiceover", "narration"):
        if data.get(key):
            return data[key]
    print(f"Could not find the script text. Keys in script.json: {list(data.keys())}")
    sys.exit(1)




def _piper_voiceover(text):
    """Offline neural fallback (commercial-safe voice). Never depends on an API."""
    import os
    model = os.environ.get("PIPER_MODEL_PATH", "voices/en_US-libritts_r-medium.onnx")
    result = subprocess.run(
        ["piper", "--model", model, "--output_file", OUTPUT_FILE],
        input=text, text=True, capture_output=True,
    )
    if result.returncode != 0:
        raise RuntimeError("piper failed: " + result.stderr[:300])
    print("  [+] Voiceover made with Piper (offline neural).")

async def edge_voiceover(text):
    import edge_tts
    communicate = edge_tts.Communicate(text, VOICE)
    await asyncio.wait_for(communicate.save(OUTPUT_FILE), timeout=60)


def gtts_voiceover(text):
    from gtts import gTTS
    raw = "voiceover_raw.mp3"
    gTTS(text=text, lang="en", tld="com").save(raw)
    # Speed it up a little with ffmpeg (already installed in your workflow)
    try:
        subprocess.run(
            ["ffmpeg", "-y", "-i", raw, "-filter:a", f"atempo={SPEED}", OUTPUT_FILE],
            check=True, capture_output=True,
        )
    except Exception as e:
        print(f"  [!] Speed-up failed ({e}), using normal speed.")
        subprocess.run(["cp", raw, OUTPUT_FILE], check=True)



def _add_music_bed(audio_path: str):
    """Mux a quiet low-volume ambient pad under the voiceover so the video
    never sounds dead-silent between sentences. Free (ffmpeg-synthesized
    tones, no licensing). Uses a SHORT 60s bed looped to the voice length,
    so no giant audio file is ever written."""
    import subprocess
    try:
        bed = audio_path.rsplit(".", 1)[0] + "_bed.mp3"
        subprocess.run(
            ["ffmpeg", "-y", "-f", "lavfi", "-i", "sine=frequency=220:duration=60",
             "-f", "lavfi", "-i", "sine=frequency=330:duration=60",
             "-filter_complex",
             "[0:a][1:a]amix=inputs=2:duration=first,tremolo=f=0.4:d=0.3,volume=0.045[a]",
             "-map", "[a]", "-t", "60", "-q:a", "9", bed],
            check=True, capture_output=True,
        )
        subprocess.run(
            ["ffmpeg", "-y", "-i", audio_path, "-stream_loop", "-1", "-i", bed,
             "-filter_complex", "[1:a]volume=0.14[music];[0:a][music]amix=inputs=2:duration=first[aout]",
             "-map", "[aout]", "-ac", "2", audio_path],
            check=True, capture_output=True,
        )
        print("  [+] Added low-volume ambient music bed.")
    except Exception as e:
        print(f"  [!] Music bed skipped ({e})")

def main():
    text = load_text()
    print("Generating voiceover...")
    try:
        asyncio.run(edge_voiceover(text))
        print("  [+] Voiceover made with edge-tts.")
        _add_music_bed(OUTPUT_FILE)
        return
    except Exception as e:
        print(f"  [!] edge-tts failed: {e}")
        print("  [i] Switching to Piper (offline neural)...")
    try:
        _piper_voiceover(text)
        _add_music_bed(OUTPUT_FILE)
        return
    except Exception as e:
        print(f"  [!] Piper failed: {e}")
        print("  [i] Switching to gTTS...")
    gtts_voiceover(text)
    print("  [+] Voiceover made with gTTS.")
    _add_music_bed(OUTPUT_FILE)


if __name__ == "__main__":
    main()

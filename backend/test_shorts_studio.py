import os
import sys
import requests

BASE_URL = "http://localhost:8000"

def test_full_shorts_flow():
    print("=== Testing Shorts Studio Pipeline ===")

    # 1. Test Voices
    print("\n1. Fetching available voices...")
    res = requests.get(f"{BASE_URL}/api/tts/voices")
    assert res.status_code == 200, f"Failed: {res.text}"
    voices = res.json()["voices"]
    print(f"[OK] Found {len(voices)} voices (e.g. {list(voices.keys())[:3]})")

    # 2. Test TTS synthesis directly
    print("\n2. Testing Edge-TTS + word timestamps...")
    from app.pipeline.tts_engine import synthesize_and_timestamp
    tts_res = synthesize_and_timestamp("Wait until you see what happened in this clip. It blew everyone away!", "en_us_christopher")
    print(f"[OK] Audio generated: {tts_res['audio_path']} ({tts_res['duration']:.2f}s, {len(tts_res['words'])} words)")

    # 3. Test SFX Generation
    print("\n3. Testing SFX generator...")
    from app.pipeline.sfx_library import ensure_sfx_assets, get_sfx_path
    sfxs = ensure_sfx_assets()
    for name, path in sfxs.items():
        assert os.path.exists(path), f"Missing SFX: {name}"
        print(f"[OK] SFX ready: {name} -> {path}")

    # 4. Test Channels and Queue in SQLite
    print("\n4. Testing SQLite Channels and Queue...")
    ch_res = requests.post(f"{BASE_URL}/api/publisher/channels", json={
        "platform": "youtube",
        "name": "US Gaming Shorts Daily",
        "niche": "gaming",
        "target_audience": "US",
        "credentials": {}
    })
    assert ch_res.status_code == 200
    ch_id = ch_res.json()["channel_id"]
    print(f"[OK] Channel created: {ch_id}")

    # Fetch channels
    channels = requests.get(f"{BASE_URL}/api/publisher/channels").json()["channels"]
    print(f"[OK] Total channels in DB: {len(channels)}")

    print("\n=== ALL STUDIO SUBSYSTEM TESTS PASSED! ===")

if __name__ == "__main__":
    test_full_shorts_flow()

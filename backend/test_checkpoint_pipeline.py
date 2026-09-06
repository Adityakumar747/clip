import os
import json
import tempfile
from app.pipeline.selector import _chunk_segments, _load_candidates_checkpoint, _save_candidates_checkpoint, select_clips_with_ai
from app.queue import create_job, get_job, resume_job, _save_job_to_disk, jobs_db
from app.config import settings

def test_chunk_segments_logic():
    print("--- Testing Chunk Segments Logic ---")
    # Simulate a 30-minute transcript with 60 segments
    fake_segments = []
    for i in range(60):
        start = i * 30.0
        end = start + 30.0
        fake_segments.append({
            "start": start,
            "end": end,
            "text": f"This is segment number {i+1} discussing exciting viral topics and key life advice with high engagement."
        })
    
    chunks = _chunk_segments(fake_segments, max_chars_per_chunk=3000, max_duration_per_chunk=300.0)
    print(f"Generated {len(chunks)} chunks from 60 segments.")
    assert len(chunks) > 1, "Should have split into multiple chunks"
    for idx, c in enumerate(chunks):
        print(f"  Chunk {idx+1}: {c['start']}s -> {c['end']}s ({len(c['segments'])} segments)")
    print("Chunk segments test passed!\n")

def test_checkpoint_persistence():
    print("--- Testing Candidates Checkpoint Persistence ---")
    with tempfile.TemporaryDirectory() as tmp_dir:
        chk_file = os.path.join(tmp_dir, "candidates_checkpoint.json")
        data = {
            "completed_chunks": [0, 1],
            "total_chunks": 4,
            "chunk_candidates": {
                "0": [{"start": 10.0, "end": 40.0, "score": 9, "title": "Moment 1"}],
                "1": [{"start": 70.0, "end": 100.0, "score": 8, "title": "Moment 2"}]
            }
        }
        _save_candidates_checkpoint(chk_file, data)
        loaded = _load_candidates_checkpoint(chk_file)
        assert loaded["completed_chunks"] == [0, 1]
        assert len(loaded["chunk_candidates"]) == 2
        print("Checkpoint save/load test passed!\n")

def test_cleanup_stale_source_downloads():
    print("--- Testing stale source cleanup ---")
    from app.pipeline.downloader import cleanup_stale_source_downloads

    with tempfile.TemporaryDirectory() as tmp_dir:
        partial_path = os.path.join(tmp_dir, "source.mp4.part")
        partial_f248 = os.path.join(tmp_dir, "source.f248.webm.part")
        invalid_source = os.path.join(tmp_dir, "source.mp4")

        with open(partial_path, "wb") as f:
            f.write(b"partial")
        with open(partial_f248, "wb") as f:
            f.write(b"partial")
        with open(invalid_source, "wb") as f:
            f.write(b"bad")

        cleanup_stale_source_downloads(tmp_dir)

        assert not os.path.exists(partial_path)
        assert not os.path.exists(partial_f248)
        assert not os.path.exists(invalid_source)
        print("Stale source cleanup test passed!\n")

def test_stage_bypass_resume():
    print("--- Testing Full Stage Bypass Checkpointing ---")
    job_id = "test_chk_bypass"
    output_dir = os.path.join(settings.STORAGE_DIR, job_id)
    os.makedirs(output_dir, exist_ok=True)

    # 1. Create a minimal valid-looking mp4 source file so the checkpoint bypass test mirrors a real cached download.
    source_file = os.path.join(output_dir, "source.mp4")
    with open(source_file, "wb") as sf:
        sf.write(b"\x00\x00\x00\x18ftypmp42\x00\x00\x00\x00\x00\x00\x00\x00" + b"0" * 4096)

    # 2. Create a dummy transcript
    transcript_file = os.path.join(output_dir, "transcript.json")
    dummy_transcript = {
        "segments": [
            {"start": 0.0, "end": 20.0, "text": "Welcome to this amazing video where we share incredible secrets."},
            {"start": 20.0, "end": 45.0, "text": "The number one mistake everybody makes is giving up before starting."},
            {"start": 45.0, "end": 75.0, "text": "Here is the ultimate solution that will transform your results forever."}
        ]
    }
    with open(transcript_file, "w", encoding="utf-8") as tf:
        json.dump(dummy_transcript, tf)

    # 3. Create dummy candidates
    candidates_file = os.path.join(output_dir, "candidates.json")
    dummy_candidates = [
        {
            "start": 0.0,
            "end": 20.0,
            "score": 9,
            "hook_text": "DON'T MISS THIS",
            "title": "The Secret Nobody Shares 🔥",
            "alt_titles": ["Alt 1", "Alt 2", "Alt 3"],
            "description": "Viral description",
            "hashtags": ["Viral", "Shorts"],
            "reason": "High hook",
            "is_master_reel": True
        }
    ]
    with open(candidates_file, "w", encoding="utf-8") as cf:
        json.dump(dummy_candidates, cf)

    # 4. Create dummy clip 1 to simulate pre-rendered clip
    clip_mp4 = os.path.join(output_dir, "clip_1.mp4")
    with open(clip_mp4, "wb") as cm:
        cm.write(b"0" * 20000) # dummy 20KB clip

    job_dict = {
        "job_id": job_id,
        "status": "error",
        "progress": "Interrupted earlier",
        "requested_count": 1,
        "actual_count": 1,
        "params": {"url": "https://example.com/video", "clip_count": 1},
        "clips": [{
            "clip_id": f"{job_id}_1",
            "clip_index": 1,
            "title": "The Secret Nobody Shares 🔥",
            "score": 9,
            "hook_text": "DON'T MISS THIS",
            "duration": 20.0,
            "download_url": f"/api/clips/{job_id}/clip_1.mp4",
            "filepath": clip_mp4
        }],
        "error": "Temporary network timeout",
        "can_resume": True,
        "checkpoint_stage": "rendering",
        "_source_path": source_file,
        "_transcript": dummy_transcript,
        "_candidates": dummy_candidates
    }
    jobs_db[job_id] = job_dict
    _save_job_to_disk(job_dict)

    # Run resume
    from app.queue import process_job_pipeline
    process_job_pipeline(job_id)

    updated_job = get_job(job_id)
    assert updated_job["status"] == "done", f"Expected done, got {updated_job['status']}"
    assert len(updated_job["clips"]) == 1
    assert os.path.exists(os.path.join(output_dir, f"all_clips_{job_id}.zip"))
    print("Stage bypass & full resume test passed!\n")

if __name__ == "__main__":
    test_chunk_segments_logic()
    test_checkpoint_persistence()
    test_stage_bypass_resume()
    print("ALL CHECKPOINT TESTS PASSED SUCCESSFULLY!")

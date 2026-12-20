# Cinema packs and speech review

Choose **Auto Edit**, import a recording, select Hindi or Hinglish and turn on **Local only**. In **Edit packs**, select **Cinema**. Start the edit with the button under Lagoon Cinema or Saffron Diary. Keep review enabled for an editable preview. With long recordings choose Find clips to rank passages, or turn off automatic splitting to keep one reel.

## What changes with the footage

- The editor maps retained words to the edited timeline and ranks short topic phrases. It considers repeated terms, cause, contrast, examples and evidence. This is a bilingual heuristic. It does not verify what the speaker claims.
- A central live portrait uses the edited frames. The side panels come from the retained source. Supplying custom videos replaces the live center with a custom still. The insert uses a fixed film layout and palette. The timing, wording and frames vary with the clip.
- The opening uses depth when a local mask model is available. Later cues use animated type and underlines. Choose Reduced motion to remove drift, rotation and the scale entrance. Under Customize graphics, edit or clear a phrase, change the insert headline or timing, choose the highlight position or disable emphasis.
- Auto Edit preserves most of a short take. A late restart ending in an incomplete clause can be removed when an exact word boundary is available and the discarded tail contains no protected qualifier or figure. Review the removed lines. Silence, false starts and supported recording slates are also considered.
- A quality warning is a review suggestion. Names, loan amounts, dates, negations, code-switches and fast words need human checking. Scientific diagrams, maps and other existing footage can already be present in the input.

## Local installation

The server honors the LOCAL_WHISPER_MODEL environment variable first. Otherwise it loads a complete local installation in backend/models/whisper-turbo or falls back to small. Restart the backend after changing the installed model. The model files are excluded from Git. The test installation uses [Faster Whisper large-v3-turbo](https://huggingface.co/mobiuslabsgmbh/faster-whisper-large-v3-turbo). Its model.bin, config.json, preprocessor_config.json, tokenizer.json and vocabulary.json belong in that directory. Set LOCAL_WHISPER_MODEL=small to prefer the lighter model. CPU decoding speed varies.

For local QA, place two short test recordings in video-projects/story-lab/media as hi.mp4 and hinglish.mp4. Run `venv\Scripts\python.exe -B check_cinema.py` from backend. It runs local-only automation with cloud providers and publishing disabled and writes proof MP4, SRT, plan, transcript and a frame sheet in the ignored renders folder. A review proof is the automatic first cut. It has not been posted to a social platform.

Use `venv\Scripts\python.exe -B build_scene_previews.py lagoon saffron` to rebuild the gallery from the bundled sample. No uploaded recording is needed for the gallery.

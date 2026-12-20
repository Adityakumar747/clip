# Auto Edit

Upload a speaking clip, choose a quick style or search the library, and select **Edit with this style**. Auto keeps videos through 90 seconds together and looks for highlights in longer uploads. Override the mode for a single long story or to find clips in a short recording. Preview a title on the source and press Play for audio. The preview covers up to 12 seconds before story cuts. Review the exported MP4 before sharing.

The library combines 16 original title designs, four editing recipes and six palettes. Beat detection nudges effects near musical onsets. Dialogue edits use transcript boundaries. Text uses a short face survey and tracked planar perspective with an estimated camera pose. Check fast turns, occlusion, multiple people and hard cuts. Behind-person titles require the local RVM model.

Whisper can transcribe locally. Configured language providers may receive transcript excerpts for story selection. Without them the editor ranks sentences locally. Check names, Hinglish switches, repeated takes and whether each clip delivers its payoff. B-roll uses tagged MP4 files under backend/assets/broll. Add licensed clips using descriptive underscore-separated English words. If configured, Pexels can receive search terms. A missing match leaves the speaker onscreen.

## Included media

- [Lofi Hip Hop by omfgdude](https://opengameart.org/content/lofi-hip-hop), CC0, included as lofihiphop.ogg.
- [Speed typing with dvorak by Enteryourname0000](https://commons.wikimedia.org/wiki/File:Speed_typing_with_dvorak.webm), CC0, silent 12–18 second excerpt transcoded to MP4.

## Verification

From backend run `python -m unittest test_director_plus test_title_fx test_auto_edit` with project dependencies and FFmpeg. For the browser checks follow AUTO_EDIT_TEST_GUIDE.md. On mobile and desktop try portrait and landscape clips, preview both original sound and music, change recipes and save a preset. Compare the export with the preview, check speech continuity and verify that generated shorts have distinct openings and endings. Repeat with no music and an unmatched B-roll topic. Keep batch scaling on hold until creators review the results.

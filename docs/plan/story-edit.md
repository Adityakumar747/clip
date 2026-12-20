# Story editing, phase 1

Choose Auto Edit and a full edit pack such as Sky Portfolio. For a long recording choose Find clips instead. Enable local-only processing for offline work and install the local Whisper model before disconnecting. For optional model-assisted cuts and ranking, see [local model setup](local-ai.md).

## What the automatic pass does

- Removes isolated recording prompts, repeated takes and excess silence conservatively. Cuts have a duration guard. Review the retained speech and removed takes before sharing.
- Identifies cues in retained English, Hindi and Hinglish speech using word timing and language rules. The first retained clause is the opening. Later cues may signal an example, contrast, explanation, evidence or invitation. The cue list is a navigation aid, not a factual analysis.
- Scores locally tagged B-roll against those clauses. Clips must already exist in the library. Untagged uploads stay private. The editor leaves the speaker visible when there is no appropriate shot. Packs with B-roll disabled keep that choice.
- Reserves space for titles, cards and emphasis before placing cutaways. Automatic landscape inserts preserve the edges in portrait output. A repeated portrait sequence collapses to a single animated card. Sound accents follow the final visible events when enabled.
- The review panel seeks within the source or proof. Manual timeline changes take precedence. Timings for story cues, B-roll and audio are retained seconds before speed adjustment. Design and title positions are playback seconds.

## Reproducing the interview check

The [NASA Goddard SVS interview and B-roll package](https://svs.gsfc.nasa.gov/14791/) supplies the footage. The editor test is independent of NASA. No endorsement is implied. Media is excluded from Git.

1. In video-projects/story-lab/media prepare interview.mp4 from seconds 6 through 37 of Ernie_Wright_lunar_eclipse.mp4 at 1280×720. Put the source LELS_Total_BRoll_Package_HIGHLIGHT.mp4 in the same folder under the filename broll.mp4.part. The first 64 seconds must be readable.
2. From backend run `venv\Scripts\python.exe -B check_story_render.py sky`. It creates three 2.6-second library assets and assigns descriptive tags and credit in isolated storage. This is fixture preparation. The job itself sees one uploaded video and a pre-tagged library. Its English vocabulary hint comes from the descriptive upload name. The supplied reference captions are not passed to the editor.
3. The script calls the same assistant start function used by the app's local automation, with cloud keys and local LLM disabled. It saves the automatic review MP4, captions, plan and contact sheet under video-projects/story-lab/renders/sky. It checks decoding and required timeline layers. Inspect the images and listen for transitions before using a new pack.

## Limits

This test covers one English interview. It does not validate all speakers, code-switches, visual genres or music mixes. ASR may lose punctuation or mishear a word. A descriptive English upload name can bias local recognition. Add a custom vocabulary prompt to override it. The library matches descriptions, without a video understanding model. It cannot invent missing footage or verify the accuracy of captions. Configuration of a local chat endpoint is optional and still requires a compatible model to be running.

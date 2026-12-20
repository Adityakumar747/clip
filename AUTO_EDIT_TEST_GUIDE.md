# ClipStudio Auto Edit creator test

**Status** — Automated smoke tests completed on an isolated build. Creator sessions and physical-device checks are pending. Keep batch scaling on hold.

## Before the session

Use a private test environment and a 20–45 second recording the participant owns. Avoid private information. The configured app may send speech to Groq and captions to Gemini. Get consent or run with those keys disabled and a local Whisper model available. Leave B-roll off for this test. Avoid connecting publisher accounts. For phone tests, use a private authenticated test deployment with the frontend API URL configured for the phone. A phone cannot reach a desktop backend using localhost. Keep the API off the public internet.

Test on a physical phone in portrait and a desktop browser. Ask each creator to think aloud. Record the device, browser, source length, language, chosen preset and time to a usable export. Do not record personal media or account details in the notes.

## Task for the creator

1. Open Clipper and make one full edit. Pick Auto Edit and upload the recording. Confirm the file name.
2. Try Podcast and High energy. Observe which caption, zoom and sound controls change. Use High energy for the first export and leave cleanup off. Add a custom name and save the preset.
3. Refresh before submitting. Return to Auto Edit, apply the saved preset and reselect the file. Confirm style settings return. The source and private caption hints are excluded from the preset. Presets stay in this browser only.
4. Render and download. Watch the exported MP4 with headphones. Check the start and end, caption spelling, voice clarity, face framing and timing. Record timestamps for surprising edits. No publishing is required.
5. Use a take with an ordinary opening, a pause, then “Sirf 30 din mein” and later “Lekin kaise?” Confirm a cue lands near an emphasized word or number. Nearby words may share one effect. Check five seconds of neutral speech for distracting zooms. Compare against another export with zooms and SFX off.
6. Delete a saved preset and refresh. Confirm it stays deleted. Switch to Find clips and confirm clip count and duration controls are available in settings.

## Feedback record

| Device and browser | Task completed without help | Time to first export | Missed word or unwanted effect at time | Audio and caption issues | Would publish after edits? |
|---|---|---|---|---|---|
| Phone | | | | | |
| Desktop | | | | | |

Ask which change took the most effort, which effect they would remove, and what they expected Save to remember. Before scaling, address blocked tasks, missing content, timing drift and unusable controls, then repeat on both devices.

## Automated checks

- From backend with dependencies installed and FFmpeg and ffprobe on PATH, run `python -B test_auto_edit.py`. Uses synthetic media and a stubbed transcript, real FFmpeg and a synchronous job. Checks full duration, no selector call, removed ranges, Hindi and English cues, neutral speech, independent SFX and visible zoom.
- In frontend run `npm run build` then `npm run start -- -H 127.0.0.1 -p 37731`. The UI smoke script needs Playwright resolvable by Node and Microsoft Edge installed. Run `node test_auto_edit_ui.cjs` from the repository root in a second terminal. It intercepts job submission, uses temporary browser profiles at 390 and 1440 pixels and saves screenshots to the system temp directory.
- These checks do not measure real speech recognition accuracy, live API availability, creator satisfaction or device performance.

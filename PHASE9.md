# Reference styles in Creative Director

Enable **AI Creative Director**, then use **Reference style → Choose reference**. Supply a clean frame for color and typography placement or a short edited video for timing. Choose a composition family, adjust the controls and save the look by name in this browser. Review each scene before approving the final export.

## What gets transferred

- The server accepts JPEG, PNG, MP4, MOV and WebM up to 120 MiB. It samples up to four eight-second windows at 3 fps. Estimates depend on the visible frames. A still starts at 2.8 seconds and 40% motion energy.
- The palette drives the illustrated portraits. Headline color is adjusted for contrast. Text placement is estimated from edges, so a face or a busy background can influence it. Portrait headlines stay above the subject.
- The speech timeline determines the edit. Pace adjusts title duration within scene boundaries. Energy influences entrances and the volume of generated effects. Original footage, dialogue and reference audio are never copied from the reference into the output.
- Supported portrait subjects include finance, education, career, travel and notes. They use authored vector illustrations. The local portrait model and a suitable shot are needed for cutouts. Reduced motion and locked or disabled title layers take precedence.
- Drafts use the same vector paths as export. The live player approximates the subject and text animation. Inspect a rendered sample to judge the final matte and typography.

## API and checks

Send multipart field `file` to `POST /api/reference-style`. The backend processes the upload in a temporary directory. Pass the returned object as `reference_style` with `creative_director` enabled when starting the job. The edit plan records the style and each scene's composition. The reference file is discarded after analysis.

From `backend`, run `python -m unittest test_reference_cut test_reference_style`. Regenerate browser vectors with `python build_draft_art.py` when artwork changes. The private fixture check `python check_reference.py` needs the story-lab Hindi take, the saved still and earlier storyboard files. It reuses the approved scene decisions offline, checks draft approval, decodes the exported video and validates subtitle timing.

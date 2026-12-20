# Portrait lighting and the template gallery

**Watch example** opens a 17-second vertical edit. Use **Original** to see the source sequence with its English voiceover, or **Use sample** to edit that sequence. The edited version adds timed captions, music and animated titles. Its narration is synthesized locally with Piper Lessac. The models appear in illustrative stock footage. The narration is independent of them.

| Time in the source sequence | Footage |
| --- | --- |
| 0.00–1.88, 5.75–7.67, 14.38–end | [Studio portrait, Mixkit 41634](https://mixkit.co/free-stock-video/female-model-posing-captivatingly-towards-the-lens-41634/) |
| 1.88–5.75 | [Behind the scenes, Mixkit 41664](https://mixkit.co/free-stock-video/female-model-posing-captivatingly-in-a-photoshoot-41664/) |
| 7.67–8.57 | [Sunset, Mixkit 1594](https://mixkit.co/free-stock-video/sunset-over-train-tracks-1594/) |
| 8.57–14.38 | [Beach portrait, Mixkit 1221](https://mixkit.co/free-stock-video/a-young-womans-portrait-at-the-beach-1221/) |

Gallery previews also use [Vlogger, 41290](https://mixkit.co/free-stock-video/face-of-a-vlogger-speaking-to-the-camera-41290/), [Pink studio, 41630](https://mixkit.co/free-stock-video/young-female-model-posing-on-a-pink-background-41630/), [Retro camera, 41351](https://mixkit.co/free-stock-video/woman-taking-a-selfie-with-a-retro-camera-41351/), [City at night, 49878](https://mixkit.co/free-stock-video/big-city-at-night-from-an-aerial-shot-49878/) and [Motorcycle, 39930](https://mixkit.co/free-stock-video/motorcyclist-going-down-a-road-seen-from-the-front-39930/).

See the [Mixkit Stock Video Free License](https://mixkit.co/license/modal/videoFree/) for usage terms. The showcase soundtrack is the bundled studio_lofi track by omfgdude. The gallery and example do not imply endorsement by the people shown.

Hindi and mixed-script titles use the bundled [Noto Sans Devanagari](https://github.com/google/fonts/tree/main/ofl/notosansdevanagari) variable font, Copyright 2022 The Noto Project Authors, under the [SIL Open Font License 1.1](../../backend/assets/fonts/NotoSansDevanagari-OFL.txt). The original font data is stored as NotoSansDevanagari.ttf.

## Editing with seven layers

Open **Create → Edit layers** to choose the active tracks. The initial Island Air style uses titles, captions and zooms. **Turn all on** also enables local cutaways, sound effects, a music bed and voice cleanup. Each row opens settings for that layer. Use the switches to compare combinations. A manually chosen zoom or sound effect setting takes precedence when you try another style.

| Layer | What to check |
| --- | --- |
| Titles | See **Behind person** for masked lettering. Contour keeps a stroke in front. Cover Lines puts a second line in front. A cropped portrait may trigger an automatic outline when Avoid faces is on. |
| Captions | Choose the font, color and number of words. Disabling burned-in captions preserves the separate SRT. |
| B-roll | The editor looks for relevant footage. If there is no match, the shot stays intact. Adjust timings or upload a cutaway in the timeline. |
| Zooms | Speech-driven edits use detected emphasis. A quiet section may have no camera moves. |
| Sound effects | Adjust intensity. Automatic pops and hits use the speech cues. |
| Music | Choose the included soundtrack or upload a track. Adjust volume and beat sync in Sound. |
| Voice cleanup | Trim eligible pauses and fillers and level the voice. Check names and intentional pauses before exporting. |

In the timeline, **Transitions** is a separate control at cuts. The interactive player approximates title placement. **Render preview** uses the export pipeline. A template's **Try on upload** shows three seconds with example words. **Words from speech** can replace these words when editing.

The included 1080 × 1920 showcase uses all seven controls with a manually timed sunset cut. Its original sequence and final edit can be compared in **Watch example**. The 21-second `backend/assets/demo/modern-templates.mp4` reel shows the 28 new styles in groups of four. The gallery has 72 total designs including 18 with subject masking. The **New** filter shows this release's additions.

## Research and implementation notes

The [Moonshot gallery](https://makemoonshot.co/) groups styles by use and shows the layers of an edit. Its public page describes six editing layers. ClipStudio makes titles a seventh independent layer. [CapCut's editing trends](https://www.capcut.com/help/latest-capcut-editing-trends) and [OpusClip's short-form survey](https://www.opus.pro/blog/editing-aesthetics-dominating-short-form-2026) informed the mix of cinematic, retro, high-energy and spoken-word designs. This is a curated collection.

GitHub references include [Robust Video Matting](https://github.com/PeterL1n/RobustVideoMatting) for temporal subject masks, [Remotion's caption example](https://github.com/remotion-dev/template-tiktok/blob/main/src/CaptionedVideo/Page.tsx) for timed words and [libass](https://github.com/libass/libass/wiki/ASS-File-Format-Guide) for subtitle rendering. The title treatments in this project are implemented in `backend/app/pipeline/title_designs.py` and `title_fx.py`.

The local stock cutaways use graded and cropped excerpts of the camera, sunset, city and motorcycle clips credited above. The individual gallery previews and edited sample use those same credits.

## Rebuilding previews

The app includes rendered previews. From the backend folder, run `python build_pack_samples.py` to rebuild the 12 full edit packs from the bundled portrait source. This uses the local job queue, optional installed depth model and FFmpeg. Full MP4s and subtitle tracks are written under `storage/pack-check`. The first 7.6 seconds and a poster from each finished result go to `frontend/public/pack-previews`. The four supplied reference reels are excluded from these outputs.

### Title style previews

The app also includes 72 individual motion titles. To regenerate these, place locally licensed copies of the nine clips in `backend/assets/demo/edit` with filenames matching their numeric IDs and the .mp4 extension. Name the beach clip `travel.mp4`. The source directory is excluded from version control.

From the backend folder, with the editor dependencies, FFmpeg, fonts and RVM model installed, run `python build_title_demos.py`. Each template in `frontend/src/lib/titleLooks.json` produces an MP4 and a WebP using the export compositor. The gallery demonstrates title motion. A project's actual title and placement can change with the transcript, framing, face protection and custom settings. Use the rendered preview to check the final cut.

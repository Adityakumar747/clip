# ClipStudio release checklist

This is an implementation and evidence map for the [42 audit findings](clipstudio-findings-2026-12-18.csv). The [product research](04-creator-platform.md) covers Samsaam, DamnEdits, the four supplied reference reels, feature priorities and the proposed benchmark. [Run the app](local-studio.md) or [connect an assistant](assistant-setup.md).

**Checked** means a targeted local test or actual browser run exercised the behavior. **Implemented** means the code is present with a production build, and a dedicated acceptance test remains. **Partial** marks a remaining capability or quality gap. **Simulated** marks provider behavior checked without a live account. These states describe the scope of the check, not an overall release certification.

## 1. Trust the output

| ID | State | What changed and what to verify |
| --- | --- | --- |
| C01 | Checked | Titles preserve whole protected statements, numbers and conditions or hold them for review. Tested English, Hindi and Roman Hindi warnings including a trim that would drop the negative. |
| C02 | Checked | Silent inputs receive a usable audio track for music. |
| C03 | Checked | Invalidate stale downloads during renders, stage replacements, rebuild the archive and expose separate batch failures. |
| C14 | Checked | Effects survive silent footage. Inspect audio peaks on each real export. |
| C09 | Checked | Source-size output avoids unintended scaling. Explicit larger formats and a vertical story assembly can still scale media. |
| C15 | Checked | Validate manual title position against the trimmed and speed-adjusted duration before encoding. Empty automatic speech windows show a notice. Silent pack edits provide an editable opening. |
| C18 | Checked | Grapheme-aware type reveal and a bundled Devanagari font. A Hindi feed cover was rendered locally. |
| C19 | Checked | Local-only checks reject links and keep ranking and transcription on device. Model availability is surfaced. Connecting an external AI client creates a separate data-sharing path. |
| C22 | Checked | Track mute survives pack changes, draft restore, layer toggling and individual re-export. A local render test checks that selecting the same music file again preserves mute. |
| C23 | Checked | Selective copying preserves title text, locked music and distinct trims across three durations. An unrelated clip’s headline, tag, comment text and uploaded images are excluded. |

## 2. Make the first edit easy to change

| ID | State | What changed and what to verify |
| --- | --- | --- |
| C04 | Checked | The creator tests carry a manual opener across style changes and undo. They verify that title locks and mute survive. Batch tests also check timing. |
| C05 | Checked | Save and reopen with titles and music off. Change three looks and explicitly enable the layers again. The original title is retained. |
| C06 | Checked | The direct upload test restores the creator draft and checks that a missing source offers Relink file without submitting a job. |
| C07 | Checked | Invalid clip lengths show an inline warning. Switching to whole video submits with the unused clip limits reset. |
| C08 | Checked | The short demo showed Full video and a single review candidate. Changing to Find clips exposes duration and count. |
| C20 | Checked | All 12 pack requests were tested with depth unavailable, including non-original backgrounds. A silent upload completed with foreground text. The gallery render also exercised installed depth. |
| C21 | Checked | A selected pack renders the first reviewed cut up to 90 seconds. A no-change export reused that MP4. Switching the graphic design invalidated the result and changed the encoded pixels. The gallery shows examples. Compare looks uses up to seven seconds of the current edit. |
| C37 | Checked | Creator, clip review and timeline use local studio revisions, browser backup and conflict controls. Backend stale writers receive 409. Real simultaneous browser editing still needs acceptance testing. |
| C39 | Checked | Twelve edit packs with real samples, 72 title designs and seven layer controls. Selected Crimson Founder in Chrome and rendered all seven enabled layers. Compared three styles on one passage. |

## 3. Choose the right moments

| ID | State | What changed and what to verify |
| --- | --- | --- |
| C10 | Checked | Topic aliases cover lighting, portraits and common Hindi and English words. Verified a known 20–37s excerpt in a two-minute test. |
| C11 | Checked | Unmatched or empty-after-filter queries return no suggestion. A manual range is still possible. |
| C12 | Checked | Numeric fragments and dangling questions lose eligibility as complete spoken answers. Scores remain estimates. |
| C13 | Checked | Single complete statements and grouped sentences can qualify. Missing word times are marked estimated. |
| C16 | Checked | Show dictionary, Roman spelling aliases and explicit glossary corrections. Review names, negations and amounts in every language. |
| C17 | Partial | Raw audio, timed word replay, local corrections, word edit counts and SRT export are available for uploads. Synthetic MP4 checks covered all three language settings. English excerpts from four supplied reels ran locally. A labelled human Hindi and Hinglish benchmark is still needed. |
| C24 | Checked | Imported cutaways are matched only after tagging with credit. Untagging stops future matches and leaves the file intact. Local tests exercised plurals, Hindi and English. |
| C25 | Partial | Independent vertical and horizontal tracking, shot resets, uncertain wide views and optional speaker labels. A controlled A/B/A fixture measured visibility and switches with supplied boxes. Natural conversation accuracy with overlapping speakers is still unmeasured. |
| C26 | Checked | Decoded split and screen exports for 9:16, 4:5, 1:1 and 16:9. Checked two asymmetric positions and all four slide corners after a scene change. |
| C27 | Checked | Resumable chunks, SHA-256 integrity, free-space checks and an 8 GiB default limit. Tested a corrupted chunk, resume and deduplication. No full 8 GiB soak test. |
| C28 | Checked | Tested 2, 3, 85, 86 and 101 lines with a simulated provider. Conflicting overlap votes preserve the line. Failure in a later window discards earlier AI removals and returns a fallback reason. |
| C30 | Checked | Local object detection supports a fixed vocabulary plus custom saved shot tags. A silent motorcycle reveal returned a source timestamp and decoded evidence frame without invented speech. Open-ended visual understanding remains limited. |

## 4. Finish and distribute

| ID | State | What changed and what to verify |
| --- | --- | --- |
| C29 | Checked | Two distinct installed voices per language produced timed audio. An English two-voice render recomposed the clean source and original mix with fresh SRT. Missing secondary models use a disclosed pitch adjustment. No speaker cloning. |
| C31 | Checked | A standalone upload worker can keep an approved queue running without the editor server. Paused, disabled, late, restart and single-upload behavior were tested with a simulated provider. An awake, connected host is still required. |
| C32 | Simulated | More than 15 minutes late is held for recovery. Test cases exercise spreading missed posts and daylight-saving boundaries. |
| C33 | Simulated | Guard same-channel duplicate media by file content across imports. Check the destination directly after a lost response. |
| C34 | Simulated | Per-channel weekly hours, spacing, caps, time zone, visibility and post copy. Schedule and publication checks use simulated providers. |
| C35 | Checked | Account-bound reviews enforce reviewer identity and scope. Content-based approval is checked across reimports and changed exports. Guest links still depend on possession. Use accounts for sign-off. |
| C36 | Simulated | Timestamped samples, 24-hour and 7-day windows, post context, missing values and opt-in YouTube watch-ratio chart. A live, eligible channel and Analytics permission are needed. |
| C38 | Checked | Four output ratios, manual split pins and fit mode. The intermediate raw story master remains vertical. |
| C40 | Checked | Sharp-frame selection, three cover treatments and portrait/feed output. Tested 1080×1920, 1080×1350 and Hindi text. AI headline generation needs an online provider. |
| C41 | Checked | Storage preview estimates per-project headroom and lists cache candidates with protection reasons. The test verifies confirmation, changed files, active reviews, approved snapshots and completed clips during selective removal. |
| C42 | Partial | FCPXML includes editable caption cues, speed maps and relink hints. The ZIP was reopened and source and output time bases were checked against the CSV, including a bilingual caption crossing a cut. Import in an external NLE has not been verified. |

## Additional integration evidence

- The final selected run passed 83 backend tests and 8 frontend tests. The production build passed. The frontend suite runs in a simulated DOM. A separate Chrome check exercised one real project.
- The follow-up covers the eleven previously untested items and all nine partial findings. C17, C25 and C42 retain a verification gap. All live service tests are separate from offline acceptance.
- In a separate local API run, changing the Crimson headline changed the SHA-256 prefix from `8d0febc0531b` to `6b87775ab315`. The entire revised preview hash matched the exported file and MP4 inside the ZIP. The update timestamp stayed unchanged. These hashes identify this run only.
- The same portrait source was rendered through the job queue for every pack. Full-length output and gallery clips are separate files. The local four-way comparison uses the first edit’s audio only.
- Chrome ran Crimson Founder from the gallery, showed the rendered clip first, accepted a new sequence headline, rendered a replacement and exposed MP4, SRT and ZIP downloads. The test project uses the bundled demo. No external upload was sent.

- Story Builder accepted silent and audible clips and rendered four sequential cuts at 1080×1920 with different entrances. The test checks a stale version, a locked edit, undo, duration and word-boundary protection. Ordering uses role and repetition heuristics with local transcription. The creative brief is recorded for review and assistant use.
- An actual MCP stdio subprocess negotiated a protocol, listed tools and used an isolated FastAPI server. It started the demo, read the review timeline, corrected captions, applied timed controls and rendered a separate copy. Real client installation and live provider authentication were outside these tests.
- The showcase has one 17.33-second source-size portrait export and three five-second design comparisons. The source is the existing licensed demo with synthetic narration. User reference videos were studied locally and were not repackaged.
- Chrome verified both themes, the storyboard entry, seven-layer application, review, finished MP4 and ZIP links, and the caption and team tools. This run did not cover every mobile breakpoint or every control.
- The planned blind comparison of 30 episodes and ten multi-take batches has not run. No claim of competitive superiority or measured time savings follows from these local checks.

### Repeat the verification

From the project root, run the build and isolated test modules. The local environment needs FFmpeg, the installed dependencies and the existing bundled media.

```powershell
npm.cmd --prefix frontend test
npm.cmd --prefix frontend run build
Set-Location backend
$env:HF_HUB_OFFLINE = "1"
.\venv\Scripts\python.exe -B -m unittest test_auto_edit test_bulk_scheduler test_director_plus test_export_integrity test_motion_gallery test_pipeline_updates test_publish_workflow test_studio_tools test_title_fx test_storyboard test_workspace_features test_assistant test_regression_cases test_long_video test_distribution test_media_checks test_pack_flow
```

The selected tests use temporary storage, mock provider calls and a local MCP loopback process. Never point a test at a live publishing queue. Other legacy scripts in this repository can depend on external providers or existing accounts.

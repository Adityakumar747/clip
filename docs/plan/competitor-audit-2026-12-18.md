# ClipStudio • Competition, product audit and roadmap

**18 December 2026 · India and global creator workflows · Working tree based on `ecc93f3` including local changes**

[42 findings with reproduction steps and acceptance tests](clipstudio-findings-2026-12-18.csv) · [Local studio guide](local-studio.md) · [Publishing setup](publishing.md)

## Sabse important decision

**Pehle creator ka meaning aur output protect karo. Phir ek episode ko publish-ready clips mein badalne ka time kam karo.** Main recommendation hai Hindi, English aur Hinglish podcast, interview aur teaching creators se start karna. Ek 30–60 minute recording se useful answers nikalo, unka context dikhao, creator ki spellings aur show style yaad rakho, phir approved clips ko schedule karo. Is promise ko measure kar sakte hain.

**Abhi ki position** • Find clips, Auto Edit, transcript correction and cuts, review, title masking, seven controls, history, MP4/SRT/ZIP, publishing queue aur metrics ki foundation maujood hai. Biggest risks selection, meaning, draft loss aur exported file par trust hain. [Current workflow](local-studio.md) · [Gallery and compositor](motion.md) · [Publisher](publishing.md)

| Audit scope | Count | Interpretation |
|---|---:|---|
| Products | 27 | 7 India-focused, 10 global clipping / repurposing, 10 adjacent editing / design / publishing products |
| Test observations | 16 | 4 browser paths, 7 local function tests, 4 render cases, 1 simulated batch failure |
| Code-review risks | 15 | Specific implementation paths to verify with integration tests |
| Product opportunities | 11 | Capability or workflow gaps. Several already have a partial implementation |

**P0** means block broad release of the affected workflow. **P1** means fix or verify before expanding the relevant workflow. **P2** means measure demand and prioritize growth. These are my product priorities. The 42 items include proposals and limitations as well as defects.

### Three P0 findings

| ID | Observed result | Required release check |
|---|---|---|
| C01 • Meaning | Local single-line auto-title converted “Do not buy this phone” to **BUY THIS PHONE** and “Mat kharido ye phone” to **KHARIDO YE PHONE**. The last three words can drop the negative. | Preserve negative words and conditions, or hold the title for review. Run English, Hindi and mixed-language test cases before enabling automatic titles on a publishing workflow. |
| C02 • Silent footage | A video-only MP4 with music failed in the mixer. A control clip with audio succeeded. A separate SFX-only test produced no audio track. | Create an audio track when needed. Verify music-only, effects-only, both and neither with source audio present, muted and absent. |
| C03 • ZIP accuracy | In a temporary two-clip batch, an injected second-render failure left the first file updated and its ZIP copy old. The job went back to done with a partial failure message. | Publish a consistent version of the batch or block a stale download. Compare hashes for each MP4/SRT against the download manifest after failures. |

**Current workaround** • Auto-titles mein “not”, “never”, “mat” aur “नहीं” manually verify karo. Video-only inputs par music ke liye pehle audio track add karo. Agar batch fail hua hai toh ZIP share karne se pehle latest individual exports aur versions check karo. Style pehle select karo aur custom title last mein likho.

### Four more cases worth seeing

- **Drafts** • Change Cover Lines to Blue Aura after typing a custom title. The first title becomes AURA. Editing a muted title turns export back on. Switching to Projects and back also resets an unsubmitted Create draft. Rendered project deletion was not observed. See C04–06.
- **Mode switching** • An invalid 75–60 second range can block Keep the whole video after the fields are hidden. The short Auto Edit path can show a topic that it then clears. See C07–08.
- **Export labels** • The same 1.2-second excerpt of a 720×1280 demo produced byte-identical 1080×1920 files for Best Available and 1080p. The video bitrate changed from 4,475,862 to 5,921,703 bps. All three were 24 fps. Explicit 720p kept source dimensions. This proves an upscale and a bitrate mismatch on this input. It says nothing about other frame rates. See C09.
- **Discovery** • On the corrected English demo, local search returned one clip for “light” and “portrait”, zero for “portrait lighting”, “lighting” and the UI suggestion “lighting tips”. A separate test with unsupported inputs returned an unfiltered answer. See C10–13.

## Competitor map

Products are grouped by buyer workflow. “India-focused” reflects Hindi, Hinglish, regional scripts and local packaging. It is not an incorporation or market-share ranking. Global tools can serve Indian creators too. Direct rivals compete for the same edit. Adjacent tools compete for one step. Product links below are the sources for the middle column. The decision column is my recommendation. Public feature availability can depend on plan, region and release.

### India-focused workflows

| Product & source | Public offering | ClipStudio decision | Related IDs |
|---|---|---|---|
| [Printivelle](https://printivelle.com/) | Podcast se complete clips, Hindi, Hinglish, English, sentence delete se video cut. | Closest end-to-end test. Compare usable clips per episode, transcript cuts and approval time. | C10–13 |
| [Moonshot](https://makemoonshot.co/) | Raw / edited comparison, subject depth, spatial text, 391 listed caption styles and six editing layers. | Try the same speech and framing across looks. Show exactly which tracks will change. | C04–05, C20–21, C39 |
| [Captik](https://captik.in/facts) | Indian-language native scripts, Roman text, English translation, custom fonts, four ratios and NLE plugins. | Give language, script, translation and export ratio independent controls. Add a professional handoff. | C16–18, C38, C42 |
| [Shabd](https://shabd.io/about) | Editable Roman spellings, 111 caption designs, browser rendering with audio transcription, Premiere integration. | Remember preferred spellings per show. Show which media leaves the machine. | C16, C19 |
| [AICAPTION](https://aicaption.in/) | Word correction, draggable captions, 12+ Indian languages and long-video clipping. | Let a user fix a word directly over the preview. Measure clicks per correction. | C16–18 |
| [Headroom](https://headroomapp.ai/) | Talking-head edits with Roman or native output, translation and motion graphics for numbers. | Generate editable number callouts from timestamped words. Preserve ₹, decimals and qualifiers. | C01, C12, C39 |
| [Dubverse](https://dubverse.ai/features/multispeaker-audio/) | Multiple voices for different speakers in a dub. | Assign a voice to each confirmed speaker. Review timing and translated captions side by side. | C25, C29 |

### International clipping and repurposing

| Product & source | Public offering | ClipStudio decision | Related IDs |
|---|---|---|---|
| [OpusClip](https://www.opus.pro/clipanything) | Scene, character, action and emotion prompts across different kinds of footage. | Start with transcript search plus shot thumbnails. Expose a source time and reason for each result. | C10–13, C30 |
| [Vizard](https://help.vizard.ai/en/articles/10848181-auto-schedule-post-ai-clips) | Per-project daily limits, weekdays, start date and minimum score for posting. | Add channel calendars and limits across projects. Let users approve the exact queue. | C31–34 |
| [Klap](https://klap.app/) | Scene-aware layouts for split screens, screencasts and games. | Detect guest, screen or dual shot per scene. Allow a manual crop lock. | C25–26 |
| [Wisecut](https://www.wisecut.video/) | Channel monitoring for new videos and highlights during live streams. | Start with a watched local folder. Generate review drafts once per file before adding live capture. | C30–34 |
| [2short.ai](https://2short.ai/) | Face tracking with manual crop adjustment, logos and brand presets. | Include crop, caption zone and logo placement in a reusable show preset. | C25–26, C37 |
| [invideo](https://invideo.io/make/ai-youtube-shorts-generator/) | Prompt-led selection from long videos with editable openings, framing and captions. | Ask for the desired takeaway, then show the opening sentence and the answer before rendering. | C10–13 |
| [VEED](https://www.veed.io/tools/auto-video-editor/automatic-clip-maker) | Automatic clips prepared for a chosen platform with editable results. | Place destination and safe-area preview before export, including a platform-specific crop. | C21, C38 |
| [Filmora](https://filmora.wondershare.com/long-video-to-short-video.html) | Automatic highlights followed by manual trim, cut and rearrangement. | Offer source handles and a reorderable shortlist that preserves original timecodes. | C13, C15 |
| [Riverside](https://riverside.com/pricing) | Magic Clips and episode show notes in the recording workflow. | Use one transcript to create chapters, clips, summaries and linked source quotes. | C10, C23 |
| [quso.ai](https://quso.ai/) | Repurposing, post copy, social planning and analytics across networks. | Connect each published item to an edit version, hook and show. Compare equal-age snapshots. | C34, C36 |

### International editing, design and distribution

| Product & source | Public offering | ClipStudio decision | Related IDs |
|---|---|---|---|
| [Descript](https://help.descript.com/descript-tour/sound-good-tools) | Adjustable removal of retakes, off-topic speech and fillers plus audio cleanup. | Give a reviewable list of cuts with intensity, audition and undo. Keep text correction separate. | C13, C15, C28 |
| [Gling](https://www.gling.ai/) | Bad-take removal, silence trimming, text editing and auto framing. | Compare repeated takes side by side. Keep the chosen take pinned when a style changes. | C04, C28 |
| [Submagic](https://www.submagic.co/pricing) | Short-form titles, B-roll, auto zoom, eye contact, transitions and SFX tools. | Bundle paced cuts and coordinated audio into editable recipes with intensity settings. | C14, C23–24, C39 |
| [Captions](https://www.captions.ai/) | Recurring edits, podcast clip batches and review before posting. | Save a repeatable episode brief and generate a weekly review queue. | C34–35 |
| [CapCut](https://www.capcut.com/tools/long-video-to-shorts) | Long-to-short workflow in a general-purpose editor. | Keep a fast path from suggested clip to the precise timeline position for correction. | C06, C15 |
| [Adobe Premiere](https://helpx.adobe.com/premiere/desktop/organize-media/file-organization/search-for-media-using-ai-powered-media-intelligence.html) | Search by visuals, spoken language and metadata. | Separate transcript, on-screen text and visual results. Show an evidence thumbnail. | C10–11, C30 |
| [Canva](https://www.canva.com/features/video-resize/) | Platform presets and paid one-step resizing. | Build one editable master with crop overrides and ratio-specific export checks. | C38, C40 |
| [Meta Edits](https://about.fb.com/news/2025/04/introducing-edits-streamlined-video-creation-app/amp/) | Storyboards for planning plus skip-rate feedback in the creator workflow. | Link a hook to a post and feedback. Only show metrics the connected API actually provides. | C36 |
| [Buffer](https://support.buffer.com/articles/managing-and-approving-draft-posts-57li7M8tDA) | Channel-scoped draft collaboration and approvals on the Team plan. | Approve an exact edit version and restrict who can schedule it. | C33–35 |
| [Predis.ai](https://predis.ai/) | Social creative, caption writing, hashtags and scheduled publishing. | Create platform-specific titles, descriptions and editable promotional variants in one draft. | C34, C40 |

## Pricing and packaging

18 December snapshot from public pages. Amounts are vendor display prices. Billing periods, watermark policy, scheduled uploads, taxes, file limits and credit definitions differ. Recheck before a pricing decision.

| Vendor and pricing source | Offer seen | Why it matters |
|---|---|---|
| [Captik](https://captik.in/pricing) | 60 clip minutes free per month with a watermark on Free. Extra 1h ₹149, 3h ₹399. Minimum five minutes per chosen range. ₹20 for single-video watermark removal. | Direct India clipping competitor. Charges can depend on selected range. A run without results restores minutes. Caption and AI edit minutes are separate. |
| [Printivelle](https://printivelle.com/pricing) | 60 / 120 / 300 uploaded video minutes at ₹349 / ₹499 / ₹999 monthly. Trial is one source up to 10 minutes with a watermarked 720p export. | Re-rendering a processed upload does not consume another upload allowance. A predictable model for projects that need revisions. |
| [Shabd](https://shabd.io/pricing) | Creator ₹174 promotional first payment for 60 minutes. Listed reference amount ₹349. | Do not plan around the introductory payment as a permanent price. |
| [AICAPTION](https://aicaption.in/) | One-time ₹29 for 2 min. ₹199/month offer with 25 AI caption minutes. | Small trials and top-ups suit occasional editors. Check separate limits for clipping. |
| [Headroom](https://headroomapp.ai/pricing) | Lite ₹499/month for 30 minutes, 3 min per video. Pro ₹1,199/month for 120 minutes, 5 min per video. | A strong short-edit reference. A monthly total alone cannot establish podcast suitability. |
| [Moonshot](https://makemoonshot.co/pricing) | Free preview with five minutes and 15 AI credits. Creator $9 and Pro $18 displayed monthly. | Show the preview value and separate AI budget clearly. |
| [OpusClip](https://www.opus.pro/pricing) | Starter $15 billed monthly for 150 credits. Pro $174 billed annually, displayed as $14.50/month. | Compare commitment and team scope. Pro includes handoff to Premiere and Resolve. |
| [Submagic](https://www.submagic.co/pricing) | Displayed $12/month option billed $144 yearly. | Use the full annual commitment when comparing offers. |
| [2short.ai](https://2short.ai/) | First displayed paid tier $9.90/month. | A useful global reference for lower-cost clip generation. |

**Example workload** • Four 45-minute episodes = 180 source minutes. For the minute allowance alone, [Captik](https://captik.in/pricing) offers a three-hour pack at ₹399 before counting the free quota. [Printivelle](https://printivelle.com/pricing) lists a 300-minute monthly tier at ₹999 and a 120-minute tier at ₹499. Watermarks, file restrictions, edit credits, expiry, taxes and top-ups can change actual spend. A short-video-only plan with a five-minute per-file limit cannot process those episodes intact.

**Suggested experiment** • Local editing can have a usable free tier. For paid cloud work, estimate source minutes, premium rendering and storage before starting. Test a one-episode pass with UPI and a recurring show tier against creator interviews. Reuse the transcript for revisions, return allowance for failed jobs and explain how no-result runs work. Measure cloud cost per accepted clip before setting permanent prices.

### Creator feedback and its limits

- Ek Indian social manager ki [Hindi fitness workflow discussion](https://www.reddit.com/r/youtubeindia/comments/1xok80c/my_client_makes_long_videos_in_hindi_any_tool/) mein 30–40 minute mixed-language video ke captions aur post copy manually correct karne ki problem aayi. Test Hindi post writing separately from subtitle transcription.
- [OpusClip reviews on G2](https://www.g2.com/products/opusclip/reviews?page=6) include reports of inconsistent automated selection and manual adjustments. Measure how many suggestions survive review, and how much editing they require.
- These examples guide interviews. They are anecdotal and cannot establish market share, typical accuracy or willingness to pay.

## Product plan for ClipStudio

### The first ten decisions

| Order | What to build | Concrete behaviour | Why this order |
|---:|---|---|---|
| 1 | Meaning protection | Keep negative qualifiers, amounts, dates and speaker attribution. Highlight risky differences and require approval when uncertain. | C01 can reverse advice. This also protects titles, translated captions and future post copy. |
| 2 | Reliable export | Validate streams, active layers, title timing, aspect ratio and actual target size. Use a versioned ZIP and a manifest. | C02–03, C09, C14–15 affect deliverables. |
| 3 | Recoverable Create | Autosave source reference, text, selected template, layer flags and intended output. Add restore and one-click undo for a style change. | C04–08 make a first edit hard to trust. |
| 4 | Find the answer | Search Hindi, Roman Hindi and English. Show the source sentence, matched words, opening, answer and 5s context on both sides. Offer Extend to complete answer. | C10–13. A working search is useful across all formats. |
| 5 | Show dictionary | Save names, acronyms, ₹ amounts and preferred spellings. Separate input speech, output script and translation. Allow Fix once or Fix everywhere with a diff. | C16–18. Especially useful for repeat Indian shows. |
| 6 | Reviewable cuts | Let the user audition removed takes. Keep corrections, silence cuts and permanent deletes distinct. Show method and confidence reason per clip. | C13, C15, C28. Safer automation and quicker review. |
| 7 | Seven editable layers | Add real-footage previews for a creator’s transcript. Lock, mute, solo, reset and copy each track. Regenerate time-based events independently per clip. | C20–24, C39. Builds on the existing seven controls. |
| 8 | Speaker and screen | Detect shots, track speaker turns, pin a face and protect slides or product UI. Add two independent crops and split-screen fallback. | C25–26, C30. Expands from talking heads to teaching and interviews. |
| 9 | Approved weekly queue | Watch a chosen source, generate drafts, prevent duplicate posts, fill open slots and confirm changed versions. Offer an always-on option. | C31–35. Local scheduled publishing already exists. |
| 10 | Performance by edit | Record 24h and 7d snapshots by platform and version, group by opening, topic, length and template. Show coverage and sample size. | C36. Learn from real posts once tracking is trustworthy. |

### Suggested first screen and editing flow

1. **Create** • Keep the Piku mascot, current light/dark choices and English interface. Put Upload video, Paste link and Try sample in one compact source area. After inspection show duration, speech or silence, resolution, size and processing location. Keep both Find clips and Auto Edit available. Explain the suggested mode, especially near 90 seconds.
2. **Find clips** • A long interview opens with transcript search, optional brief, desired range and maximum clips. Example prompts should pass tests on the selected demo. Results show a short playable passage, opening and conclusion, source time, overlap warning and a reason. Offer Keep, Extend, Split, Reject and Add manually. If no result, show near matches on request and preserve the filters.
3. **Auto Edit** • A short opens with the source preview beside style choices. Show actual speech and a raw/edited toggle. Hide unused clip-count controls. Keep Customize edit inside the same project. Mark which layers a look will change.
4. **Editor** • Transcript on the left, video in the middle, selected layer inspector on the right, timeline below. Use a single drawer on phones. Separate Correct text from Cut footage. Add keyboard trim controls, background save status, visible undo and a preview that tells the user whether it is approximate or rendered.
5. **Export and publish** • Summarize duration, crop, frame rate, audio tracks, subtitles, destination and scheduled local time. Offer MP4, SRT, ZIP and clean master. Display exact version and render progress per clip, then let creators approve a schedule for that version. Never conflate provider acceptance with a confirmed live post.

### Seven-layer template direction

[Moonshot](https://makemoonshot.co/) markets six editing layers. ClipStudio separates **Titles, Captions, B-roll, Zooms, Sound effects, Music and Voice cleanup**. Its [72 gallery designs and 18 masked looks](motion.md) count title designs. Moonshot’s 391 figure refers to caption styles. Counting palettes, title layers and caption presets together would make comparison misleading.

Build the first three packs below before expanding. Each should carry a short original-footage loop, editable settings, a reduced-motion option, Hindi font coverage, raw/edited comparison and a check on the user’s own clip. A layer can stay intentionally off.

| Proposed pack | Best for | Visual and sound direction | Protection |
|---|---|---|---|
| **Studio Depth** | Host intro | Wide title behind presenter, restrained karaoke line, one timed punch-in, light room cleanup | Fall back to a foreground title if the mask hides a word. Keep face clear. |
| **Podcast Exchange** | Two-person answer | Active crop to stacked response, named speaker captions, subtle room tone, sparse zooms | Hold split during cross-talk. Pin the correct speaker. |
| **Hindi Explainer** | Education and business | Devanagari or Roman emphasis, number counter, screenshot inset and clean voice | Keep ₹, percentages, lakh/crore and negation with the claim. |
| Screen Lesson | Product demo | Protected screen, floating presenter, cursor focus, captions in a reserved band | Never cover the active control. Let user mark a protected rectangle. |
| Quiet Editorial | Interview or documentary | Serif title, restrained cuts, location label, original ambience | Preserve long answers and avoid decorative cuts across a caveat. |
| Product Proof | Review or comparison | Side-by-side evidence, macro cutaways, timed label and minimal hits | Every number links back to a spoken word or user-confirmed value. |
| Kinetic Drop | High-energy short | Stacked text, cut on beat, accent stroke and timed SFX | Rate-limit cuts, no rapid flashing and a low-motion variant. |
| Story Notes | Vlogs and anecdotes | Paper label, chapter stamps, photo inserts and natural pauses | Keep chronological order and expose every borrowed asset’s source. |

## Delivery sequence and test plan

This is a proposed order for a small team. Dates are planning horizons, not commitments. The next phase depends on the previous checks.

| Horizon | Deliver | Move on when |
|---|---|---|
| First two weeks | C01–09, C14–15. Fix meaning, audio, ZIP, source quality and drafts first. Add fixtures to CI. | All P0 tests pass. No silent title reset. Export manifest matches assets on failure and retry. |
| Weeks 3–6 | C10–13, C16–24, C27–28. Improve transcript retrieval, language controls, import recovery, truthful previews, data-route disclosure and three template packs. | A bilingual reviewer can recover the right passage and verify copy, timing and enabled tracks on real footage. |
| Weeks 7–12 | Focus on C25–26 and C31–35 first. Build speaker/screen handling and schedule recovery. Pilot visual search, clean-master dubbing and metric snapshots in parallel if capacity permits. | Private test queue passes offline, duplicate, version-change and approval scenarios. Deeper automation follows proven quality. |
| Later | Expand C29–30 and C36–42 based on demand. Add regional scripts individually, format variants, storage controls, better covers and NLE handoff. | Each feature has an owner, current baseline, user group and measurable repeat usage. |

**Defer** • Large template counts from color changes, unreviewed mass posting, a predicted virality guarantee, broad language claims, live clipping and a general-purpose generative video suite. First measure whether people can finish real shorts with the current tools.

### What to measure on the same footage

- **Dataset** • 30 consented episodes, ten each in Hindi, English and Hinglish. In each group use four two-person podcasts, three talking heads, two screen tutorials and one challenging noisy or overlapping conversation. Add separate video-only and fast-motion fixtures. Hold back two episodes per language from tuning. Do not send private material to other vendors without permission.
- **Baseline** • Compare the full long-video workflow with Printivelle, Captik and OpusClip. Use the same short excerpts for Moonshot, Shabd and Headroom. Run two passes where feasible, defaults and a fixed manual-edit budget. Log plan restrictions, model version, input duration, export settings and costs. Treat unsupported workflows as unavailable.
- **Judging** • Two bilingual reviewers mark independent complete answers, required caveats, names and numbers. Shuffle outputs and hide vendor identity where possible. Record disagreements, duplicate moments and cuts that reverse intent. Report each language separately.
- **Suggested targets below are proposed release checks.** Current audit cases are too small for performance claims.

| Measure | Definition | Initial target |
|---|---|---|
| Accepted clips at five | Distinct self-contained suggestions among the first five, using episodes with five gold moments. Missing slots count as misses. | At least 4 of 5 on the median qualifying episode in each language |
| Dangerous change of meaning | Lost negation, reversed speaker attribution or changed amount in title, caption or cut | Zero on the protected test set. Any failure blocks auto-approval |
| Correction effort | Active editor time to an accepted short, measured separately from compute wait | Reduce median hands-on time by 30% versus this build on the same footage |
| Language fidelity | Report ASR word error, script preference corrections, name accuracy and numeric accuracy separately | No lost protected names or amounts in the reviewed export set. Track raw ASR by language |
| Review and framing | Wrong-speaker seconds / labelled speaking seconds, plus face and slide occlusion checks | Less than 5% wrong-speaker time on unambiguous solo turns. Report overlap separately |
| Delivery | Render success by media type, MP4/SRT timing, ZIP consistency, draft restore and duplicate publishes | All deterministic fixtures pass. No stale ZIP, unapproved or duplicate test post |
| Business value | Compute, API, storage and operator time per approved clip plus 7-day repeat use | Establish pilot baseline before committing a plan price or revenue target |

### Evidence and reproduction notes

**Environment** • Local browser preview, component and Python inspection, isolated functions, temporary media and FFmpeg/ffprobe. No competitor purchase, private upload, live posting, OAuth exercise, production traffic, cross-device endurance test or representative speech-recognition benchmark. The local preview deliberately omits publishing. Tests used the bundled demo and synthetic inputs. Original user media and live accounts were left alone. The audit cannot certify the absence of other bugs.

| Check | Setup and trace |
|---|---|
| C01 | Call [title_layers](../../backend/app/pipeline/story_cut.py) with individual words starting every 0.3s, one three-second kept span, speed 1, auto_text true, stack false. Compare with stack true. [JobForm](../../frontend/src/components/JobForm.tsx) enables automatic words in style recipes. |
| C02, C09, C14–15 | Inspect [render_clip](../../backend/app/pipeline/render.py) and [music mixer](../../backend/app/pipeline/music.py). Generate a short MP4 without audio and compare to the same duration with audio. Check streams, duration and effect timing. For quality use [demo](../../backend/assets/demo/creator.mp4), 0–1.2s, native crop, no captions, no music, best vs 720p vs 1080p. |
| C03 | In temporary storage mock the job loader, persistence and render output while exercising [real batch and ZIP logic](../../backend/app/queue.py). Replace the first file marker, raise on the second. Inspect the ZIP that [download-all](../../backend/app/main.py) serves. This tests orchestration with a forced error. |
| C04–08 | Follow the browser steps in the CSV. Compare the Create form in [JobForm](../../frontend/src/components/JobForm.tsx) with [timeline autosave](../../frontend/src/components/VideoTimelineEditorModal.tsx). |
| C10–13 | Use local_shorts with [corrected transcript](../../backend/assets/demo/creator.json), count 3, min 15, max 60. For C11 use 0–8s “How do you light a portrait without expensive gear?” and 8–16s “Place your camera near a window and turn your subject around slowly.” For the single-segment test use “Why use a window for portraits? Because it makes the light soft and saves you money.” with no word times. |
| C16, C24 | Compare [_romanize](../../backend/app/pipeline/transcriber.py) on the CSV text and [local_queries](../../backend/app/pipeline/broll.py) on singular, plural and mixed-language terms. These tests cover offline helpers only. |

### Engineering options worth a small trial

| Option | Trial | Caveat |
|---|---|---|
| [AI4Bharat IndicXlit](https://github.com/AI4Bharat/IndicXlit) | Compare preferred Roman Hindi forms against current transliteration on consented names and natural code-switches. | Keep English spans and creator overrides. More scripts require separate review. |
| [WhisperX](https://github.com/m-bain/whisperX) | Measure alignment and diarization with overlapping speakers and Hindi-English switches. | A voice label does not locate a face. Check model access, language availability and resource use. |
| [PySceneDetect](https://github.com/Breakthrough/PySceneDetect) | Identify shot boundaries before selecting keyframes or switching crop. | A visual cut alone cannot identify a meaningful story. |
| [OpenTimelineIO](https://github.com/AcademySoftwareFoundation/OpenTimelineIO) | Round-trip a reference timeline with source ranges, transitions and asset paths. | Verify target editor support and bake unsupported effects separately. |

No package or model was installed for these proposals. Validate dependencies and model terms before any integration. The CSV is the working backlog. Each row includes evidence type, priority, observed behaviour or check, suggested fix, acceptance test and local source.

# Research aur current project audit

[Plan par wapas](README.md) · 17 December 2026 · Working tree based on `ecc93f3`, including uncommitted changes

## Scope aur evidence

- Current frontend aur backend application source ka inventory 54 files, 20,861 lines tha. Is count mein `frontend/src` ke TS, TSX, JSON, CSS aur `backend/app` ke Python files hain. Entry points, handlers, pipeline branches, data flows, dependency manifests, tests, assets inventory aur project notes inspect kiye. Dependencies, generated output, user media, credentials aur storage databases ko product source count se bahar rakha.
- Moonshot ka public uploader, template categories, language options aur public guides inspect kiye. Paid editor, upload, login, API quality aur pricing benchmark test nahi kiye. Vendor pages ko feature descriptions ki tarah treat kiya. Mascot ka koi named guide public flow mein confirm nahi hua. Reference ka compact mark aur playful motion dekha. Piku apna design proposal hai.
- Local Next.js frontend dev mode mein open kiya. Clipper ke dono modes aur Shorts Studio dekhe. Backend server startup par scheduler due posts chala sakta hai. Isliye synthetic tests isolated storage mein, cloud keys disabled karke kiye. Kisi creator ki file external service ko nahi bheji, koi social account connect nahi kiya.

## Product comparison

| Source | Kya useful mila | ClipStudio mein decision |
|---|---|---|
| [Moonshot home](https://makemoonshot.co/) | Ek focused upload surface, script ka live example, video/SRT choice, actual style tiles aur raw/edited comparison | Source aur ek primary action first screen par. Style strip neeche. Current 16 sample loops reuse karein |
| [Moonshot Auto Edit](https://makemoonshot.co/ai-video-editing-agent) | Goal aur intensity optional hain. Speech ke saath B-roll, audio aur effects adjust hote hain. Har generated element change kar sakte hain | Defaults ready rakhein. Selected clip mein ‘Why here?’, move, swap, mute, remove aur lock ka scope specify karein |
| [Moonshot clipping guide](https://makemoonshot.co/blog/how-to-start-clipping) aur [unke OpusClip comparison](https://makemoonshot.co/compare/moonshot-vs-opusclip) | Public guidance mein user pehle moment choose karta hai. Focus ek short ko finish karne par hai | Long recording se moments dhoondhna aur phir wahi finish karna apni main journey rakhein |
| [Moonshot Hinglish guide](https://makemoonshot.co/hi/blog/hinglish-caption-kaise-likhe) | Roman aur Devanagari selection, stable spellings aur word timing | Script ka naam plus same sentence ka sample. Language, writing system aur translation alag controls |
| [OpusClip ClipAnything](https://www.opus.pro/clipanything) | Topic, scene aur action prompts ke through discovery | Pehle transcript topic aur keyword search. Visual/audio scene search ka separate evaluation, especially gameplay |
| [Descript transcript correction](https://help.descript.com/script-editing/correct-your-transcript) | Transcript errors ko underlying speech badle bina fix kar sakte hain | Text correction aur media cut ki separate actions, labels aur undo log |
| [Riverside Magic Clips defaults](https://support.riverside.com/hc/en-us/articles/23649885908381-Set-default-preferences-for-Magic-Clips) | Ratio, framing, switching, branding aur pauses ki preferences | Ek reusable show preset mein caption glossary, crop, pace aur sound defaults. New upload par optional reuse |
| [Moonshot effects](https://makemoonshot.co/video-effects-for-reels) | Specific words par effects place karna aur renderer ke samples dekhna | Generic swatch ke saath real 3–6 s loop. Complex effects ke liye selected moment ka draft render |

**Trade-off** · Style picker pehle dikhana ek ready-made short ke liye appealing hai. 40-minute interview mein creator ko pehle useful answer dhoondhna hai. Isliye same home, mode-specific next step. Template counts ko quality signal nahi maanenge. Website par changing counts ko roadmap target bhi nahi banayenge.

## UI baseline

Dev build aur public landing ko same size ke browser viewport par blank state mein compare kiya. Values document top se button ka approximate starting y-coordinate hain. Font load, dev toolbar, viewport aur product updates numbers badal sakte hain. Ye visual observations hain, user study nahi.

| Screen | 1280 × 720 | 390 × 844 |
|---|---:|---:|
| Moonshot · Create video | 414 px | 380 px |
| ClipStudio · Auto Edit, first submit | 805 px | 1,001 px |
| ClipStudio · Auto Edit, second submit | 1,379 px | 4,222 px |
| ClipStudio · Find clips, first submit | 731 px | 943 px |
| ClipStudio · Find clips, mode-specific submit | 1,077 px | 1,609 px |

**Observed issues**

- Phone par Auto Edit ki blank page height 4,428 px thi. Header 2 rows mein wrap hua. Main form mein wordmark repeat hua. Har mode mein do alag submit labels dikhe. Detailed titles aur soundtrack decisions upload se pehle available hain. New goal first screen mein ek main decision.
- Desktop mein left side configuration aur right side dense title editor compete karte hain. Shorts Studio mein poora visual language dark gradient, Clipper mein cream and amber hai. App chrome stable rakhein aur dark surface media canvas tak limit karein.
- [JobForm](../../frontend/src/components/JobForm.tsx#L62) mein `auto_edit`, `detect_length` aur `review_before_render` interact karte hain. Auto Edit ke andar bhi long video split ho sakta hai, jabki review sirf explicit Find clips mode mein pass hota hai. Mode aur action label ko output ke saath lock karein.
- [Page state](../../frontend/src/app/page.tsx#L21) mein active job React state mein hai. Job ID ka stable route aur list UI nahi mila. [PreRenderReview](../../frontend/src/components/PreRenderReview.tsx#L21) candidate changes state mein rakhta hai. Isliye save-only aur persisted draft ka difference clear karna hoga.

## Current system ka map

| Area | Already available | Gap ya constraint |
|---|---|---|
| Frontend | [Next 16.3.3, React 19, Remotion](../../frontend/package.json), Tailwind, 4 tabs, [2.5 s polling](../../frontend/src/app/page.tsx#L66), cancel/resume | Ek page ke andar sab workflows. Poll errors console tak. Recent projects, deep links aur visible reconnect chahiye |
| Input | [Upload](../../backend/app/main.py#L257), [URL downloader](../../backend/app/pipeline/downloader.py), source quality choices, local cache | Upload full file memory mein read karta hai aur client ko absolute path deta hai. Large input aur remote fetching ke liye bounds, controlled media IDs aur validation chahiye |
| Speech | [Transcriber](../../backend/app/pipeline/transcriber.py#L442) mein configured Groq Whisper, local Faster-Whisper fallback, timed words, caption hints aur Hinglish normalization | Local model availability aur actual code-switch quality unverified. Local fallback se har downstream provider disabled hona guaranteed nahi |
| Discovery | [Selector](../../backend/app/pipeline/selector.py#L403) mein overlapping chunks, partial checkpoints, AI fallback, energy cues, ≥6 filter, title aur overlap dedupe, word boundary adjustment. [Local ranker](../../backend/app/pipeline/story_cut.py#L36) | >40% temporal overlap filter aur exact title match semantic repetition miss kar sakte hain. Score editorial estimate hai. Empty selection ab pipeline error banta hai |
| Job state | [Thread pool and JSON](../../backend/app/queue.py#L28) with four workers, cancellation, resume, saved transcript, candidates, ZIP | Per-process memory, direct JSON writes, stage restarts aur concurrent revisions ko guard karna hai. Incomplete jobs ke liye recovery test |
| Editor | [ClipStudio](../../frontend/src/components/ClipStudio.tsx), [timeline](../../frontend/src/components/VideoTimelineEditorModal.tsx#L568), caption cut, custom captions, undo, Hinglish polish, manual framing, [Remotion switches](../../frontend/src/components/Remotion/Remotion7TrackPanel.tsx#L65) | Candidate save path aur rendered-clip updates ke payloads differ. Title editing alag. Live preview aur final renderer alag implementations |
| Effects | [Director](../../backend/app/pipeline/director.py#L90), [beat sync](../../backend/app/pipeline/beats.py), [B-roll](../../backend/app/pipeline/broll.py), [title compositing](../../backend/app/pipeline/title_fx.py), [spatial estimation](../../backend/app/pipeline/spatial.py) | Layers ka toggle available hone se har path par actual effect guarantee nahi. Speech-driven director mein transitions default off. Rapid motion, hair, cuts, multiple people aur missing assets test karein |
| Styles | [16 title families × 4 recipes × 6 palettes](../../frontend/src/components/StyleLibrary.tsx#L10) = 384 combinations. 16 MP4 loops, 9 bundled font files, [creator presets](../../frontend/src/components/CreatorPresets.tsx) | 384 independent designs kehna misleading hoga. Current presets browser-local. Included stock B-roll aur music library chhoti hai |
| Framing | [OpenCV cascade](../../backend/app/pipeline/reframe.py#L61) largest detected face se smoothed path banata hai. Center/manual options | [Average crop](../../backend/app/pipeline/reframe.py#L96) ko [FFmpeg fixed crop](../../backend/app/pipeline/render.py#L269) consume karta hai. Path generate hota hai, actual active-speaker movement follow karna pending |
| Export | [FFmpeg](../../backend/app/pipeline/render.py#L208), ASS, music, SFX, B-roll, MP4, ZIP, re-render and [partial backup](../../backend/app/queue.py#L1080) | Same clip filename update hota hai. Backup mein complete edit plan nahi. [Remotion composition](../../frontend/src/components/Remotion/MoonshotComposition.tsx) mein title_fx drawing path nahi mila. SRT delivery endpoint nahi mila |
| Narrated shorts | [Keyframes](../../backend/app/pipeline/story_analyzer.py), [bilingual script](../../backend/app/pipeline/story_script.py), [voices](../../backend/app/pipeline/tts_engine.py), [short renderer](../../backend/app/pipeline/render_shorts.py) | Separate creation path aur fallback scripts. Review and source-grounding required. Live service quality untested |
| Publishing | [SQLite](../../backend/app/db.py), [channel UI](../../frontend/src/components/Publisher/PublisherHub.tsx), bulk import, [scheduler](../../backend/app/pipeline/publisher/scheduler.py), YouTube and Instagram adapters | [API startup](../../backend/app/main.py#L45) enables automatic due checks. Instagram uses a configured media URL, [success path](../../backend/app/pipeline/publisher/instagram.py#L41) can fall back to creation ID. Live result needs independent confirmation |
| Feedback | [Manual feedback UI](../../frontend/src/components/Analytics/FeedbackTracker.tsx) aur [hook_analytics write](../../backend/app/main.py#L1116) | Displayed examples hard-coded. Selector mein feedback read path nahi mila. Learning aur measured retention ke claims defer karein |

## Reproduced export difference

Temporary 8 s test video, 12 fps, generated tone, 720p output. Same fixed candidate 0–8 s, same timed transcript with one repeated sentence, one front title, smart edit aur story edit on, silence cleanup off. Selection aur speech mocked, FFmpeg real. Har path ke liye fresh job. Review mein koi manual trim nahi ki. Renderer call arguments aur output duration inspect kiye.

| Path | Output | Kept source time | Edit plan passed | Titles passed |
|---|---:|---|---|---:|
| Direct | 6.807 s | 0–2.11 plus 3.36–8 | Yes, one repeat removed | 1 |
| Review → batch | 8.000 s | 0–8 | Yes, no story removal | 1 |
| Review → single | 8.000 s | 0–8 | No | 0 |

[Review builder](../../backend/app/queue.py#L380) untouched candidate ko bhi full `keep_segments` deta hai. [Story decision](../../backend/app/queue.py#L477) existing ranges milne par skip hota hai. [Director](../../backend/app/pipeline/director.py#L102) bhi existing ranges ko user edits samajhta hai. [Single render](../../backend/app/queue.py#L846) mein `render_clip` ko `edit_plan` pass nahi hota. Saath hi [candidate save](../../frontend/src/components/VideoTimelineEditorModal.tsx#L902) mein layer changes round-trip verify karne chahiye.

**Fix ka invariant** · Agar creator ne kuch nahi badla, review sirf decision pause ho. Preview ke pehle effective cuts aur effects calculate aur save karo. Manual edit ko explicit operation rakho. Same revision ke liye har route same compiler use kare. 6.807 s universal expected duration nahi hai. Test mein equality aur preserved intent check karein.

## Checks performed

| Check | Result |
|---|---|
| Backend local environment · `python -B -m unittest -v test_director_plus test_title_fx test_auto_edit` with provider keys explicitly disabled | 8/8 pass. Synthetic signals, local media, mocked transcript, FFmpeg, title/RVM, face safety, beats, long-to-short flow |
| [Checkpoint checks](../../backend/test_checkpoint_pipeline.py) · 4 test functions explicitly called with temp storage and offline guards | 4/4 pass. Includes cleanup test omitted by file's main block. Cached dummy source tests state handling only |
| Additional same-source comparison above | Mismatch reproduced. Ad hoc diagnostic, no regression test added to app in planning phase |
| `tsc --noEmit --incremental false` from frontend | Pass |
| `eslint src` | 47 errors, 49 warnings. 37 explicit-any findings, 43 unused variables. Biggest error cluster PublisherHub, 16 |
| Browser | Local dev home HTTP 200. Two viewport sizes, no upload or live export through UI |

**Verification limits** · Production build, fresh dependency install, real speech quality, long-duration resource use, external URLs, social posting, OAuth, real phone hardware aur creator acceptance pending. Backend ke kuch old test scripts live service call karte hain, isliye unrestricted discovery nahi chalayi. Local tests pass hona clean deployment ka proof nahi.

## Setup aur public launch concerns

- [README](../../README.md) Next 15 aur MediaPipe mention karta hai. Manifest Next 16.3.3 hai aur main crop path OpenCV hai. [Title guide](../../TITLE_EFFECTS.md) silent preview bolti hai, current [preview route](../../backend/app/main.py#L347) audio aur music ko support karta hai. [Original tracker](../../PROJECT_PLAN.md) historical milestone hai.
- [Requirements](../../backend/requirements.txt) mein upload forms ke liye `python-multipart`, voices ke liye `edge-tts`, publisher ke liye `google-api-python-client` aur `google-auth-oauthlib` direct entries missing hain. Test clients aur browser test dependencies ko dev group mein pin karein. Verify with a clean install. RVM local model Git se bahar hai.
- [Dockerfile](../../backend/Dockerfile) poora backend context copy karta hai. [Docker ignore](../../backend/.dockerignore) local OAuth client JSON exclude nahi karta. Build context ko allowlist karein. Is audit mein kisi secret ki value inspect nahi ki.
- [Channels response](../../backend/app/main.py#L958) direct [database rows](../../backend/app/db.py#L126) return karta hai, credentials field bhi aa sakti hai. Default CORS broad hai aur user/workspace access checks routes par nahi mile. Public deployment se pehle [OWASP API risks](https://owasp.org/API-Security/editions/2023/en/0x11-t10/) aur [file upload guidance](https://cheatsheetseries.owasp.org/cheatsheets/File_Upload_Cheat_Sheet.html) ke against defensive tests karein. Ye code review hai, live exploitation ya leaked credentials ka claim nahi.

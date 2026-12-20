# ClipStudio · UI aur creator journey

[Plan](README.md) · [Audit](01-research.md) · [Engineering](03-engineering.md)

## First impression

**Headline** · “Find the part worth sharing.”
**Short mode** · “Give your take a clean edit.”
**Brand** · ClipStudio ka current warm colour aur compact wordmark rakhein. Piku ek original yellow bird hai jiske dark headphones aur filmstrip jaise wing markings hain. Character product mein kaam ki chhoti hints dega. Final name, artwork aur copy provisional hain.

Home ka kaam pehla decision aasaan banana hai. Aane wale ko teen cheezein samajh aani chahiye — file kahan deni hai, kya output milega aur process kaise start hoga. Long videos ke liye pehli useful cheez playable moment hai. Ek short ke liye pehli useful cheez apni footage par edit preview hai.

## Navigation

| Location | Content | Existing functionality ka ghar |
|---|---|---|
| Create | Upload, supported link, try sample, recommended mode | Clipper, Auto Edit |
| Projects | Recent, processing, needs review, drafts, rendered, failed, retry | Job status, review, results, downloads |
| Styles | Curated looks, favourites, brand presets, own footage preview | CreatorPresets, StyleLibrary, caption and title controls |
| More | Narrate, Publisher, Feedback, Preferences | Existing Shorts Studio, Publisher and Analytics |
| Project | Source → Moments → Editor → Export history | One working session with a persistent URL |

Phone par Create, Projects, Styles, More ki short navigation use karein. Editor mein navigation ki jagah back-to-project aur export dikhe. Advanced tools sheet mein khulein. Home par branding ek hi baar.

## Screen 1 · Create

**Desktop, target 1280 × 720**

```text
 Piku  ClipStudio        Create     Projects     Styles     More
 ───────────────────────────────────────────────────────────────
              Find the part worth sharing.
    ┌─────────────────────────────────────────────────┐
    │    [ Choose video ]   or   [ Paste a link ]     │
    │              Try a sample podcast               │
    ├─────────────────────────────────────────────────┤
    │    [ Find clips ✓ ]   [ Auto Edit ]             │
    │    Up to 3 clips  ·  15–60 s  ·  Hinglish   ▾   │
    │    More settings              [ Find moments → ] │
    └─────────────────────────────────────────────────┘
    Choose a look     Clean talk   Desi pop   Story   All styles
    Recent projects   Continue editing …
```

- Single source. File selected ho to filename, duration, thumbnail, replace aur remove visible hon. Link choose karne par URL input in place aaye. Unsupported source par accepted formats aur file fallback dein. Current API path ko screen par kabhi na dikhayein.
- Video ≤90 s par Auto Edit suggest karein. Longer par Find clips suggest karein. Explicit selection hamesha jeete. Duration unknown ho to suggestion ko final decision na banayein. Mode change se source, language aur style preserve hon.
- Find clips summary “Up to 3 · 15–60 s · Review first”. Auto Edit summary “One video · Keep all speech”. Filler cleanup, silence trimming aur retake removal separately selectable. Default full take par dialogue delete karne wale edits opt-in.
- Single CTA source valid hone par active ho. Upload progress, cancel and retry usi jagah. Duplicate submit, 384 count badge, always-open title controls aur technical provider jargon remove karein. Optional privacy line upload se pehle bataaye configured mode mein kya bahar ja sakta hai.
- **Phone 390 × 844** · 16 px sides, compact header, source area, two mode buttons, script sample, short summary, one full-width CTA. Initial CTA bottom ≤700 px target, first visible style row below. Small widths par text wrap. Software keyboard open ho to focused field aur next action uncovered rahen.

## Screen 2 · Analysis

Source name aur mode hamesha visible rahein. Status backend ki actual stage se aaye. “Reading audio” → “Transcribing” → “Finding moments” → “Ready to review”. Auto Edit fast route par “Preparing your edit”. Progress denominator known ho tabhi percent. Uploader bytes, transcript chunks aur completed clips alag measures hain.

| Situation | User sees | Recovery |
|---|---|---|
| Temporary disconnect | “Connection lost. Your job may still be running.” | Reconnect, check latest server state, no duplicate job |
| Unsupported or private link | “Couldn’t read this source.” | Replace link or choose owned file |
| Very little speech | “No clear spoken passage found.” | Choose a range manually, keep original audio, captions optional |
| Provider unavailable | “Using local transcript” only after successful local fallback | Show mode, retry if local model missing |
| Canceled | Saved progress aur exactly kya retained hai | Resume if supported, start new, separate remove action |
| Heavy title effect unavailable | Show affected layer and reason | Front text preview or retry with model available. Keep original revision |

## Screen 3 · Moments

Desktop left mein source player and transcript. Right mein ranked list. Phone par pehle selected moment ka player aur neeche stack. No final MP4 required to listen to a suggestion.

**Example candidate** · “Pehla client kaise mila?” · source 04:12–04:44 · 32 s
**Why this moment** · “Sawaal turant aata hai aur last line mein actual message ka example milta hai.”
**Controls** · Play · ±3 s context · Adjust edges · Keep · Skip · Edit

- Hook aur last meaningful line transcript se quote karein. Highlight exact range. Source clock aur edited duration alag labels. Context playback temporary ho, clip ke start/end apne aap na badlein.
- Score secondary detail hai. Evidence badges “Clear question”, “Specific answer” ya “Needs context”. Local estimates ko label karein. No guarantee of virality. Topic repetitions ko stack karein with best suggestion first.
- “Found 2 of up to 5” valid success hai. Zero par transcript search, manual start/end aur wider range suggestions dein. Manual picks par AI score fabricate na karein.
- Selected count sticky action mein dikhayein. Ek clip ko edit kar sakein, look selected clips par apply kar sakein. Batch apply se pehle changed settings ka summary. Individual locks preserve hon.
- Source delete ya refresh se unsaved selections lost na hon. Latest server save status visible rahe.

## Screen 4 · Editor

```text
  ← Moments   /   Pehla client      Saved · v3     Undo  Redo    Export
  ┌─────────────────────┬───────────────────────┬─────────────────────┐
  │ Transcript          │    9:16 preview       │ Caption / Style     │
  │ 04:12 Pehla client  │                       │ Script · Hinglish   │
  │ 04:15 Maine pehle…  │    [safe areas]       │ Show preset         │
  │ 04:22 Phir…         │    Raw | Edited       │ Titles · Audio      │
  │ Fix text · Cut      │    00:03 / 00:32      │ Framing · B-roll    │
  ├─────────────────────┴───────────────────────┴─────────────────────┤
  │ Waveform + kept speech    ▕    captions     ▕    expand tracks    │
  └───────────────────────────────────────────────────────────────────┘
```

- **Correct text** · “Anaiya” → “Anaya”. Keep original word IDs, audio and timing. Show count before applying to other matches in this project. Save to creator glossary optional. Glossary excluded from public templates.
- **Cut from video** · Selection highlighted in transcript and waveform. Show exact duration to remove, audition splice, undo or restore. Removed text collapsible. A muted title, disabled caption and removed audio are different actions.
- **Language** · Sample “Mera pehla client” / “मेरा पहला क्लाइंट”. Show script and language together. English speech stays intact when changing Hindi script. Translated English is a separate optional output requiring review. Preserve ₹, percentages, negation, names and brand spellings.
- **Layers** · Contextual panel follows selection. Each B-roll, title, zoom, sound and music item supports only operations honoured by the renderer. Offer move, trim, replace, mute, delete or reset as relevant. “Why here?” links to triggering words. Speaker framing wins over decorative text. No matching stock means stay on speaker.
- **Proof** · Draft preview for quick interaction. “Check this section” runs the same server renderer and same saved revision on a short window. Scrub between raw and edited using mapped time. Show a stale-preview badge after edits. Mark illustrative stock demo separately.
- **Phone** · Player first, time and undo next. Transcript, Looks, Audio, Crop open one sheet at a time. Tap a phrase to seek. Cut and correct visible in the selection toolbar. Numeric trim fields and nudge buttons alongside drag. Keep export visible with safe-area padding.
- **Keyboard** · Space play/pause, J/K/L shuttle, I/O mark, Ctrl/Cmd+Z undo, Shift+Ctrl/Cmd+Z redo. Disable media shortcuts inside editable text. Escape closes sheet and restores focus. An explicit command applies cuts.

## Screen 5 · Export and return

Show filename, revision, destination, duration, ratio, resolution and output types. Default vertical MP4 at source-appropriate quality, optional matching SRT. Preview first/last second, unresolved words, out-of-frame titles and missing media. Empty or broken timelines block render. Warnings explain the affected moment and take the user there.

Export selected → processing in Projects → play final file, download individually or selected ZIP. Earlier versions remain available subject to disclosed storage policy. Rerender failure leaves previous good version playable. “Prepare post” opens a separate draft and never posts automatically. Scheduler needs explicit account, visibility, date, time zone, approved render and confirmation.

## Style system and mascot

| Element | Direction |
|---|---|
| Palette | Warm background `#FAF9F6`, ink `#191A1E`, amber `#FFD34D` with ink text, off-white surfaces, muted copy `#605E58`, blue focus ring `#3159C9`. Dark media canvas. Use the same tokens for every module |
| Typography | Plus Jakarta Sans for display, Inter for UI, Devanagari-compatible fallback verified on mobile and Linux. 36–44 px desktop hero, 26–32 px mobile, 16 px input/body, 13–14 px metadata. Consistent tabular timecodes |
| Spacing | 4/8 px rhythm, 12–16 px controls radius, 20 px panel radius, no nested card stacks. One dominant action per stage |
| Look picker | Start with Clean Talk, Desi Pop, Editorial, Pulse, Behind Person, Orbit. Filter by intent, favourites and script coverage. Use short muted samples on request, static poster otherwise. Pick a look, then adjust its palette and intensity |
| Mascot | Piku silhouette at 24 px in header, 64–96 px on sample/empty state. Two-frame film wing, headphones, amber plumage. Tiny listening tilt during transcription, points to selected phrase on review, quiet check on export. Use static expression under reduced motion |
| Voice | Short contextual hints. “Do achhe moments mile. Dono sun lo.” “Naam ek baar check kar lo.” “Pichhla export safe hai.” Show only when true. No floating chat covering media or mascot burned into exports |
| Accessibility | Aim [WCAG 2.2 AA](https://www.w3.org/TR/WCAG22/), [4.5:1 normal text contrast](https://www.w3.org/WAI/WCAG22/Understanding/contrast-minimum.html), visible focus, keyboard navigation, 44 px design target for touch, status announcements, captions, reduced motion and alternatives to drag |

## UI acceptance

At 320, 390, 768, 1280 and 1440 px test both modes, long Hindi strings, large numbers, small landscape height, keyboard entry, slow network and missing asset states. Page-level horizontal overflow zero. Primary control reachable without competing submit labels. Verify real iOS Safari and Android Chrome with portrait uploads. Observe whether creators can identify what will be cut, what will be uploaded, and how to get back to the last version.

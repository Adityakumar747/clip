# Engineering aur delivery

[Plan](README.md) · [Evidence](01-research.md) · [Experience](02-experience.md)

**Decision** · Next.js App Router, Tailwind, FastAPI, FFmpeg, ASS, OpenCV, existing transcription/selection aur Remotion player ko retain karein. App ko modular monolith rakhein. Current bug ka reason duplicated render decisions hain. First refactor render contract hoga. New infrastructure tab add karein jab actual workload justify kare.

## Current path and target ownership

Current root page tabs aur active job ko memory mein rakhta hai. API mein 51 decorated method routes hain. [main.py](../../backend/app/main.py) 1,831 lines, [queue.py](../../backend/app/queue.py) 1,323, [JobForm](../../frontend/src/components/JobForm.tsx) 1,071, [timeline modal](../../frontend/src/components/VideoTimelineEditorModal.tsx) 2,443, [PublisherHub](../../frontend/src/components/Publisher/PublisherHub.tsx) 1,399. Ye split boundaries identify karte hain. Sirf line count kam karne ke liye rewrites avoid karein.

**Proposed layout** · New modules incrementally extract honge. Existing imports ko compatibility wrappers se preserve karein. Ye target tree hai.

```text
frontend/src/
  app/
    page.tsx                            create
    projects/page.tsx                   recent and recovery
    projects/[projectId]/page.tsx       job status and moment review
    projects/[projectId]/edit/[clipId]/page.tsx
    styles/page.tsx
    tools/                              narrate, publisher, feedback
  features/
    create/          SourcePicker, ModeChoice, StyleStrip, StartSummary
    projects/        ProjectList, JobStatus, useJobStatus
    moments/         CandidateList, SourcePlayer, RangeTrim, WhySelected
    editor/          Transcript, Canvas, Inspector, Timeline, revision state
    exports/         ExportSheet, RenderHistory
    styles/          recipes, title layer UI, creator defaults
    shorts/          existing script and voice workflow
    publisher/       accounts, queue, calendar, approval
  components/        shared inputs, buttons, sheets, empty states, Piku
  lib/               API client, generated types, timeline mapping, tokens

backend/app/
  main.py            application setup and router registration
  api/               sources, jobs, projects, clips, renders, publisher
  schemas/           requests, public responses, edit plan versions
  services/          ingest, analysis, selection, plan builder, renders
  repositories/      projects, jobs, revisions, assets, publication queue
  workers/           local job runner, render limits, publisher opt-in
  pipeline/          existing media, AI and FFmpeg implementations
backend/tests/
  fixtures/          synthetic speech timings, known edit plans, licensed demos
  unit/              selection, time map, caption grouping, request validation
  integration/       upload, checkpoint, review, render, revision and access
frontend/tests/      happy path, recovery, mobile, accessibility
```

Read the installed Next guides before frontend changes per [frontend/AGENTS.md](../../frontend/AGENTS.md). Keep route shells small. Put upload state at project scope, editing operations in a reducer, server revision as durable truth. Split the timeline only after coverage for its current controls. Keep large editor code, optional fonts and publisher modules out of the Create route until needed.

## End-to-end architecture

```text
Owned file or approved URL
  → asset ID + media probe + preview proxy
  → project + resumable job
  → word transcript + audio features
     ├─ Find clips → candidate windows → validate, rank, group duplicates
     └─ Auto Edit  → one full-source window
  → calculate and persist edit draft per candidate
  → review, transcript fixes, manual operations
  → validated immutable revision
     ├─ browser preview with reduced-cost effects
     ├─ proof range using the export renderer
     └─ selected renders → MP4, SRT, ZIP → optional approved post
```

**Private pilot** · SQLite plus local disk and one supervised service is sufficient as a starting hypothesis. Keep render execution bounded. Start with one heavy render per machine and measure CPU, memory, disk, queue time and throughput. Current executor has four threads. Avoid assuming four simultaneous encodes are safe. Reuse audio features, transcript and proxy within a project.

**Growth path** · When restarts, queue delay or parallel users demand multiple workers, migrate to a durable job lease, separate media workers, managed database and scoped object storage. Measure before choosing GPU, Redis or a specific cloud vendor. Public SaaS requires ownership and quota enforcement regardless of machine count.

## One revision for every render

1. Separate `mode = find_clips | auto_edit` from `review`, `trim_retakes`, `trim_silence`, `remove_fillers` and `normalize_audio`. Keep legacy flags at the API boundary. Resolve duration suggestion once. Validate min ≤ max for every mode using ranges including legacy auto-detection.
2. Create `build_candidate_plan` before review. Store source ID, transcript revision, selected source bounds, normalized keep intervals, crop, effect references, caption choices, music, templates, auto decisions and selection evidence. Add `cuts_origin = suggested | manual | restored`. An untouched full interval must never count as a manual override.
3. Save corrections and manual edits explicitly. If creator moves boundaries, rebase the affected cues. Preserve manual locks. Resolve provider choices and random assets once per revision. Persist the selected asset identity and content hash. No AI re-run merely because Export was pressed.
4. One `render_revision` service accepts validated revision, export profile and optional proof range. Direct, review-single, review-batch, gallery re-render and publisher edits should call it. Batch loops over IDs. Preview uses a cheaper resolution when possible and the same cut map. Titles, motion and captions need proof frames because Remotion and FFmpeg rasterize differently.
5. Write to a temporary output, validate with ffprobe, then atomically mark revision ready. A new revision writes a new path. Never overwrite the last successful artifact before validation. ZIP manifest binds selected clip IDs, revision IDs and checksums. A failed clip is retriable independently.

### Time model

- Persist integer microseconds and half-open source intervals `[start, end)`. Keep transcript words anchored to source time with stable IDs. Caption correction is a display layer. Separate media removal changes keep intervals. Timed text can be hidden without deleting original audio.
- For constant speed `s`, a source point `t` in retained range `i` maps to `(sum(previous retained durations) + t - start_i) / s`. Points in removed spans have no output time. Keep exact arithmetic until conversion to frame or SRT precision. Map output time back to source for seeking. End cards append output-only time.
- Example · Keep [0, 2) and [4, 10) at 2×. Total speech becomes 4 s. Source 6 s lands at output 2 s. Source 3 s goes away. A title authored at output 2 s stays at 2 s. A zoom attached to the source word at 6 s follows the word.
- Source-anchored events carry word ID or source range. Output-anchored events use explicit output time. Clip intervals to retained ranges and drop empty events. Rebase for proof start after compiling the full timeline. Avoid dividing timestamps twice. Validate title bounds, audio delay, crop and all file references.
- Share JSON fixtures across Python and TypeScript with expected cuts, frame indices, SRT times and reverse seeks. Assert agreement within one frame. For final delivery, verify actual decoded audio and frames alongside metadata.

## Clip selection quality

1. Segment speech on sentence boundaries and pauses. Keep cross-chunk context. Generate time-bounded candidates with exact first and last source lines. Store provenance for model or local ranking.
2. Keep existing minimum 6/10 and requested count as a ceiling. Evaluate complete thought, independence, specificity, clear payoff, audio quality and source fidelity. Prevent edits that drop a negative, a condition or attribution. A score estimates editorial fit.
3. Apply duration, bounds and overlap checks again after word snapping. Rank stronger candidates first within a chunk before suppression. Start with existing >40% overlap and same-title rule. Evaluate normalized phrase overlap and topic similarity on human-labeled examples before adding embeddings.
4. Inspect last words for truncated endings and first lines for dangling pronouns. Try small context extension inside allowed length. If uncertain, label “Needs context”. For weak inputs allow zero and manual clipping. Reserve provider failure state for actual processing failures.
5. Distinguish selection duration and edited duration. Recheck minimum after cleanup and playback speed. Never add unrelated dialogue to hit a time target. Show source timestamp, actual output length and reason.
6. For framing start with shot boundaries, face tracks and safe crop interpolation. Test handovers and overlap before claiming speaker detection. Two speakers or low confidence should permit split, fit/blur or manual lock. Preserve slide text with picture-in-picture. Evaluate speaker inference independently of face size.

## Persistence and API migration

| Entity | Minimum information |
|---|---|
| Project and asset | Stable ID, workspace/owner, source reference, fingerprint, duration, dimensions, proxy, expiry, processing policy |
| Analysis and job | Input/version hash, transcript version, stage, attempt, progress, cancellation, lease/heartbeat, safe error, timestamps |
| Candidate | Stable ID independent of list order, source bounds, evidence, score origin, enabled state, draft revision |
| Revision | Schema version, parent, validated cut map, word corrections, effects, asset references, profile, author, timestamp |
| Render | Revision ID, settings hash, state, file references, duration, checksum, error, created time |
| Publication | Approved render ID, account reference, destination, privacy, UTC time and display timezone, idempotency key, verified remote receipt |

**Proposed endpoints** · Existing `/api/jobs` family stays available during migration.

| Contract | Behaviour |
|---|---|
| `POST /api/assets` | Stream bounded file, return opaque media ID and probe metadata. Resume upload later if needed |
| `POST /api/projects`, `GET /api/projects`, `GET /api/projects/{id}` | Create, list and restore authorized jobs/drafts. Cursor pagination. Safe status and selected media only |
| `POST /api/jobs`, `GET /api/jobs/{id}` | Accept project, input ID, explicit mode and validated settings. Return resolved mode, progress, review-ready or no-match. Keep legacy request adapter |
| `PATCH /api/projects/{id}/clips/{clipId}` | Save selected changes with expected parent revision. Reject stale writes with conflict and preserve both drafts |
| `POST /api/renders`, `GET /api/renders/{id}` | Accept selected revision IDs, profile and optional proof range. Idempotent retries. Return scoped download references |
| `POST /api/publications` | Separate explicit approval of an exact render, account and time. Disabled by default for the pilot |

First index existing `job.json` in place for private recovery. Keep original files untouched. Unknown ownership remains local and unassigned until imported by an authorized owner. Back up SQLite, migrate additively, validate record counts and sample checksums. Read legacy jobs through a version adapter. Enable new flow behind a flag. Rollback reads previous files and leaves new versions intact. Regenerate TS request and response types from a reviewed OpenAPI snapshot. Keep polling initially, use backoff and a visible reconnect flow before adding event streaming.

## Public release gate

Current recommendation is private-only. [OWASP API Security](https://owasp.org/API-Security/editions/2023/en/0x11-t10/) and the [OWASP upload checklist](https://cheatsheetseries.owasp.org/cheatsheets/File_Upload_Cheat_Sheet.html) inform these checks.

- Authenticate and authorize project, list, source, status, render, ZIP, publisher, feedback and deletion operations by workspace. Use explicit allowed frontend origins. CORS does not replace ownership checks. Give media links short lifetimes.
- Remove credentials from API responses and client state. Keep secrets server-side with narrowly scoped access, redact logs and exclude local OAuth credentials, media and model caches from Docker context. Verify the actual build contents before release.
- IDs replace arbitrary filesystem paths everywhere including music, title, end card and B-roll. Validate upload format with a media probe, bound bytes, duration, dimensions, codecs and archive expansion. Limit URL ingest to supported sources, restrict outbound destinations and revalidate redirects. Use time, disk, concurrency and provider budgets.
- Disclose actual processing destinations before submission. A local-only choice must prevent every remote provider including fallback, stock search, narration and script analysis. Offline model missing should stop with a clear choice. Log aggregate timings only. Provide deletion, retention and cleanup rules for sources, proxies, transcripts and exports.
- Separate publisher worker with opt-in startup, atomic job claim, retry guard and audit records. Store timezone explicitly. No live post from test jobs. A sandbox response, unconfirmed media container, missing ID or timeout cannot count as success. Confirm remote status before retry.
- Review rights and consent for uploaded footage, music, stock, fonts and generated voices. Keep an asset provenance manifest and retain existing credits. Confirm applicable platform terms before enabling new connectors.

## Implementation queue

| Order | First patch scope | Acceptance |
|---|---|---|
| 01 | Offline fixtures, guard external tests, dependency groups and scheduler switch | Clean env passes current 12 offline checks. API test startup cannot post. CI reports existing lint debt and prevents new issues |
| 02 | Add regression for 8 s fixture from [audit](01-research.md), then extract plan builder and shared render call from queue | Test fails on current branch, passes on direct, reviewed single, batch, unchanged re-render. Explicit manual override preserved |
| 03 | Project index, durable drafts, safe public responses and versioned outputs | Refresh, cancel, restart, retry and failed rerender preserve correct state. No server path in new DTOs |
| 04 | Create page and route shell, source picker, mode summary, Piku and starter styles | One CTA visible in measured viewports, keyboard accessible, no mode surprises, old flow available behind flag |
| 05 | Source player and Moments, evidence, shortlist, manual range, empty state | Review before encode. Skip never creates final file. Rejected suggestions and candidate edits survive reload |
| 06 | Editor transcript and revision operations, proof preview, glossary and original/edited toggle | Caption fix leaves audio untouched. Cut restores exactly after undo. Selected words and effects remain synchronized |
| 07 | Export history, MP4/SRT, ZIP manifest and failure recovery | Selected versions match downloads. Old output still playable. One failed item can retry |
| 08 | Pilot, device fixes, documentation and lint cleanup | Success criteria in [plan](README.md) reviewed. Decide next feature using rejection reasons. Complete public release gate before public access |

## Verification matrix

| Test | Expected result |
|---|---|
| 89.9 / 90 / 90.1 s, explicit Auto or Find, duration unknown | Suggestion obeys threshold, explicit choice wins, invalid min/max rejected |
| One, zero, overlapping, same topic, bad score, cross-chunk ending | Never exceed cap, no weak forced clips, valid no-match with manual fallback, corrected boundaries |
| Review untouched, edited and undo, single vs batch, speed 0.5/1/1.5/2× | Same revision gives same keep map and events. Titles and caption timing within one frame, audio alignment checked |
| Hindi script, Roman Hindi, English brand names, ₹1,500, “nahi”, fast speech | Verify token timings, spelling corrections, negation, font shaping and safe lines in MP4 and SRT |
| No model, no stock, quiet speech, no audio, portrait, slides, two speakers | Clear fallback, no false output claim, cheeks and text visible, appropriate manual options |
| Restart midway, refresh during review, slow network, stale save, disk full, double export | Recover saved stage, show conflict, bounded retry, no accidental duplicate, last successful file intact |
| Two test workspaces, expired link, oversized file, local-only job, publisher off | No cross-workspace access, no credentials in client, bounded failure, no outbound job calls or post |
| Browser 320–1440 px, keyboard, reduced motion, phone, long titles | No page overflow, primary action visible, no trapped focus, all actions reachable |

Capture input duration, render duration, peak memory, disk usage, provider minutes, output checksum and failure stage per fixture. Compare p50 and p95 only after enough samples. For creator sessions record only consented feedback and anonymized timings. Never log raw private captions, media or access tokens.

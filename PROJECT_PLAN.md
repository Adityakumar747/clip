# AI Clipping Agent - Master Execution Plan & Project State

> **17 December 2026 planning update** — See the [ClipStudio product and delivery plan](docs/plan/README.md) for the current audit, mascot and UI proposal, and implementation order. The checklist below records the original milestone. The new roadmap is proposed work.

> **IMPORTANT FOR MODEL/SESSION SWITCHING:**
> This file contains the complete blueprint, project state, task progress, and architecture decisions.
> Whenever a new session or model takes over, **READ THIS FILE FIRST** to resume work seamlessly without asking the user to repeat instructions or re-implement past steps.

---

## 1. Project Overview & Architecture Goal

Build a full-stack web application named **Clipping Agent**.
- **Frontend**: Next.js (React) + Tailwind CSS (SPA UI: URL input, clip options, filters/subtitles, job progress, video gallery download).
- **Backend**: Python FastAPI service running video ingestion (`yt-dlp`), transcription (`faster-whisper`), LLM clip selection via Groq API (`llama-3.3-70b-versatile`), smart subject reframing (`mediapipe` + `opencv-python`), filter application, subtitle generation (`.ass`), and rendering (`ffmpeg`).
- **Core Principle (Non-Negotiable)**: **Quality Over Quantity**. Requested clip count $N$ is a CEILING, never a target to force fill. Scores are hard-filtered ($\ge 6$). UI transparently reports when fewer clips clear the bar.

---

## 2. Directory Structure

`y:/clipping/`
- `PROJECT_PLAN.md` (this file)
- `frontend/` (Next.js App Router, Tailwind CSS, lucide-react)
- `backend/` (FastAPI, Python requirements, pipeline modules, job worker)
  - `app/`
    - `main.py` (FastAPI router & endpoints)
    - `config.py` (Env settings)
    - `queue.py` (Background job store & runner)
    - `pipeline/`
      - `downloader.py` (`yt-dlp` wrapper)
      - `transcriber.py` (`faster-whisper` wrapper with word-level timestamps)
      - `selector.py` (Groq LLM prompt & hard quality thresholding)
      - `reframe.py` (MediaPipe face detection + smooth moving average crop center)
      - `filters.py` (ffmpeg filter chain generator)
      - `captions.py` (`.ass` subtitle generator for presets)
      - `render.py` (`ffmpeg` clip cutting, crop, color grade, burn-in)
  - `requirements.txt`
  - `.env.example`
- `README.md` (Local setup guide + Vercel / Oracle Cloud VM deployment instructions)

---

## 3. Detailed Progress Checklist

- [x] Step 1: Project Plan & Master Tracker initialization (`PROJECT_PLAN.md`)
- [x] Step 2: Backend Structure & Core Dependencies setup (`requirements.txt`, `.env.example`, FastAPI setup)
- [x] Step 3: Backend Pipeline Modules implementation
  - [x] `downloader.py` (YouTube video pull)
  - [x] `transcriber.py` (`faster-whisper` word timestamps)
  - [x] `selector.py` (Multi-provider AI: Groq Qwen/Llama + Google Gemini 2.5 Flash + Auto router, chunking, prompt enforcement, score filtering $\ge 6$)
  - [x] `reframe.py` (MediaPipe face tracking at 5fps, 1s moving avg smoothing, crop clamping)
  - [x] `filters.py` (Presets: None, Vibrant, Warm, Cool, Moody B&W, Cinematic Vignette)
  - [x] `captions.py` (`.ass` generator for styles: Bold Karaoke Yellow, Minimal White, Boxed Highlight, Big Center Word)
  - [x] `render.py` (ffmpeg dynamic crop + filter + subtitle burn-in)
- [x] Step 4: FastAPI Job Queue & Endpoints (`/api/jobs`, `/api/jobs/{id}`, `/api/clips/{id}/download`, `/api/jobs/{id}/download-all`, `/api/providers`)
- [x] Step 5: Frontend Application (Next.js 16 + Tailwind)
  - [x] Page 1: Job Configuration (URL, AI Provider Selector, count ceiling slider, min/max length, subtitle preset cards, filter swatches, auto-reframe toggle)
  - [x] Page 2: Live Progress & Status Indicator (transcribing -> selecting -> rendering x/N with quality warning if fewer moments clear bar)
  - [x] Page 3: Results Gallery (Vertical video preview player, hook text, score badge, download button, ZIP download button)
- [x] Step 6: Complete README & Deployment Guide (Local Dev + Vercel Frontend + VM/Docker Backend)
- [x] Step 7: Verification & Final Handover (Verified frontend build & backend selector test)

---

## 4. Preset Definitions

### Subtitle Styles
1. `bold_karaoke_yellow`: Arial Black, 80pt, White base, Yellow highlight (lower-third)
2. `minimal_white`: Helvetica, 60pt, White base, line fade-in (bottom)
3. `boxed_highlight`: Arial Black, 70pt, White base, #00D7FF highlight with dark box (center)
4. `big_center_word`: Arial Black, 110pt, single word centered (center)

### Video Filters (ffmpeg -vf chain)
1. `none`: `""`
2. `vibrant`: `"eq=saturation=1.3:contrast=1.1"`
3. `warm`: `"colorbalance=rs=0.1:gs=0.02:bs=-0.1"`
4. `cool`: `"colorbalance=rs=-0.08:gs=0.0:bs=0.12"`
5. `moody_bw`: `"hue=s=0,eq=contrast=1.2:brightness=-0.02"`
6. `cinematic_vignette`: `"eq=contrast=1.08:saturation=1.1,vignette=PI/5"`

---

## 5. Session Resume Instructions for Future AI Models
If you are an AI model continuing this task:
1. Read this file `PROJECT_PLAN.md` to see what steps are marked `[x]` vs `[ ]`.
2. Pick up from the first unchecked `[ ]` step.
3. Keep updating `PROJECT_PLAN.md` after completing major steps.

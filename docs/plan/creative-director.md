# AI Creative Director

Import a recording, select **Auto Edit** or **Find clips**, pick a pack and enable **AI Creative Director**. Use **Local only** to keep the entire job on the machine. The director defaults off. Its switch is separate from the transcription and story provider. For the API or the MCP start_edit tool send `creative_director: true` with the usual project options.

## Connect a model

When running the backend from the backend directory, add the following to its .env file, substituting the actual loopback server port and served model ID. Restart the backend.

```dotenv
LOCAL_LLM_BASE_URL=http://127.0.0.1:1234/v1
LOCAL_LLM_MODEL=your-served-model-id
```

Set LOCAL_LLM_API_KEY only if that server requires it. The server must support OpenAI-compatible chat completions. The same settings also support existing local story and selection tools. The director sends transcript excerpts and indexed choices for up to 24 beats to the local endpoint. It accepts only validated choices for labels, cutaways, animation and sound. It never executes model code. A model server might itself relay data, so choose an offline server for private work.

## Review

Expand **AI Creative Director** in review to seek to individual scenes. Status offline means rules, local_model means the server returned a valid decision list, fallback means rules after a model error, and unavailable means the base edit was retained. The report describes the original automatic cut. Edits to the timeline can invalidate its timestamps.

The director combines speech timing with sampled source frames. It can add locally matched footage and sound accents, change the cinema insert label and create up to five titles including existing titles. A paper portrait uses the optional RVM model. Locked or muted layers, short intervals and reserved regions may suppress a cue. Generic stock footage is illustrative. Check transcript errors, locations and factual claims before publishing.

## Reproduce the comparison

Place a Hindi excerpt at video-projects/story-lab/media/director.mp4. From backend run `venv\Scripts\python.exe -B check_cinema.py director baseline`. Both runs use the Saffron Diary pack, local speech recognition, no model endpoint and no publishing. The automatic preview videos, SRTs and plans go under video-projects/story-lab/renders in director and baseline. Uploaded footage, generated examples and installed model weights stay local.


## Frame-aware editing and quality review

The director samples up to three frames per scene for up to 32 evenly distributed scenes. For longer edits it still uses the transcript on unsampled scenes. The scene inspector shows the estimated type. A speaker label indicates a visible face. It does not identify the voice. Rapid motion and screen-like frames can suppress automatic cutaways, zooms and titles. Locked tracks remain under creator control.

With RVM installed, a suitable face and an active cinema pack, an editorial insert can combine the moving subject with an animated notebook or graphic background. Enable Reduced motion to avoid these inserts. Five original motion illustrations cover education, savings, graduation, work and travel. The local B-roll search gives tagged user clips priority. Run `venv\Scripts\python.exe -B build_illustrations.py` from backend to regenerate the illustrated assets.

In review expand **Quality checks** after a render. The report covers audio/video timing, loudness, peak level, silence, near-black intervals, freezes and duration. Jump to a flagged time to check it. Safe automated repairs are described below. Other warnings are advisory. Review captions, identities, pacing and editorial meaning separately.

Run `venv\Scripts\python.exe -B check_cinema.py phase5` from backend to test the same director.mp4 input without overwriting the previous director output. The generated plan contains per-scene visual observations and the rendered media report.


## Phase 6 live draft and export

Leave Review before exporting on. Director projects now stop with a plan and no automatic proof MP4. The app may still create an editor proxy. Live draft uses Remotion Player to play the source, timed cuts, B-roll, editable titles and caption approximations. Under Adjust titles, change wording or timing. Existing collages also have an illustration selector. A draft is approximate, particularly for segmentation, crop, fonts and sound. Use the manual proof for an exact MP4 or approve export directly. A matching proof is eligible for reuse. Turning review off explicitly requests immediate export.

Set LOCAL_VISION_MODEL in the backend environment to an image-capable model served at LOCAL_LLM_BASE_URL. Restart the backend. Text and vision model names are independent. Image analysis uses up to four contact sheets with at most nine frame samples each on loopback. Verify that your model server itself stays local before sending private recordings. Without this setting the editor combines speech cues with local face, motion and object analysis. The inspector reports the provider. Visual sampling is capped at 32 scenes. The model chooses among supported motifs and subject types. It cannot execute arbitrary code.

Study, travel, career, finance and notes artwork is shared between FFmpeg export and the browser. Run `venv\Scripts\python.exe -B build_draft_art.py` in backend to refresh the draft vectors after changing director_art.py. A project-local .director-cache can reuse a cropped, untitled intermediate when the input file identity, timestamps and encoding arguments match. Eligible base files share a 256 MiB per-project budget. Stage-specific composites still render on export.

A completed Director render gets an independent media check. Eligible loudness, peak or verified trailing silence issues get one audio correction pass that copies video packets. A detected black or frozen interval inside an unlocked, automatically added illustration can trigger one retry without that insert. Only a checked replacement is saved. The system does not rewrite uncertain transcript phrases, choose a new story or claim aesthetic approval. Check warnings and speech before sharing.

Run `venv\Scripts\python.exe -B check_cinema.py phase6` from backend with the director.mp4 fixture. This verifies that the job reaches review without an output, approves the test plan, and checks the resulting export. Live model endpoints and publishing are disabled for this test.


## Phase 7 cloud vision

In Auto Edit choose a file and enable AI Creative Director. Leave Review before exporting on. The Vision analysis selector defaults to on-device processing. When Local only is on, cloud vision is blocked. Otherwise select one configured provider for this job. The selection resets after submission. Review scene observations and editorial explanations before export.

| Provider | Backend environment key | Model setting |
| --- | --- | --- |
| Groq | GROQ_API_KEY | GROQ_VISION_MODEL |
| Gemini | GEMINI_API_KEY | GEMINI_VISION_MODEL |
| Claude | ANTHROPIC_API_KEY | ANTHROPIC_VISION_MODEL |
| OpenAI | OPENAI_API_KEY | OPENAI_VISION_MODEL |

Configure the backend environment or backend/.env and restart the backend. Choose an image-capable model ID supported by the specified API. Only the configured model names reach the browser. A configured entry does not guarantee quota or access. Never put keys in frontend files. A hosted installation uses the operator's server credentials, shared by its users. Restrict access to trusted users.

The vision request includes one sampled thumbnail and up to 220 transcript characters per sampled scene, up to 32 scenes per output clip. Sheets contain at most nine thumbnails. Other features such as speech recognition, stock search or clip selection have their own settings and may also contact providers. Cloud analysis consumes API quota. Invalid plans fall back to local rules without requesting a second cloud provider. Explanations can contain model mistakes. They are kept separate from rendered text.

On the API, set creative_director to true and vision_provider to groq, gemini, anthropic, openai or offline. GET /api/vision/providers lists the configured models. Direct provider selection is separate from [assistant MCP control](assistant-setup.md). Connecting an MCP client does not transfer your subscription or API credentials.

For the private Hindi example, check_cloud_story.py replays saved, validated decisions from the seven-frame Groq test only on matching transcript text and frame times. It requires the local phase6 plan and phase7 decisions file and makes no fresh API calls.

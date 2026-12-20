# ClipStudio on Windows

Use a trusted personal workstation. The editor and project API are local, single-user services. Do not expose the editor or port 8000 to the internet.

## Start here

From the project root in PowerShell, run either of these commands. The first disables posting. The second runs the full studio and honors saved publishing approvals.

```powershell
.\backend\venv\Scripts\python.exe run_studio.py --no-publish
```

```powershell
.\backend\venv\Scripts\python.exe run_studio.py
```

Open [ClipStudio](http://127.0.0.1:3000). Keep the terminal open. Ctrl+C stops the services. Browser preferences are origin-specific. Creator, review and timeline drafts also sync to the local editor storage with revision checks. Rendered projects, archives and approved schedules live in backend storage. Changing from localhost to 127.0.0.1 creates a different browser storage origin.

## Edit a short or a long video

1. Select **Watch example** to compare the original with the edited example. It combines licensed motion footage and synthetic English narration. [Template and footage credits](motion.md). The bundled demo has a corrected English transcript and uses local clip selection. Upload your own file to test speech recognition.
2. Drop a file on the source area, select **Upload video** or paste a supported video URL. Use material you have permission to process. Some websites require login or disallow downloads. The default limit is 8 GiB per file. The browser checks hashes in 8 MiB chunks and can resume by selecting the same file again. Projects → Storage shows per-project usage, free disk space and an estimated re-export allowance of three times the existing MP4 sizes plus 64 MiB. Check **Cleanup preview** for item sizes and protected references. Select abandoned transfers, expired unapproved review copies, stale playback proxies or interrupted export files at least seven days old. Confirm to remove eligible items. Active or approved review copies, completed exports, history and sources are kept.
3. Choose **Find clips** for complete moments or **Auto Edit** for one full-length edit. The requested count is a maximum. Choose **Output** for duration and topic. Pick a style in the gallery. Open **Customize edit** to fine-tune layers, effects, music and presets.
4. Select Auto detect, English, Hindi for Devanagari, or Hinglish for Romanized speech. Correct spelling and code switches in the transcript. The speech language controls transcription. Use the dubbing tools for translations. Auto detect can make mistakes on short phrases.
5. Audition the range and its context. Set start and end on the source player to add your own clip. Edit the transcript, crop and effects. **Render preview** runs the export pipeline. The interactive timeline gives a quick approximation. Review the rendered file before publishing.
6. Export a selection, download MP4, SRT or ZIP, or send finished clips to the Publisher library. Review project history under **Projects**. Open **Thumbnail, dubbing & team review** to download earlier versions, generate a cover or replace the audio in a copy. Dubbing uses local synthetic voices. Where the original and edit plan are available, render a clean master or a timed dub with matching captions and music. Check the translated script and each line’s duration. Older projects may need their original footage.
7. [Connect YouTube or Instagram and review a schedule](publishing.md). Keep the backend or standalone publisher running and online for automatic uploads. Test the flow with a private YouTube upload you approve before enabling a public queue.

## Processing choices

- Local Whisper uses the small CPU model by default. The first transcription downloads the model if absent. Set `LOCAL_WHISPER_MODEL` in the environment for a different model. Local topic search matches terms and a limited set of synonyms. Clip scores estimate hook quality and completeness.
- Active speaker tracking uses visible mouth movement and face tracking. Check the result for cuts, side profiles, poor lighting and cross-talk. The two-person layout stacks the left and right sides of a landscape source.
- Cloud features need the corresponding credentials in `backend/.env`. With Groq or Gemini configured, jobs may send speech, transcripts or script content to those services. Semantic topic matching, translation and AI headlines need a working model provider. You can write a headline or a translated voiceover manually. Automated stock cutaways use Pexels when configured. You can always add your own B-roll.
- Narrate uses online services for script generation and Edge voices. Local Piper voices provide fallback narration. Artistic effects that place titles behind a person need the optional RVM model in `backend/models/rvm.onnx` or `RVM_MODEL_PATH`.
- For account setup, storage of tokens, schedule approval, provider restrictions and real statistics, see [Publishing and analytics](publishing.md).

## Raw footage and alternatives

Use **Build a story** for 2–30 imported takes. Choose Interview, Tutorial, Product or Montage. Speech analysis uses installed local Whisper and simple role and repeated-take rules. Your creative brief travels with the storyboard for assistants. Check the order, duplicate or mute shots, adjust in/out times, choose entrances and save. A take must stay in the same position while locked. Save an unlock before editing it. Render a 1080 × 1920 master, then select **Use in Auto Edit**. Wide takes are fitted into the vertical frame.

**Edit packs** starts with Sky Portfolio for a new setup. Click a cover to customize the opening title and graphics, or use **Choose video** on a pack to upload and start an edit. With a file already selected, choose **Edit my video** or **Find clips**. With the built-in example, choose **Edit sample**. A saved draft takes priority over the default pack.

With **Review before exporting** enabled, the first cut of 90 seconds or less opens as a rendered MP4. Longer cuts and the other suggested moments can be rendered on demand. Use **Show source** to check the original. In **Edit graphics** the sequence time is in edited seconds. Changing graphics clears the previous proof. Choose **Preview my edit** for an updated render. Titles controls both the title text and pack graphics. Locked layers keep their existing settings across style changes.

The photo sequence takes frames from the selected source ranges. Sky shows five, Evergreen shows three and Crimson shows one. Optional videos can supply replacement frames. Presets exclude local upload references. Comment Pop types the keyword over moving footage. A later highlight is chosen from eligible speech for cuts at least ten seconds long. Use **Highlight position** to keep it clear of the subject. Nested clips, transitions, captions and speech are still worth reviewing before release.

**Compare looks** in review renders up to three seven-second design previews on your cut. These use the current audio, framing and timing. Choose a favorite to apply its titles, captions and grade. Select a full edit pack on the Create screen to also set sound, zooms and framing. **Render preview** checks the complete clip with FFmpeg. Browser playback is an approximation for some motion and masking effects.

Open **Test speech recognition** for a synthetic English, Hindi or Hinglish check, or test up to 12 seconds of a local upload. Compare spoken words and numbers, correct names in the show dictionary and check the transcript before export. Pronunciation and transliteration vary by source. The curated demo uses a separate corrected English transcript. In the speech check you can replay words, enter a reference, compare raw and corrected word counts and download a time-aligned SRT. The corrections apply to that excerpt only. For a lasting correction use the project transcript editor.

### Local voice setup

The optional second voices use the Joe and Pratham Piper models. Check the local MODEL_CARD files for the conditions applicable to your intended use. The Pratham model card lists CC BY-NC-SA 4.0 for its dataset. From the backend folder, run `.\venv\Scripts\python.exe -m app.voice --install-secondary` to set up missing secondary voices. Without the corresponding B model the app discloses the pitch-adjusted A fallback.

### Speaker verification

With permission to use a labelled conversation, run `.\venv\Scripts\python.exe measure_speakers.py video.mp4 labels.json` from the backend folder. Each interval gives source seconds and visible faces in source pixels, ordered x, y, width, height. Split a label when a face moves. Use multiple overlapping intervals for cross-talk.

```json
[{"start":0,"end":2,"speaker":"A","faces":{"A":[60,60,48,48],"B":[290,60,48,48]}}]
```

The report separates wide fallback time, wrong-person time, face visibility and switches per minute. It measures the sampled tracking path. A true audience test also needs real recordings and review of the final render.

[Connect a local editing assistant](assistant-setup.md) to read, save and render a storyboard or generate a separate project variant. External assistant providers may receive information the client reads.

## Team review

Create a seven-day link for a fixed export. Viewers can watch, commenters can leave notes and request changes, and approvers can sign off on the exact media. Copy the link when creating it. The review log shows the assigned role, account sign-ins, feedback, decisions, reassignment and revocation. A changed project export requires fresh approval. Revoking an invitation blocks linked publishing until the owner assigns another approver or explicitly removes the requirement.

- **Account access** — From a trusted terminal in `backend`, run `.\venv\Scripts\python.exe review_accounts.py set reviewer`. Replace `reviewer` with a unique lowercase account name. Enter a private passphrase at the prompt. Give those credentials only to the intended reviewer. Refresh comments, choose **Sign in** for that account under **Access**, then create the invitation. Watching, reading and commenting require the assigned account. Each session lasts an hour and only grants access to one invitation. Repeat `set` to reset the passphrase or use `disable reviewer` to disable access and invalidate sessions. These are local accounts. No outside identity provider is involved.
- **Guest access** — Anyone with the link can watch and read comments. A guest approver also needs a separate approval code. Send it separately. Guest names are unverified. Revocation cannot recall previously downloaded copies.

Loopback links work only on this computer. For a private team, the isolated review service can be started from `backend` using `.\venv\Scripts\python.exe -m uvicorn review_server:app --host 127.0.0.1 --port 8001`. It shares the project storage and exposes only review routes. Put that service behind your own authenticated HTTPS gateway, forward the Review-Key and Review-Session headers, and set `NEXT_PUBLIC_REVIEW_URL` to the gateway origin before starting the frontend. Keep the main API private. Teammates can review asynchronously. Simultaneous editing of the same timeline is unsupported.

## First installation on another PC

Use a current Node LTS, Python 3.11 or 3.12, and FFmpeg with ffprobe, libx264 and libass on PATH. Run from the repository root.

```powershell
python -m venv backend/venv
.\backend\venv\Scripts\python.exe -m pip install -r backend/requirements.txt
.\backend\venv\Scripts\python.exe -m piper.download_voices --download-dir backend/models/voices en_US-lessac-medium hi_IN-priyamvada-medium
npm.cmd --prefix frontend ci
```

Keep provider keys out of source control. Install a Devanagari font such as Nirmala UI or Noto Sans Devanagari for Hindi rendering. The model files, API keys, user projects and temporary test exports are excluded from Git.

## Offline checks

Run these in the backend directory. The publisher tests substitute fake provider responses and temporary storage. No external account is required.

```powershell
.\venv\Scripts\python.exe -B -m unittest test_auto_edit test_director_plus test_title_fx test_pipeline_updates test_bulk_scheduler test_studio_tools test_distribution
```

The frontend production check is `npm.cmd --prefix frontend run build`. The separate `preview:app` service is only for local editing tests. It uses isolated storage and has no social publishing endpoints or background workers.

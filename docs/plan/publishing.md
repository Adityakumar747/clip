# Publishing and analytics

## Start the local studio

Use a trusted computer. ClipStudio encrypts new account credentials in `backend/storage/studio.db`. The default key is stored alongside it in `backend/storage/provider.key`. A copy of the whole storage directory still grants access. For a separate key, set `STUDIO_CREDENTIAL_KEY` to a Fernet key before connecting accounts and keep it stable. Reconnect older accounts to encrypt legacy plaintext records. Keep storage, keys and client JSON files private and bind the API to loopback. This local API has no user authentication.

Start the server from the repository root in PowerShell with the project's Python virtual environment.

```powershell
Set-Location backend
.\venv\Scripts\python.exe -m pip install -r requirements.txt
.\venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

In a second terminal, run `npm.cmd install` and `npm.cmd run dev` from `frontend`. Open [ClipStudio](http://localhost:3000) and choose **Publish**. The browser can close once a schedule is approved. Keep the computer awake and online with either the backend or the optional standalone publisher running.

## Connect accounts

- **YouTube** — Enable YouTube Data API v3 in Google Cloud. Configure the OAuth consent screen, include your test account if needed, and save a Desktop app OAuth client file as `backend/client_secret.json`. Select **Connect YouTube** and finish Google sign-in on the server computer within three minutes. The callback uses localhost port 8088. Grant upload and read access. Verify the returned channel name. The [YouTube upload documentation](https://developers.google.com/youtube/v3/docs/videos/insert) explains restrictions that can force uploads from unaudited API projects to private visibility.
- **Instagram** — Under **Connect Instagram**, enter the professional account's numeric Instagram user ID and a Page access token for the linked Facebook Page. Use a Meta app with approved access including `instagram_basic`, `instagram_content_publish` and `pages_read_engagement`. The studio checks the account name before saving it. Use a public MP4 or MOV Reel that meets [Meta's publishing requirements](https://developers.facebook.com/documentation/instagram-platform/content-publishing). Uploads use the resumable local file flow. Reconnect if the token expires.

## Approve and run

1. Send finished clips from the editor, choose **Review in Publisher** for narrated videos, or import videos or a ZIP. Check the local preview and title.
2. Select up to 100 clips in posting order. Choose the destination, visibility and schedule. Daily slots follow the browser time zone. Custom intervals use elapsed hours. The queue stores UTC and displays local times.
3. Select **Review and schedule** and confirm. Automation starts paused. **Enable uploads** permits previously approved uploads that meet the selected channel policy. Posts more than 15 minutes late stay on hold for rescheduling or manual confirmation. This setting survives restarts. Legacy drafts cannot auto-post. **Upload now** requires separate confirmation and works while paused.
4. Set `DISABLE_PUBLISHING=true` to block automatic and manual uploads on this server. The server checks the queue every 15 seconds between batches. Uploads and platform processing take time. Pausing prevents new claims while uploads in progress finish. Remove a pending post before changing the video or account. A changed file, title or connection invalidates approval.

The queue checks approved media hashes as well as library entries for duplicate posts to the same channel. At scheduling and just before upload, assigned review requirements apply to project items and byte-identical copies reimported into the same workspace. A changed project export needs a fresh approval. An independently transcoded file cannot be identified by its original hash. If an upload result is uncertain, check the platform directly before considering another import. No automatic retries occur after a lost response. An interrupted upload is flagged after two hours. A published entry means the provider returned a media ID. The provider controls final processing and availability.
## Optional standalone publisher

On the same trusted machine, open Publisher first and configure the account and schedule. From `backend`, run `.\venv\Scripts\python.exe publish_worker.py --run` to check the existing queue every 15 seconds without an HTTP server. Ctrl+C stops the worker. Use the same Python environment, working directory, storage and credentials as the editor. Keep SQLite on local disk. The worker handles uploads only. Inbox and analytics refresh still use the regular server.

The worker respects the saved automation switch. It never enables uploads or approves a draft. **A previously enabled queue can publish immediately.** Pause automation in Publisher before setup if needed. This also pauses a running standalone worker. Disabling publishing for an individual editor process does not stop a separate process. Set `DISABLE_PUBLISHING=true` in the worker environment and restart it to prevent it from starting. Check its separate heartbeat in Publisher. After a restart, posts over 15 minutes late remain on hold.

- **Windows** — Run `.\register-publisher.ps1` to preview the task. Add `-Install` to register it for the next sign-in under your own account. It requires that user to remain signed in. Stop and remove **ClipStudio Publisher** in Task Scheduler to uninstall.
- **Always-on Linux host** — The example `backend/clipstudio-publisher.service` starts at boot when explicitly installed and enabled. Adjust the user, working directory and virtual environment to the local ClipStudio installation. Use the same private storage as the editor. Install the unit under `/etc/systemd/system/` and use `sudo systemctl daemon-reload` followed by `sudo systemctl enable --now clipstudio-publisher.service`. Use `sudo systemctl disable --now clipstudio-publisher.service` to stop and disable it.


## Channel inbox and recovery

Use **Publish → YouTube inbox** to subscribe to a public channel ID you manage. The worker reads recent public [YouTube feed entries](https://developers.google.com/youtube/data/guides/push_notifications) approximately every 30 minutes while the regular backend runs. The first refresh includes recent entries. Dismissed IDs stay hidden. Choose **Find clips** to send an eligible source through the standard link import and review workflow. No item publishes on arrival. Feed access, video availability and provider terms still apply.

Weekly rules include a time zone, weekdays, posting hours, daily limit, minimum gap and visibility. Check the proposed slots, destination and post text before approving. Watch the worker heartbeat and missed-post count after a restart. Recover missed posts using the channel planner. No managed always-on worker is included.

## Read results

**Analytics** shows actual local library counts, confirmed uploads and personal hook ratings. Choose **Refresh statistics** to query the connected accounts. [YouTube video statistics](https://developers.google.com/youtube/v3/docs/videos/list) include available views, likes and comments. Instagram contributes available likes and comments. Missing figures display a dash. Failed refreshes preserve the last successful snapshot and timestamp. Totals only cover posts made through this queue.

Enable optional snapshots to sample eligible posts around 24 hours and seven days. A late check cannot reconstruct an earlier reading. For a YouTube audience curve, enable the YouTube Analytics API in Google Cloud, choose **Connect retention reports** on the channel and explicitly authorize the [read-only Analytics scope](https://developers.google.com/youtube/analytics/reference/reports/query). In Analytics, select **Check YouTube retention** for an eligible published video. The [watch ratio](https://developers.google.com/youtube/analytics/metrics#Audience_Retention_Metrics) may exceed 100% when segments are watched again. Missing data stays unknown.

Run `.\venv\Scripts\python.exe -B -m unittest test_bulk_scheduler` from `backend` for isolated tests with simulated provider responses. No account or live publication is needed.

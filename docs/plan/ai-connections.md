# AI Connections

Run the full app from the repository with `python run_studio.py --no-publish` for an editing-only session. Open **AI Connections** in the top navigation on the same computer as the server.

## Vision models

1. Select Groq, Claude, OpenAI or Gemini. Paste a provider API key into the password field. Leave it blank to keep the configured key.
2. Choose a vision model or select **Custom model ID** for an image-capable model served by that provider. Model availability depends on your account.
3. Use **Test connection** to send a small synthetic color image and verify the response. The provider may bill the request. Testing alone leaves the saved settings unchanged.
4. Select **Save settings**. Return to **Create**, select a video, enable **AI Creative Director**, turn off **Local only** and choose the provider in **Vision analysis** for that job.
5. Review the resulting scenes. See [Creative Director](creative-director.md) for details on frame sampling, transcript excerpts and fallback behavior.

**Configured** means a model and key are available. **Verified** means this server session tested that exact pair. Neither status guarantees future quota or availability. A changed key or model requires a new test.

Dashboard credentials apply only to vision. Transcription, stock search and story editing use their existing settings. Saved workspace overrides take priority over environment defaults. **Remove settings** removes the override and restores any configured server default. Removing a local override does not revoke a key at its provider.

Keys are encrypted in the backend storage directory under private-connections. The existing credential store uses STUDIO_CREDENTIAL_KEY or a local provider.key. Keep that key separate from backups and protect the workspace. Anyone who controls both the encrypted files and their key can recover credentials. Settings apply to the entire local workspace. The dashboard is limited to loopback requests and should not be exposed through a remote proxy or as a multi-user service.

## Editing assistants

Choose **Editing assistants**, select the client and copy its setup. Merge the snippet into the client config without overwriting unrelated entries. Restart or reload the client and approve the connection there.

- **Read only** permits inspection. Start by asking the assistant to list ClipStudio templates.
- **Allow editing** enables actions that create or change timelines and render videos. Use this version of the snippet when you want edits.
- **Check local bridge** runs MCP initialization and tool discovery in both modes. It cannot detect whether a separate client is installed or authorized.

An assistant uses its own account. Its MCP access does not require a vision API key. The bridge starts local-only projects. Tool outputs such as transcripts or requested frames can still be sent to your assistant's provider by its client. See [client-specific setup and example edits](assistant-setup.md).

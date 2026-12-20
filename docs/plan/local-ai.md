# Optional local story model

For a key-free edit, select local-only processing. With both local model fields blank, story cleanup and clip selection use transcript rules. Local speech recognition still requires installed Whisper weights. Local B-roll uses the existing catalog. Stock downloads and social publishing are separate network features.

To add local reasoning, start an OpenAI-compatible chat server on this computer with a locally installed instruction model. Set these values in backend/.env and restart the backend.

    LOCAL_LLM_BASE_URL=http://127.0.0.1:11434/v1
    LOCAL_LLM_MODEL=replace-with-your-loaded-model-id
    LOCAL_LLM_API_KEY=

Use the port of the local server. The key is optional. Only 127.0.0.1, localhost (resolved to IPv4 loopback) and [::1] are allowed. Proxy settings and redirects are disabled. Choose a trusted local model that does not relay requests to the cloud. Local-only mode allows this explicitly configured service to see transcript text, even when cloud keys are present. To disable it, clear both local fields and restart.

The server receives JSON instructions at /v1/chat/completions. For discovery it can rerank up to 16 local suggestions by opening and ending, without changing timestamps. For automatic story cuts it selects transcript line IDs for hook, payoff and redundant speech. Keep local-only enabled for predictable routing. In normal mode the local model also activates for these steps if both cloud keys are absent. Malformed replies, unavailable servers and invalid endpoints fall back to transcript rules. Review the result before export, especially names, numbers and qualifications.

From backend, run python -m unittest test_local_llm to exercise a temporary loopback test server without installing a model.

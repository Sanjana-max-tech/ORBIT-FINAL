# Live Ollama integration tests

The live tests call the configured local model and do not mock model responses.
Run them from `backend`:

```powershell
& .\.venv\Scripts\python.exe -m pytest -m ollama -v
```

The tests verify the configured model, a Pydantic JSON-schema response, and the
project intake API. API persistence, clarification answers, audit events, and AI
execution traces use an in-memory SQLite database. The configured MySQL database
is not used or modified.

If Ollama is unavailable, the live tests report an environmental skip. If the
configured model is missing, the skip message includes the `ollama pull` command;
the test does not download a model. A local generation timeout or invalid model
response remains a visible test failure. `OLLAMA_TIMEOUT`, `OLLAMA_MAX_RETRIES`,
and `OLLAMA_NUM_PREDICT` can be set through the backend environment file.

Run normal tests without Ollama using:

```powershell
& .\.venv\Scripts\python.exe -m pytest -m "not ollama" -v
```

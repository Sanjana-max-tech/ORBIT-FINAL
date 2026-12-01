# Gemini and Ollama integration

The current implementation supports LOCAL, GEMINI, and local-first HYBRID modes across existing analysis, specification, architecture, and LLM planning workflows. Cloud processing requires explicit global authorization. Administrator settings are persisted by migration `0014_ai_configuration`. Human approvals remain mandatory.

The original Gemini transport is reused with the installed google-genai 3.3.0 SDK. Structured requests use `response_json_schema` and retain Pydantic output validation. The prior Gemini-first hybrid sequence has been replaced by validated Ollama generation followed by advisory Gemini review.

Current documentation is maintained at these project-level paths.

- [Provider architecture](../../documentation/AI_PROVIDER_ARCHITECTURE.md)
- [Gemini configuration and SDK handling](../../documentation/GEMINI_INTEGRATION.md)
- [Hybrid workflow and fallback policy](../../documentation/HYBRID_AI_WORKFLOW.md)
- [Security and privacy](../../documentation/AI_SECURITY_AND_PRIVACY.md)
- [Verification commands, results and limitations](../../documentation/AI_INTEGRATION_TEST_RESULTS.md)

Verification uses mocked providers and in-process SDK transports. Live Gemini and Ollama inference remain pending explicit authorization.

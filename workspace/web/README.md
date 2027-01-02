# LightTrace frontend

The root launcher builds missing frontend files automatically. It requires Node.js and pnpm for the build and installs missing dependencies with `pnpm install --frozen-lockfile`. Run `pnpm build` in workspace/web after changing frontend sources. For development, run `pnpm dev` while FastAPI is running on port 2575.

Start from the repository root with `python main.py`, then visit http://127.0.0.1:2575/.

FastAPI serves brand assets directly from `assets` at `/assets`. Vite writes only the entry page and compiled JavaScript and CSS to `dist`. The compiled files are served at `/bundles`.

Public settings and initialization state are persisted in data/lighttrace.db. API keys are stored in the OS credential vault for a specific provider, protocol and API host. Re-enter keys saved before endpoint binding was introduced. Switching back to a previously configured endpoint restores its key status.

Sync loads and classifies the provider catalog. New models start unchecked. Select all applies to the visible results, and the picker shows the total selection and any hidden selections. Adding chat or embedding models sends one live request per model. Image model IDs are checked against the catalog. Verify rechecks saved chat and embedding models.

Replacing a key preselects previously saved models that are still listed. The server holds the candidate for up to 15 minutes and commits it with the verified selection. Closing the dialog before saving keeps the previous configuration.

After setup, use Settings to manage providers and default models. If the default assistant becomes unavailable, the workspace opens Settings to repair it.

OpenAI-compatible, Anthropic and Gemini protocols are supported. Custom endpoints use OpenAI-compatible requests. The frontend API boundary is src/services/api.ts; provider transport lives in public/llm/client.py.

Scientific agent workspaces are not implemented yet.

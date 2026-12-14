# Docs

Always run backend commands from `backend/` so `.env`, `app`, and `alembic.ini` resolve.

There are **two layers**:

1. **Workflow** — seven named steps, cards, versions, voice, music, final film ([08](08-workflow.md)). Start here if you want to make a short. What each code change added: [11](11-updates.md).
2. **Services** — which LLM/image/video/TTS engine is called ([02](02-modes-and-slots.md)–[04](04-cloud-providers.md)).

| # | Guide | Contents |
|---|-------|----------|
| 1 | [Quickstart](01-quickstart.md) | Install, anime-GenAI-studio, mocks, pytest |
| 2 | [Modes and slots](02-modes-and-slots.md) | local / cloud / hybrid engine defaults |
| 3 | [Local engines](03-local-engines.md) | LM Studio, vLLM, Omni, SGLang, Strata, Comfy |
| 4 | [Cloud providers](04-cloud-providers.md) | OpenRouter, reAPI, Google AI Studio, Seedance, GPT Image 2, Grok |
| 5 | [MCP](05-mcp.md) | OpenCode / tool server |
| 6 | [HTTP API](06-api.md) | `/api/projects`, `/api/media`, `/health`, `/generate` |
| 7 | [Troubleshooting](07-troubleshooting.md) | Keys, ports, empty DB, RustFS, UI proxy |
| 8 | [Workflow](08-workflow.md) | Seven steps, cards, versions, voice, music, final film, storage |
| 9 | [Continuous workflow](09-continuous-workflow.md) | Redis, BullMQ worker, daily loop |
| 10 | [Database](10-database.md) | `DB_*`, Alembic, DBeaver, new migrations |
| 11 | [Code updates](11-updates.md) | What each recent code change added |

Env: [`backend/.env.example`](../backend/.env.example)  
UI: [`frontend/README.md`](../frontend/README.md)  
Root: [`readme.md`](../readme.md)

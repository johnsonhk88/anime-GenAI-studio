# anime-GenAI-studio (frontend)

Vite + **React 19** + **Tailwind CSS** + **shadcn/ui** (Radix) studio for the workflow API.

Layout: project rail · preview stage + filmstrip · inspector (shot jobs + Director).

## Stack

| Piece | Where |
|-------|--------|
| Vite 6, React 19 | `package.json` |
| Tailwind v4 (`@tailwindcss/vite`) | `src/styles.css` `@theme` tokens |
| shadcn-style primitives | `src/components/ui/` |
| Studio | `src/components/studio/` |
| Alias `@/` | `jsconfig.json` + `vite.config.js` |

Tokens (grading bay, not neon): `--color-stage`, `--color-tungsten`, `--color-scope`, `--color-print`.

## Run

Backend on http://127.0.0.1:8000 with Postgres `DB_*` ([docs/01-quickstart.md](../docs/01-quickstart.md), [docs/10-database.md](../docs/10-database.md)).

```bash
cd frontend
npm install
npm run dev
```

http://localhost:5173 — proxy `/api` and `/health` → API.

## Use

1. **New project**
2. Brief in **Director** (or drop a still on the stage)
3. Filmstrip → **Generate still** / **Generate clip**
4. **Regen VO** / **Regen BGM** / **Mix**
5. Pipeline: brief → bible → still → clip → vo → bgm → mix

Uploads: `POST /api/projects/{id}/assets`. Preview: `/api/media/...`.

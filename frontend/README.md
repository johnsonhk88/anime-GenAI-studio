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
2. Walk the steps: Story, Characters and places, Shot image, Shot video, Voice, Music, Final film
3. Each step has its own chat, its own preview, and the action for that step
4. Uploads go to the object store and can be previewed from the rail

Uploads: `POST /api/projects/{id}/assets`. Preview: `/api/media/...`.

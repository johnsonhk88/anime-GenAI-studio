# Database (Postgres + Alembic)

The API does **not** use `DATABASE_URL`. Connection is built from discrete vars. Schema changes are versioned with **Alembic**. Pytest uses a temp SQLite file and never touches this Postgres.

Always run backend commands from `backend/` so `.env` and `alembic.ini` resolve.

## 1. Start Postgres

From the **repo root**:

```bash
docker compose up -d postgres
docker compose ps
```

Compose creates database `anime_workflow`, user `anime`, password `anime`, port `5432`.

## 2. Configure `.env`

```env
DB_HOST=localhost
DB_PORT=5432
DB_NAME=anime_workflow
DB_USER=anime
DB_PASSWORD=anime
DB_SCHEMA=public
```

| Var | Meaning |
|-----|---------|
| `DB_HOST` | Hostname (`localhost` for compose on the same machine) |
| `DB_PORT` | `5432` |
| `DB_NAME` | Database name |
| `DB_USER` / `DB_PASSWORD` | Role |
| `DB_SCHEMA` | Postgres schema (DBeaver folder). Default `public` |

There is no `DATABASE_URL`. SQLAlchemy URL is built internally.

`DB_ENGINE=sqlite` is **test-only**. Do not set it in `.env`.

## 3. Apply migrations (schema version)

```bash
cd backend
source .venv/bin/activate
alembic current
alembic upgrade head
alembic current
```

First run: `current` is empty, `upgrade head` applies `20261126_0001` (initial workflow tables).

Uvicorn also runs `alembic upgrade head` on Postgres boot (`init_db`). SQLite tests still use `create_all`.

## 4. Confirm in DBeaver

1. Connect to `localhost:5432`, database `anime_workflow`, user `anime`
2. Open schema **`DB_SCHEMA`** (usually `public`)
3. You should see `projects`, `conversations`, `messages`, `characters`, `scenes`, `props`, `storyboards`, `panels`, `vo_lines`, `vo_takes`, `music_cues`, `prompt_versions`, `jobs`, `assets`, `media_versions`, and `alembic_version`. Head is `20261214_0006`. `media_versions` is one row per generated picture or clip. `assets.step` is which studio page an upload belongs to. `projects.music_profile` and `projects.music_model` pin the music engine.

Empty `public` usually means uvicorn never started against this Postgres, or you are looking at a different database than `DB_NAME`.

Old SQLite file `backend/data/workflow.db` is **not** copied. Start fresh in Postgres or dump/load yourself.

## 5. New migration after a model change

1. Edit `backend/app/db/models.py`
2. Generate:

```bash
cd backend
source .venv/bin/activate
alembic revision --autogenerate -m "add_assets_checksum"
```

3. Open `backend/alembic/versions/*.py` and **read the ops**. Autogenerate is a draft.
4. Apply:

```bash
alembic upgrade head
```

5. Restart uvicorn if it is already running.

## 6. Rollback

```bash
alembic downgrade -1          # previous revision
alembic history               # list
alembic downgrade 20261126_0001
```

Do not downgrade production unless you know the data loss.

## 7. Pytest

```bash
cd backend
pytest tests/ -v
```

`tests/conftest.py` sets `DB_ENGINE=sqlite` and a temp `DB_NAME` file. No Docker, no Alembic, no `.env` Postgres.

## 8. Troubleshooting

| Symptom | Cause | Fix |
|---------|--------|-----|
| DBeaver `public` empty | API still on leftover SQLite, or never booted | Set `DB_*`, restart uvicorn, `alembic current` |
| `connection refused` | Postgres down | `docker compose up -d postgres` |
| `password authentication failed` | `.env` ≠ compose | Match `anime` / `anime` / `anime_workflow` |
| Tables in another schema | `DB_SCHEMA` not `public` | Open that schema in DBeaver |
| `alembic: command not found` | venv / cwd | `cd backend && source .venv/bin/activate` |
| Port `5432` already used | another Postgres | Change compose host port **or** `DB_PORT` |

More: [07-troubleshooting.md](07-troubleshooting.md).

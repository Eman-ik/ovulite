# Ovulite: deployment and operations

| | |
|---|---|
| **Status** | Current. How Ovulite is packaged and run outside the development computer, what each setting does, and what is missing before it can serve real users. Development setup is in [RUNNING.md](RUNNING.md). |
| **Version** | 1.21, 20 December 2026 (checked against the compose files: the summary, the gaps of §4 and the daily backups brought up to date). 1.20, 2 December 2026 |
| **Checked by** | Reading the compose files, Dockerfiles, `deploy/Caddyfile` and the code. The demo stack (`docker-compose.demo.yml`) has run on this laptop since 17 November, and its backup and restore were tested on 19 November; the production overlay was run whole on this laptop on 25 November, with no public server (DEC-153, DEC-158); the development compose file has not been run here. |
| **Changes** | Follow [Changing the documentation](README.md#changing-the-documentation). |

**In one line: Ovulite is packaged for production and runs as the demo, but no public server has been chosen.** The
production overlay serves the built screens over HTTPS, migrates after a backup and backs up daily. Section 4 lists what is
still to do on a real server.

---

## 1. What exists

| File | What it does |
|---|---|
| `docker-compose.yml` | Three services: `db` (PostgreSQL 15, bound to 127.0.0.1), `backend` (port 8000), `frontend` (port 5174). Named volumes `pgdata` and `uploads` |
| `docker-compose.prod.yml` | An overlay: `ENVIRONMENT=production`, the organization's clock (`TZ`), a backend that does not reload, the built frontend, a backup before each upgrade and every day, and Caddy on ports 80 and 443 for HTTPS. Its own comment warns that the plain ports stay open unless removed |
| `docker-compose.literature.yml` | Adds Ollama 0.11.10 with the `qwen2.5:1.5b` model for the literature assistant |
| `docker-compose.demo.yml` | The demo stack (DEC-107): PostgreSQL 17, the backend in production mode, the built frontend behind nginx, Ollama; run with `scripts/demo.ps1` ([RUNNING.md](RUNNING.md) §6) |
| `backend/Dockerfile.demo`, `backend/requirements-demo.txt` | Python 3.14 and the packages pinned to the development venv, so the saved models load as they do there; migrations on start; no `--reload` |
| `frontend/Dockerfile.demo`, `frontend/nginx.demo.conf` | The production build, served on 5174, every route falling back to `index.html` |
| `deploy/Caddyfile` | TLS 1.2 and 1.3 only, HSTS for a year, plain HTTP redirected (SEC-9; checked 22 November with `.work/p5c_tls.sh`). Sends `API_DOMAIN` to the backend and `APP_DOMAIN` to the frontend, with automatic certificates |
| `backend/Dockerfile` | Python 3.11; copies `app/`, `resources/`, `config/` and `alembic/`; migrates the database (`alembic upgrade head`) and starts Uvicorn with `--reload`, which the production overlay leaves out |
| `frontend/Dockerfile` | Node 20; starts the Vite development server (development only: the overlay and the demo use `Dockerfile.demo`) |
| `Jenkinsfile` | Starts the application and runs Selenium tests from another repository. Left alone (DEC-63) |
| `.github/workflows/test.yml` | CI. Runs on GitHub since 10 November 2026 ([STATUS.md](STATUS.md) MAINT-7) |

## 2. Settings

Set in `.env` (root, for Docker) or `backend/.env`; the examples are `.env.example`, `backend/.env.example` and
`frontend/.env.example`. Never commit a real `.env`. The application lists every configurable value with its value in use (Settings, `GET /admin/configuration`) and records a change the first time it starts with it (SRS MAINT-8, Appendix F).

| Setting | Meaning | Rule |
|---|---|---|
| `DATABASE_URL` | The PostgreSQL address | Required; the backend refuses to start without it (REL-11) |
| `ENVIRONMENT` | `development`, `test` or `production` | Required |
| `TZ` | The server's clock: the backend's "today" for every date rule (no transfer, check or calving in the future) | Required in production: set it to the organization's zone (`TZ=Asia/Karachi`). The API refuses to start without it, and at UTC unless `OVULITE_ALLOW_UTC=true` (DEC-186): a container left in UTC refused a transfer dated today between midnight and 5 a.m. in Pakistan. The demo stack passes the laptop's offset (`scripts/demo.ps1`) |
| `SECRET_KEY` | Signs the tokens | Production refuses a missing, published or short (under 32 characters) key |
| `OVULITE_INITIAL_ADMIN_PASSWORD` | The first administrator's password in production | 12 characters or more; without it no administrator is created |
| `OVULITE_ENABLE_DEMO_GOOGLE` | The password-less demonstration sign-in | Never in production; off unless `true` |
| `OVULITE_PUBLIC_SIGNUP` | Whether outsiders may make accounts and viewers sign in (DEC-150) | Leave unset: closed. `true` opens sign-up, its approval queue and the viewer's page |
| `OVULITE_SMTP_HOST`, `OVULITE_SMTP_FROM`, `OVULITE_APP_URL` (and `_PORT` 587, `_USER`, `_PASSWORD`) | Email for a password-reset link and a sign-up's confirmation (FR1.10, FR1.24) | Set all three, or leave all unset and nothing is sent or offered. TLS always; keep the password only in the server's `.env` |
| `BACKUP_KEEP` | Daily backups kept (REL-13) | 14 unless set |
| `OVULITE_CORS_ORIGINS` | The address the frontend is opened from, comma-separated (DEC-153) | The overlay sets it to `https://${APP_DOMAIN}`; a production server that names it allows nothing else |
| `OVULITE_LOCKOUT_MINUTES` | How long an account stays locked after five failed sign-ins (SRS FR1.6) | 15 by default; an administrator can unlock sooner |
| `GOOGLE_CLIENT_ID`, `VITE_GOOGLE_CLIENT_ID` | Google sign-in, backend and frontend | Optional; the button appears only when set |
| `VITE_API_URL` | Where the frontend finds the backend | — |
| `ACCESS_TOKEN_EXPIRE_MINUTES`, `REFRESH_TOKEN_EXPIRE_DAYS`, `ALGORITHM` | Token lifetimes and signing | Defaults 30 minutes, 7 days, HS256. An access token never outlives the idle window; `REFRESH_TOKEN_EXPIRE_DAYS` is now the longest a session may last, however active. `ALGORITHM` accepts only HS256, HS384 or HS512; anything else stops the server at start (DEC-89) |
| `OVULITE_IDLE_TIMEOUT_MINUTES` | Minutes without activity before a session ends (SRS FR1.7) | 30 by default (DEC-91); the browser warns 2 minutes before. A refresh token lives this long plus 5 minutes |
| `OVULITE_SIGN_IN_ATTEMPTS_PER_MINUTE` | Failed sign-ins allowed per address and per username in a minute (FR1.22) | 10 by default (DEC-91) |
| `OVULITE_UPLOADS_DIR` | Where graded and uploaded embryo images are kept (SRS FR6.9) | `/app/uploads`, the uploads volume, in both compose files; unset, `uploads/` at the repository's root (development) |
| `OVULITE_PREDICTION_MODEL` | The pregnancy model version served (SRS FR5.3, Appendix F): a folder's name in `ml/artifacts/`, such as `v20261018_023917` | Unset, the model registry's serving version is served (FR5.23): a folder added later is a candidate until an administrator approves and serves it on Model performance. Set, it pins the version and the registry serves nothing else. A name not installed answers "no trained model is installed" |
| `OVULITE_GRADER_LOW_CONFIDENCE` | The embryo grader's low-confidence line (SRS FR6.4), above 0.5 and at most 1 | Unset, the grader's own 0.60 from its test; another line hides the test's figure, which was measured at 0.60 only |
| `OVULITE_QC_BASELINE_FROM`, `OVULITE_QC_BASELINE_TO` | Quality control's baseline period (SRS FR8.15), months written YYYY-MM | Unset, every month on record. A value that is not a month stops the run, which says so |
| `OVULITE_QC_SEASONS` | The known seasons (SRS FR8.15), such as `hot:5-9;cold:12-2` | Unset, none. A known season is compared with its own baseline once that holds it in two different years |
| `OVULITE_EMBRYO_STORAGE_YEARS` | How long a client's frozen embryo is kept when its order names no period (SRS FR3.18, Appendix F) | 2 by default (proposed, from the order sheets) |
| `LITERATURE_OLLAMA_URL` (or `LITERATURE_MODEL_URL`), `LITERATURE_GENERATION_MODEL`, `LITERATURE_EMBEDDING_MODEL` | The literature assistant's local model (RUNNING §7) | Set by `docker-compose.literature.yml` and the demo; unset, an answer shows the retrieved passages only |
| `OVULITE_TRUSTED_PROXIES` | Comma-separated addresses whose `X-Forwarded-For` is believed | Set it to Caddy's address on the Docker network, or every client counts as the proxy's address; leave it empty when nothing sits in front of the backend |
| `RATE_LIMIT_PER_MINUTE` | Requests per minute on `/predict`, `/grade`, `/analytics`, `/qc` | — |
| `DB_POOL_SIZE`, `DB_MAX_OVERFLOW`, `DB_POOL_RECYCLE`, `SQLALCHEMY_ECHO` | Database connections | — |
| `LOG_LEVEL` | Logging detail; logs are JSON with a request id | — |
| `LITERATURE_*` | The literature assistant's model service and models; `LITERATURE_GENERATION_TIMEOUT_SECONDS` (120) stops generation and shows the passages (FR9.17). Run `scripts/seed_literature.py` once in every deployment that offers the assistant (FR9.10) | Optional |
| `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_DB`, `POSTGRES_HOST_PORT` | The Docker database | Change the passwords |
| `API_DOMAIN`, `APP_DOMAIN` | Caddy's domains | Defaults are for local testing |

## 3. Running it as it stands

```bash
cp .env.example .env            # then set real passwords and a SECRET_KEY of 32+ characters
docker compose -f docker-compose.yml -f docker-compose.prod.yml up --build -d
# the backend migrates the database to its code when it starts (both images, Phase 4f)
```

Health checks: `/health`, `/health/db`, `/health/ml` (503 when no model is installed), `/health/readiness` and
`/metrics`.

## 4. Before real users

| Gap | Why it matters | Fix |
|---|---|---|
| **The servers: done** (DEC-153). The overlay runs Uvicorn without reload, one worker, and serves the built frontend from nginx | — | More than one worker needs a shared store for the rate limits (below) |
| **Source code is still mounted into the backend container** (`./backend`, `./ml`, `./docs`); the frontend's is not | The running backend is whatever is on the server's disk, not a fixed image | Copy everything the image needs, `ml/` included, into it |
| **Models are copied in, not shipped.** `ml/artifacts/` is not in git and not in the image | Without them predictions and grading answer 503 | Copy them as §6 says; ship them in a release when PLAN 6.1 decides |
| **Backups stay on the server** (DEC-153). The overlay backs up before each upgrade and daily, with the images, keeping 14 (§5) | A lost server loses them too | Copy the `backups` volume to another machine each day |
| **Uploaded images missed their volume** (fixed 21 November, Phase 2 step 28). The grading code put uploads under the project root, which in the container is `/`, while the volume is mounted at `/app/uploads` | Images were lost when the container was recreated | Done: `OVULITE_UPLOADS_DIR` is `/app/uploads` in `docker-compose.yml` and `docker-compose.demo.yml` |
| **Migrations run on start** (since Phase 4f in the development image, before it in the demo's) | A failed migration stops the backend, which is safer than serving an old schema | Back up first, as §5 says |
| **Plain ports stay open** next to Caddy | Bypasses HTTPS | Remove the `ports:` entries, as the overlay's comment says |
| **CORS: done** (DEC-153). `OVULITE_CORS_ORIGINS` names the frontend's own address | — | Set `APP_DOMAIN`; the overlay does the rest |
| **The rate limiter lives in each process** | With several workers each keeps its own count | A shared store, if more than one worker runs |
| **Script rule: done** (DEC-153). The overlay serves the built bundle, and scripts come only from the site itself (`deploy/Caddyfile`) | — | Keep the demo's and the browser checks' rule the same (`test_quality_left.py`) |
| **The sign-in cookie needs the app and the API on one site** | The refresh cookie is SameSite=Strict, so `app.example.org` and `api.example.org` work, unrelated domains do not; it is Secure in production, so HTTPS only | Keep both under one registrable domain; set `OVULITE_TRUSTED_PROXIES` to Caddy's address |

## 5. Operations, once deployed

| Task | How | Requirement |
|---|---|---|
| Backup | The overlay's `backup-daily` and `backup-before-upgrade` (`deploy/backup.sh`): a dump, its SHA-256 and the images, in the `backups` volume. Copy it off the server each day; at most 24 hours lost | REL-6, REL-13, REL-14 |
| Restore | `pg_restore -d <new database> --no-owner <file>.dump`, then point `DATABASE_URL` at it and unpack `<file>.dump.images.tar.gz` into the uploads volume. Each term run `scripts/restore_test.py --dump <file> --user <user> --source <database>`: it restores into a database of its own, compares every table and times it (25 November: 1.6 s) | REL-13 |
| Monitoring | `/health/readiness` for uptime; JSON logs with request ids | REL-3 |
| Reference workload | One organization; up to 30 staff and 100 viewers at once (proposed). Measured on this laptop on 21 November: PER-1 to PER-4 met with room to spare (STATUS §3); measure again on the server (`scripts/measure_performance.py`) | PER-8 |
| Updates | Back up, deploy the new image, migrate, check health | — |
| Secrets | Only in the server's `.env`; rotate `SECRET_KEY` if exposed (every session then ends) | SEC |

## 6. How the trained models reach a deployment

The models are not in git or in an image (they are large, and a model is installed only on the owner's approval). They are files, copied to the server and mounted into the backend read-only, as `docker-compose.demo.yml` mounts `./ml` (SRS PORT-1).

| Model | Folder | What the backend checks | Choosing it |
|---|---|---|---|
| Pregnancy estimate | `ml/artifacts/<version>/`: `encoder_map.joblib`, `feature_names.json`, `metadata.json`, the model file, `manifest.json` (each file's SHA-256) | Every file against `manifest.json`; `/predict/model-info` says whether they match, how the model was chosen and its file's SHA-256, which each estimate keeps (AIG-5) | `OVULITE_PREDICTION_MODEL=<version>`; unset, the newest complete folder |
| Embryo grader | `ml/artifacts/grading/option_a_v1/`: `model.joblib`, `metadata.json` | The model file's SHA-256 against the one its figures describe; a different file is refused | One folder |
| Literature assistant | Ollama's own volume: `qwen2.5:1.5b`, `nomic-embed-text` | — | Pulled by the `literature-model-init` service on the first start |

To install or replace a model: back up; copy its whole folder (never single files) to the server's `ml/artifacts/`; for the estimate, set `OVULITE_PREDICTION_MODEL` to the approved version; restart the backend; check `/predict/model-info` (or the grader's `/grade/model-info`) says the files match. Quality control needs no file: it is computed from the records.

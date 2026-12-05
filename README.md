# SOUND Music Rights System V4.0

A deployable FastAPI + responsive web application for audio recognition, public YouTube metadata lookup, scan history, and CSV/JSON reporting. The V3.0 HTML prototype is retained as `legacy_v3_reference.html`.

## What works
- Responsive dashboard with Audio Scanner, YouTube Scanner, Scan History, API Settings, Report Center.
- Audio upload to a server-side recognition adapter. ACRCloud is preferred; AudD is fallback when configured.
- ACRCloud signed Identification API request. MusicBrainz metadata enrichment with a meaningful User-Agent and at most one request/second.
- Public YouTube video metadata lookup using YouTube Data API when configured.
- Persistent scan records using SQLite by default; PostgreSQL can be selected with `DATABASE_URL` and `psycopg[binary]` installed.
- CSV and JSON exports.
- API secrets remain server-side in `.env`.

## Important scope / limitations
- Live recognition requires paid/authorized API credentials. No keys are included. Without keys, the API reports missing configuration instead of inventing a match.
- ACRCloud Identification API is a short-sample identification endpoint (docs advise small samples, typically under 15 seconds). This first V4 build sends the uploaded file as a sample and enforces a 5 MB provider request ceiling. It does **not** yet perform a full-length timestamp sweep of arbitrary long files. For that, provision ACRCloud File Scanning with a licensed bucket/container and callback workflow, or AudD Enterprise with accurate offsets, then implement the provider-specific long-file job/callback.
- YouTube Scanner reads public video metadata only. It does not download/extract YouTube audio. Content ID access is restricted to eligible YouTube content partners with Content Manager access; this project deliberately shows it as unavailable unless a real authorized integration is added.
- MusicBrainz is community-maintained metadata, not a copyright ownership registry. Composer, copyright owner, distributor, Content ID manager, and legal status remain “not verified” unless an authorized source provides those fields.
- Recognition is not a legal determination. Similarity or song identification alone does not prove infringement or ownership.

## Run locally (Windows/macOS/Linux)
1. Install Python 3.11+.
2. Copy `.env.example` to `.env` and add credentials from your provider dashboard.
3. Create environment and install dependencies:
   ```bash
   python -m venv .venv
   # Windows: .venv\\Scripts\\activate
   # macOS/Linux: source .venv/bin/activate
   pip install -r requirements.txt
   uvicorn app.main:app --reload
   ```
4. Open http://127.0.0.1:8000 . API docs: http://127.0.0.1:8000/docs

SQLite database `sound_v4.db` is created automatically in the working directory.

## Run with Docker
1. `cp .env.example .env` and edit `.env`.
2. `docker compose up --build -d`
3. Open http://localhost:8000

For PostgreSQL, set a PostgreSQL `DATABASE_URL`, add `psycopg[binary]` to requirements, and configure a database service/credentials. Do not expose `.env` or commit API secrets.

## Provider setup
- ACRCloud: create a project, copy host/access key/access secret, set `ACRCLOUD_HOST`, `ACRCLOUD_ACCESS_KEY`, `ACRCLOUD_ACCESS_SECRET`.
- AudD: set `AUDD_API_TOKEN`. For long-file accurate offsets, obtain an Enterprise plan/endpoint and extend `audd_identify` according to the contract.
- YouTube Data API: set `YOUTUBE_API_KEY`. This is for public video metadata only.
- Content ID: request YouTube partner/Content Manager access separately. This repository does not claim to have Content ID API access.

## API
- `GET /api/health`
- `POST /api/scan/audio` multipart field `file`
- `POST /api/scan/youtube` JSON `{ "url": "https://www.youtube.com/watch?v=..." }`
- `GET /api/history?limit=100`
- `GET /api/history/{id}`
- `GET /api/report.csv`
- `GET /api/report.json`

## Production hardening before public launch
Add authentication/roles, rate limiting, upload malware scanning, object storage, background jobs, retention/deletion controls, HTTPS/reverse proxy, structured audit logs, monitoring, backups, and provider-specific callback signature validation. Restrict CORS and enforce per-user quotas before exposing publicly.

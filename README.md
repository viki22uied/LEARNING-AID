<p align="center">
  <img alt="Python 3.12" src="https://img.shields.io/badge/Python-3.12-3776AB?style=flat&logo=python&logoColor=white" />
  <img alt="FastAPI" src="https://img.shields.io/badge/FastAPI-0.168-009688?style=flat&logo=fastapi&logoColor=white" />
  <img alt="Next.js 15" src="https://img.shields.io/badge/Next.js-15-000000?style=flat&logo=nextdotjs&logoColor=white" />
  <img alt="MIT license" src="https://img.shields.io/badge/License-MIT-green?style=flat" />
  <a href="https://github.com/viki22uied/LEARNING-AID/actions/workflows/ci.yml"><img alt="CI status" src="https://github.com/viki22uied/LEARNING-AID/actions/workflows/ci.yml/badge.svg" /></a>
</p>

<h1 align="center">LEARNING-AID</h1>

LEARNING-AID listens to speech and finds free learning material about the same subject.

Record your voice or upload a recording. The system gives you:

- A transcript with the time of each part
- The key concepts in the transcript
- Related sources with their open licenses

All the models operate on your computer or server. You do not need a paid service.

## How It Works

```
[Speech or text]
       ↓
[Speech to text: Whisper]
       ↓
[Key concepts: spaCy and KeyBERT]
       ↓
[Vector search: FAISS or Qdrant] ← [Harvester ← open sources]
       ↓
[Results in the browser]
```

The search compares the meaning of the text, not only the words.

## Main Parts

| Part | Location | Technology |
|---|---|---|
| Website | Root folder | Next.js, React, TypeScript |
| API | `open-edu-backend/` | FastAPI, SQLAlchemy |
| Database | | PostgreSQL, or SQLite for development |
| Vector search | | Qdrant, or FAISS for development |
| Cache and rate limits | | Redis (optional) |
| Speech to text | | faster-whisper |
| Text vectors | | Sentence Transformers |

## Start with Docker

You must have Docker and Docker Compose. Docker starts the API, PostgreSQL, Redis and Qdrant. It does not start the website.

1. Open the backend folder.
   ```bash
   cd open-edu-backend
   ```
2. Make a random administrator key.
   ```bash
   export ADMIN_API_KEY=$(openssl rand -hex 32)
   ```
3. Start the services.
   ```bash
   docker compose -f docker/docker-compose.yml up --build
   ```
4. Open http://localhost:8000/docs to see the API documents.
5. Do the steps in [Start the Website](#start-the-website).

## Start without Docker

You must have Python 3.12. These steps use SQLite and FAISS, so you do not need a database server.

1. Clone the repository. Then open the backend folder.
   ```bash
   git clone https://github.com/viki22uied/LEARNING-AID.git
   cd LEARNING-AID/open-edu-backend
   ```
2. Make a virtual environment.
   ```bash
   python -m venv venv
   ```
3. Activate the virtual environment.
   ```bash
   source venv/bin/activate    # macOS or Linux
   venv\Scripts\activate       # Windows
   ```
4. Install the packages.
   ```bash
   pip install -r requirements/dev.txt
   ```
5. Copy the example settings.
   ```bash
   cp env.example .env
   ```
6. Set these values in `.env`:
   ```ini
   DATABASE_URL=sqlite:///./open_edu.db
   VECTOR_DB_TYPE=faiss
   REDIS_URL=
   ADMIN_API_KEY=<a random value with 24 characters or more>
   ```
7. Make the database tables.
   ```bash
   alembic upgrade head
   ```
8. Start the API.
   ```bash
   uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
   ```

The first start downloads the models. Thus, it is slower than the subsequent starts.

## Start the Website

You must have Node.js 20 or later, and pnpm. Do these steps in the root folder of the repository.

1. Install the packages.
   ```bash
   pnpm install
   ```
2. Copy the example settings.
   ```bash
   cp env.example .env.local
   ```
3. Start the website.
   ```bash
   pnpm dev
   ```
4. Open http://localhost:3000.

## Add Learning Material

A new database is empty. Start a harvest job to add material.

```bash
curl -X POST http://localhost:8000/api/v1/admin/harvest \
  -H "X-Admin-API-Key: <your key>" \
  -H "Content-Type: application/json" \
  -d '{"source": "wikipedia", "subjects": ["mathematics", "physics"]}'
```

| `source` | Content | License |
|---|---|---|
| `wikipedia` | Articles | CC BY-SA |
| `wikibooks` | Textbooks | CC BY-SA |
| `wikiversity` | Courses | CC BY-SA |
| `openstax` | Textbooks | Creative Commons, different for each book |
| `arxiv` | Papers with a Creative Commons license only | Different for each paper |
| `mit_ocw` | University courses | CC BY-NC-SA |

Each result shows its license and its authors. Read the license before you use the material again. Some licenses do not permit commercial use.

## Settings

Set these values in `open-edu-backend/.env`. The file `env.example` shows all the settings.

| Variable | Function | Default |
|---|---|---|
| `ENVIRONMENT` | `development`, `test` or `production` | `development` |
| `DATABASE_URL` | Address of the database | `postgresql://user:pass@localhost:5432/open_edu_db` |
| `REDIS_URL` | Address of Redis. Keep it empty if you do not use Redis. | `redis://localhost:6379/0` |
| `VECTOR_DB_TYPE` | `qdrant` or `faiss` | `qdrant` |
| `QDRANT_URL` | Address of Qdrant | `http://localhost:6333` |
| `EMBEDDINGS_MODEL` | Model for text vectors | `all-MiniLM-L6-v2` |
| `STT_MODEL` | Model for speech. A larger model is more accurate, but slower. | `whisper-base` |
| `CORS_ORIGINS` | Websites that can use the API | `["http://localhost:3000"]` |
| `ADMIN_API_KEY` | Key for the administrator endpoints. They stay closed without a key. | Empty |
| `LOG_LEVEL` | Quantity of log data | `INFO` |

## API

### REST Endpoints

| Endpoint | Function |
|---|---|
| `POST /api/v1/analyze` | Make a transcript, concepts and sources from an audio file |
| `POST /api/v1/resources/search` | Search the material |
| `GET /api/v1/resources/` | Show a list of the material |
| `GET /api/v1/resources/{resource_id}` | Show one item |
| `GET /health` | Show that the API operates |
| `GET /api/v1/status` | Show the condition of the database, vector search and cache |
| `GET /metrics` | Give data to Prometheus |

This is an example of a search request:

```json
{
  "query": "machine learning algorithms",
  "filters": { "license_types": ["CC-BY-4.0"], "max_results": 5 }
}
```

### Administrator Endpoints

Send the `X-Admin-API-Key` header with each request.

| Endpoint | Function |
|---|---|
| `POST /api/v1/admin/harvest` | Start a harvest job |
| `GET /api/v1/admin/harvest` | Show the harvest jobs |
| `GET /api/v1/admin/stats` | Show system data |
| `POST /api/v1/admin/index/rebuild` | Make the search index again |
| `POST /api/v1/admin/cache/clear` | Remove all data from the cache |

### WebSocket

Connect to `/api/v1/recommendations/stream` to get results during speech.

```javascript
const ws = new WebSocket("ws://localhost:8000/api/v1/recommendations/stream")

ws.onmessage = (event) => console.log(JSON.parse(event.data))
ws.onopen = () => {
  // Search with text
  ws.send(JSON.stringify({ type: "search", data: { query: "neural networks" } }))

  // Send a part of a recording
  ws.send(JSON.stringify({
    type: "audio_chunk",
    data: { audio_data: "<base64 audio>", format: "webm", is_final: false },
  }))
}
```

## Performance

We measured these values on a laptop with an Intel Core i5-1230U processor. The API used SQLite and FAISS.

| Test | Result |
|---|---|
| Connect 120 WebSocket clients at the same time | 57 ms (median) |
| Search with one user | 31 ms (median) |
| Search with 120 users and 3 processes | 50 searches each second, 560 ms (median) |
| Change 10 seconds of speech to text | 1.7 s (median) |
| Search 50,000 vectors | 3 ms (median) |

## Tests

Do the backend tests in `open-edu-backend/`:

```bash
pytest tests/
pytest --cov=app tests/
```

Do the website tests in the root folder:

```bash
pnpm lint
pnpm typecheck
pnpm test
```

To do a load test, set `RATE_LIMIT_PER_MINUTE` to a high value and start the API. Then use this command:

```bash
locust -f tests/load_test.py
```

## Production

Before you start the API in production:

- [ ] Set `ENVIRONMENT=production`.
- [ ] Set `DATABASE_URL`, `REDIS_URL` and `QDRANT_URL` to the production servers.
- [ ] Set a random `ADMIN_API_KEY`.
- [ ] Set `CORS_ORIGINS` to the address of your website.
- [ ] Use a proxy with HTTPS in front of the API and the website.
- [ ] Set `BACKEND_BASE_URL` and `NEXT_PUBLIC_WS_URL` before you build the website.

**To use Docker:**

```bash
docker build -f docker/Dockerfile -t learning-aid .
docker run -p 8000:8000 --env-file .env learning-aid
```

In a container, `localhost` is the container. Use the network names of your servers in `.env`.

**To use Gunicorn on Linux:**

```bash
pip install -r requirements/prod.txt
alembic upgrade head
gunicorn app.main:app -w 4 -k uvicorn.workers.UvicornWorker --bind 0.0.0.0:8000 --timeout 300
```

Use Qdrant when you have more than one process. FAISS keeps a different index in each process.

## Contribute

1. Make a fork and a branch.
2. Install the packages and the commit checks.
   ```bash
   cd open-edu-backend
   pip install -r requirements/dev.txt
   pre-commit install
   ```
3. Make your change. Add a test for each new function.
4. Format and examine the code.
   ```bash
   black app/
   isort app/
   flake8 app/
   ```
5. Open a pull request.

Open an issue first if the change is large.

## License

The code has the [MIT license](LICENSE). The learning material has the license of its source.

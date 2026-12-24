# DevMind AI

DevMind AI is a **rule-based static analyzer for Python files**, with a FastAPI API and a small web UI.
You upload one `.py` file; it is parsed (never executed) and checked against five fixed rules.

**Live demo:** https://devmind-ai-web.onrender.com (the first request can take about a minute while the free API wakes up)

**Planned, not built yet:** LLM-based suggestions and pull request creation. Despite the name, there is currently no LLM, RAG, or GitHub integration in this project.

## What it checks

| Rule | Severity | Finds |
|---|---|---|
| DM001 | high | Calls to `eval(...)` or `builtins.eval(...)` |
| DM002 | medium | Bare `except:` |
| DM003 | low | Functions longer than 50 lines |
| DM004 | low | Trailing whitespace (outside multi-line strings) |
| DM005 | low | Missing newline at the end of the file |

## Architecture

```text
Browser: frontend/ (static HTML + JS, Render static site)
   |
   |  POST /analyze  (multipart .py file)
   v
FastAPI: backend/app/main.py (Render web service)
   |  checks extension, size, encoding, empty file
   v
Analyzer: backend/app/analyzer.py
   |  ast.parse -> runs each check_* rule -> sorts by severity
   v
JSON findings (or a structured error)
```

## API

- `GET /health` returns the service status.
- `POST /analyze` takes a multipart field named `file`.

Errors look like `{"detail": {"code": "...", "message": "..."}}`:

| Status | Code | When |
|---|---|---|
| 415 | `unsupported_file_type` | Not a `.py` file |
| 413 | `file_too_large` | Over 200 KB (200,000 bytes) |
| 400 | `not_utf8` | Not UTF-8 text |
| 400 | `empty_file` | Empty or only whitespace |
| 422 | `parse_error` | Not parseable as Python; includes `filename`, `line` (may be null) and `reason` |

A request with no file gets FastAPI's standard 422 validation error.

## Run locally

Requires Python 3.10 or newer (Render is configured for 3.12). Backend:

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-dev.txt
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

Frontend, in a second terminal from the project root:

```bash
python3 -m http.server 5500 --bind 127.0.0.1 --directory frontend
```

Open http://127.0.0.1:5500. No configuration is needed locally. To change the allowed CORS origins, see `backend/.env.example`.

## Run the tests

```bash
cd backend
source .venv/bin/activate
pytest
```

## Deploy

`render.yaml` defines both services on Render: the API (free web service) and the frontend (static site).

1. Create a Blueprint from this repository.
2. Set `ALLOWED_ORIGINS` on the API to the exact frontend URL, without a trailing slash.
3. If Render gives the API a different URL, update it in `frontend/config.js`.

The free API sleeps when idle, so the first request after a break can take about a minute.

## Design decisions

- **Why `ast` over regex?** Text search cannot tell a real `eval()` call from the word in a comment or string. The syntax tree can, and it gives exact line numbers. DM004 and DM005 check layout, which the tree does not store, so they read the text.
- **Why FastAPI?** File uploads, input validation, and generated API docs (`/docs`) with very little code.
- **Why a 200 KB limit?** Enough for ordinary source files, while bounding the parsing work for one request.
- **Why never execute the code?** Uploads are untrusted. Parsing inspects the code without running it.

### Known limitations

- One file at a time; no cross-file analysis.
- Rules look at syntax only: an alias (`e = eval; e(x)`) is missed, and a user-defined function named `eval` is flagged.
- DM004 can miss whitespace between string pieces that Python joins implicitly.
- The server's Python version decides which syntax is accepted.
- The 200 KB check runs after the framework has received the upload, so a public deployment also needs a request-size limit at the proxy.
- No authentication or rate limiting. Analysis runs in the request, so a slow file delays others.
- The Arabic UI translates titles, recommendations and errors, but evidence text is English.

## Roadmap

None of these are implemented:

- [ ] Rate limiting and an upload limit at the proxy
- [ ] More rules (for example mutable default arguments)
- [ ] Multi-file or repository analysis
- [ ] LLM-based suggestions
- [ ] Pull request creation

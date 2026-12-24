from pathlib import Path
import os
from typing import Any

from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware

from app.analyzer import SourceParseError, analyze_python

app = FastAPI(title="DevMind AI", version="0.1.0",
              description="MVP: rule-based static analysis of Python files")

# Set ALLOWED_ORIGINS in the cloud host, e.g. https://your-site.onrender.com
# Local development origins are included by default.
_default_origins = "http://localhost:3000,http://127.0.0.1:5500,http://localhost:5500"
_allowed_origins = os.getenv("ALLOWED_ORIGINS", _default_origins)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[origin.strip() for origin in _allowed_origins.split(",") if origin.strip()],
    allow_credentials=False,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["Content-Type"],
)

MAX_FILE_BYTES = 200_000
ALLOWED_SUFFIXES = {".py"}


def api_error(status_code: int, code: str, message: str, **extra: Any) -> HTTPException:
    """Build an error with a stable `code` for programs and a `message` for people."""
    return HTTPException(status_code, detail={"code": code, "message": message, **extra})


@app.get("/health")
def health():
    return {"status": "ok", "app": "DevMind AI"}


@app.post("/analyze")
async def analyze(file: UploadFile = File(...)):
    filename = Path(file.filename or "").name
    if Path(filename).suffix.lower() not in ALLOWED_SUFFIXES:
        raise api_error(415, "unsupported_file_type", "Only Python (.py) files are supported.")

    # Reading one extra byte is enough to know the file is over the limit.
    content = await file.read(MAX_FILE_BYTES + 1)
    if len(content) > MAX_FILE_BYTES:
        raise api_error(413, "file_too_large", "The file is larger than the 200 KB limit.")

    try:
        source = content.decode("utf-8-sig")  # also accepts a leading UTF-8 BOM
    except UnicodeDecodeError:
        raise api_error(400, "not_utf8", "The file must be UTF-8 encoded.")
    if not source.strip():
        raise api_error(400, "empty_file", "The file is empty.")

    try:
        findings = analyze_python(source)
    except SourceParseError as exc:
        raise api_error(422, "parse_error", "The file could not be parsed as Python.",
                        filename=filename, line=exc.line, reason=exc.message)

    return {
        "ok": True,
        "filename": filename,
        "summary": f"Analysis complete. Findings: {len(findings)}.",
        "findings": findings,
        "note": "This is a starter check, not a replacement for a security review or full tests.",
    }

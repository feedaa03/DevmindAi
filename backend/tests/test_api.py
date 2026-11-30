from fastapi.testclient import TestClient

from app.main import MAX_FILE_BYTES, app

client = TestClient(app)


def upload(content, filename="sample.py"):
    return client.post("/analyze", files={"file": (filename, content)})


def assert_error(response, status, code):
    assert response.status_code == status
    assert response.json()["detail"]["code"] == code


def test_health():
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_valid_file_returns_findings():
    response = upload(b"eval('1')\n")
    body = response.json()
    assert response.status_code == 200
    assert body["ok"] is True
    assert body["filename"] == "sample.py"
    assert len(body["findings"]) == 1
    assert set(body["findings"][0]) == {
        "rule_id", "severity", "title", "line", "evidence", "recommendation",
    }


def test_clean_file_returns_no_findings():
    response = upload(b"x = 1\n")
    assert response.status_code == 200
    assert response.json()["findings"] == []


def test_utf8_bom_is_accepted():
    assert upload(b"\xef\xbb\xbfx = 1\n").status_code == 200


def test_file_at_size_limit_is_accepted():
    content = b"#" * (MAX_FILE_BYTES - 1) + b"\n"
    assert upload(content).status_code == 200


def test_non_python_file_is_rejected():
    assert_error(upload(b"x = 1\n", "notes.txt"), 415, "unsupported_file_type")


def test_file_over_size_limit_is_rejected():
    assert_error(upload(b"#" * (MAX_FILE_BYTES + 1)), 413, "file_too_large")


def test_empty_file_is_rejected():
    assert_error(upload(b""), 400, "empty_file")


def test_whitespace_only_file_is_rejected():
    assert_error(upload(b" \n\n"), 400, "empty_file")


def test_non_utf8_file_is_rejected():
    assert_error(upload(b"x = '\xff\xfe'\n"), 400, "not_utf8")


def test_syntax_error_is_a_structured_response():
    response = upload(b"x = 1\ndef broken(:\n")
    assert_error(response, 422, "parse_error")
    detail = response.json()["detail"]
    assert detail["filename"] == "sample.py"
    assert detail["line"] == 2
    assert detail["reason"]


def test_null_byte_is_a_parse_error():
    assert_error(upload(b"x = 1\x00\n"), 422, "parse_error")


def test_missing_file_is_rejected():
    assert client.post("/analyze").status_code == 422

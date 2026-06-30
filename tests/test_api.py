"""Integration tests for the FastAPI endpoints."""
import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.storage import store


@pytest.fixture(autouse=True)
def reset_store():
    """Clear storage between tests."""
    store._submissions.clear()
    yield
    store._submissions.clear()


client = TestClient(app)

SAMPLE_TEXT = (
    "She walked out of the library and into the rain without an umbrella. "
    "Typical. She'd remembered it this morning, set it by the door, and still "
    "managed to leave it behind. The bus was six minutes away according to her "
    "phone, which gave her just enough time to regret the umbrella situation "
    "fully before needing to run."
)


def test_submit_returns_201():
    r = client.post("/submissions", json={"content": SAMPLE_TEXT})
    assert r.status_code == 201
    body = r.json()
    assert "verdict" in body
    assert "confidence" in body
    assert "label" in body
    assert "signals" in body
    assert len(body["signals"]) == 3


def test_submit_empty_content_returns_422():
    r = client.post("/submissions", json={"content": ""})
    assert r.status_code == 422


def test_get_submission():
    r = client.post("/submissions", json={"content": SAMPLE_TEXT})
    sub_id = r.json()["id"]

    r2 = client.get(f"/submissions/{sub_id}")
    assert r2.status_code == 200
    assert r2.json()["id"] == sub_id


def test_get_nonexistent_submission_returns_404():
    r = client.get("/submissions/99999")
    assert r.status_code == 404


def test_appeal_changes_status_to_under_review():
    r = client.post("/submissions", json={"content": SAMPLE_TEXT})
    sub_id = r.json()["id"]

    appeal_r = client.post(
        f"/submissions/{sub_id}/appeal",
        json={"reasoning": "I wrote this myself, it is completely my own original work."},
    )
    assert appeal_r.status_code == 200
    body = appeal_r.json()
    assert body["status"] == "under_review"

    # Verify the submission status reflects the appeal.
    sub_r = client.get(f"/submissions/{sub_id}")
    assert sub_r.json()["status"] == "under_review"


def test_appeal_too_short_reasoning_rejected():
    r = client.post("/submissions", json={"content": SAMPLE_TEXT})
    sub_id = r.json()["id"]
    appeal_r = client.post(
        f"/submissions/{sub_id}/appeal",
        json={"reasoning": "No"},
    )
    assert appeal_r.status_code == 422


def test_appeal_nonexistent_submission_returns_404():
    r = client.post(
        "/submissions/99999/appeal",
        json={"reasoning": "I wrote this myself and I can prove it."},
    )
    assert r.status_code == 404


def test_audit_log_contains_submitted_entries():
    client.post("/submissions", json={"content": SAMPLE_TEXT})
    client.post("/submissions", json={"content": "Another short piece of text for testing."})

    log_r = client.get("/log")
    assert log_r.status_code == 200
    entries = log_r.json()
    assert len(entries) >= 2
    for e in entries:
        assert "verdict" in e
        assert "raw_score" in e
        assert "signals" in e
        assert "appeals" in e
        assert "content_excerpt" in e


def test_audit_log_reflects_appeal():
    r = client.post("/submissions", json={"content": SAMPLE_TEXT})
    sub_id = r.json()["id"]
    client.post(
        f"/submissions/{sub_id}/appeal",
        json={"reasoning": "This is entirely my own original creative writing, not AI-generated."},
    )

    log = client.get("/log").json()
    entry = next(e for e in log if e["id"] == sub_id)
    assert entry["status"] == "under_review"
    assert len(entry["appeals"]) == 1

import json
import time

import httpx
import pytest
from fastapi.testclient import TestClient

from app.config import Settings, load_settings
from app.errors import ModelNotAllowed, ModelTimeout, ModelUnavailable
from app.main import create_app
from app.ollama import Ollama
from evaluation.metrics import auto_score, drafted_a_claim

from .conftest import ROOT, make_pdf


@pytest.mark.parametrize("url", ["https://api.openai.com", "http://192.168.1.4:11434", "http://example.com:11434"])
def test_only_this_computer_may_run_the_model(url):
    with pytest.raises(ModelNotAllowed):
        Settings(ollama_url=url)


def test_the_page_is_not_offered_to_the_network():
    with pytest.raises(ModelNotAllowed):
        Settings(host="0.0.0.0")


def test_environment_changes_settings(monkeypatch):
    monkeypatch.setenv("PRAMAAN_TOP_K", "7")
    assert load_settings().top_k == 7


@pytest.mark.parametrize("parameters, allowed", [(3_999_999_999, True), (4_000_000_000, False), (4_205_751_296, False), (None, False)])
def test_parameter_limit(setup, parameters, allowed):
    _, ollama, fake = setup
    fake.parameters = parameters
    if allowed:
        assert ollama.check_language_model("m")["parameters"] == parameters
    else:
        with pytest.raises(ModelNotAllowed):
            ollama.check_language_model("m")


def test_cloud_models_are_refused(setup):
    _, ollama, fake = setup
    with pytest.raises(ModelNotAllowed):
        ollama.check_language_model("some-model:cloud")
    fake.show = {"remote_host": "https://ollama.com"}
    with pytest.raises(ModelNotAllowed):
        ollama.check_language_model("innocent-name")


@pytest.mark.parametrize("error, kind", [(httpx.ConnectError("x"), ModelUnavailable), (httpx.ReadTimeout("x"), ModelTimeout)])
def test_model_server_problems_have_a_clear_message(setup, error, kind):
    _, ollama, fake = setup
    fake.error = error
    with pytest.raises(kind) as caught:
        list(ollama.chat("s", "u"))
    assert "Traceback" not in str(caught.value) and len(str(caught.value)) > 20


def client_for(setup):
    settings, ollama, fake = setup
    client = TestClient(create_app(settings, ollama))
    for _ in range(200):
        state = client.get("/api/status").json()["state"]
        if state["ready"] or state["error"]:
            return client, state, fake
        time.sleep(0.05)
    raise AssertionError("never ready")


def ask(client, question):
    response = client.post("/api/ask", json={"question": question})
    return [json.loads(line) for line in response.text.splitlines()]


def test_server_answers_and_shows_the_page(setup):
    client, state, fake = client_for(setup)
    assert state["ready"]
    fake.reply = "The hostel gate closes at 10 pm every night [1]."
    final = ask(client, "When does the hostel gate close?")[-1]
    source = final["sources"][0]
    assert final["status"] == "Supported" and source["page"] == 2 and source["printed_page"] == "12"
    marks = ",".join(map(str, source["highlight"]))
    marked = client.get(f"/api/page/2.png?chunk={source['chunk_id']}&lines={marks}")
    plain = client.get("/api/page/2.png")
    assert marked.content[:4] == b"\x89PNG" and marked.content != plain.content
    assert client.get("/api/page/99.png").status_code == 409


def test_page_allows_nothing_from_the_internet(setup):
    client, _, _ = client_for(setup)
    page = client.get("/")
    assert "default-src 'self'" in page.headers["content-security-policy"]
    for name in ("index.html", "app.js", "app.css"):
        assert "https://" not in (ROOT / "app" / "ui" / name).read_text() and "//cdn" not in (ROOT / "app" / "ui" / name).read_text()
    assert client.get("/", headers={"host": "evil.example"}).status_code == 400


def test_missing_model_is_explained_and_can_be_retried(setup):
    setup[2].missing = {"test-llm"}
    client, state, fake = client_for(setup)
    assert "ollama pull test-llm" in state["error"]["message"]
    assert client.post("/api/ask", json={"question": "Hello there?"}).status_code == 409
    fake.missing = set()
    client.post("/api/retry")
    time.sleep(1.5)
    assert client.get("/api/status").json()["state"]["ready"]


def test_model_that_dies_during_an_answer(setup):
    client, _, fake = client_for(setup)
    fake.error = httpx.ConnectError("gone")
    assert ask(client, "When does the hostel gate close?")[-1]["code"] == "model_unavailable"
    fake.error = None
    assert ask(client, "When does the hostel gate close?")[-1]["type"] == "final"


def test_another_document_can_be_used(setup, tmp_path):
    client, _, _ = client_for(setup)
    app = client.app.state.assistant
    object.__setattr__(app.settings, "root", tmp_path)
    bad = client.post("/api/document", content=b"nonsense", headers={"X-Filename": "bad.pdf"})
    assert bad.status_code == 409 and client.get("/api/status").json()["state"]["ready"]
    other = make_pdf(tmp_path / "bus.pdf", [["BUS PLAN", "The blue bus leaves the campus at 5 pm on working days."]])
    assert client.post("/api/document", content=other.read_bytes(), headers={"X-Filename": "../../bus.pdf"}).json() == {"accepted": "bus.pdf"}
    for _ in range(100):
        if (now := client.get("/api/status").json())["document"]["document"] == "bus.pdf":
            break
        time.sleep(0.05)
    assert now["document"]["pages"] == 1 and now["document"]["title"] is None


def test_question_set_is_complete():
    test, dev = (json.loads((ROOT / "evaluation" / f"{n}.json").read_text()) for n in ("questions", "dev_questions"))
    assert [sum(q["difficulty"] == k for q in test) for k in ("easy", "hard", "absent")] == [10, 10, 5]
    assert all(q["pages"] and q["facts"] for q in test if q["difficulty"] != "absent")
    assert not {q["question"] for q in test} & {q["question"] for q in dev}


def test_expected_answers_score_full_marks():
    """The scoring rules must accept the reference answer of every question."""
    for q in json.loads((ROOT / "evaluation" / "questions.json").read_text()):
        if q["difficulty"] != "absent":
            assert auto_score(q, q["expected"], "Supported")[0] == 1.0, q["id"]
        else:
            assert auto_score(q, "It is 5000.", "Supported")[0] == 0.0 and auto_score(q, "", "Not found")[0] == 1.0


def test_what_counts_as_a_claim():
    assert drafted_a_claim("The fee is 5000.") and not drafted_a_claim("NOT_FOUND") and not drafted_a_claim("")
    assert not drafted_a_claim("The passages do not state a minimum attendance percentage. NOT_FOUND")
    assert drafted_a_claim("Interpretation: The professor who teaches the course at IIT Hyderabad is Jeeva Jose. [2]")

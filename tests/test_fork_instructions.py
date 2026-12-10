"""Operator instructions (fork extension, fork_ext/).

The operator writes instructions once for every video and, optionally, for one
job. Every prompt that picks moments or writes text gets them appended; a job
without any sends exactly the upstream prompt.
"""
import pytest
from fastapi import FastAPI, File, Form, Request, UploadFile
from fastapi.testclient import TestClient

from fork_ext import instructions, routes


@pytest.fixture(autouse=True)
def store(tmp_path, monkeypatch):
    monkeypatch.setenv("FORK_INSTRUCTIONS_FILE", str(tmp_path / "cfg" / "instructions.json"))
    monkeypatch.delenv("BILLING_ENABLED", raising=False)
    return tmp_path


@pytest.fixture
def client():
    app = FastAPI()
    app.include_router(routes.router)

    # Mirrors /api/process: form fields declared on the endpoint, then the
    # hook reads the same body again.
    @app.post("/process")
    async def process(request: Request, file: UploadFile = File(None),
                      url: str = Form(None)):
        return {"instructions": await routes.read_job_instructions(request)}

    return TestClient(app)


# --- the prompt -------------------------------------------------------------

def test_without_instructions_the_prompt_is_unchanged(tmp_path):
    assert instructions.extend("PROMPT", job_dir=str(tmp_path)) == "PROMPT"


def test_global_instructions_are_appended_after_the_prompt(client, tmp_path):
    client.put("/api/fork/instructions",
               json={"instructions": "Write every title in the third person."})

    prompt = instructions.extend("PROMPT", job_dir=str(tmp_path))

    assert prompt.startswith("PROMPT\n\nOPERATOR INSTRUCTIONS")
    assert "For every video:\n<<<\nWrite every title in the third person.\n>>>" in prompt
    assert "For this video" not in prompt


def test_job_instructions_come_from_the_job_dir(tmp_path):
    instructions.save_job(str(tmp_path), "Only fails.")

    prompt = instructions.extend("PROMPT", job_dir=str(tmp_path))

    assert "For this video:\n<<<\nOnly fails.\n>>>" in prompt
    assert "For every video" not in prompt


def test_with_both_the_job_wins_where_they_disagree(client, tmp_path):
    client.put("/api/fork/instructions", json={"instructions": "Third person."})
    instructions.save_job(str(tmp_path), "Only Spanish speech.")

    prompt = instructions.extend("PROMPT", job_dir=str(tmp_path))

    assert prompt.index("Third person.") < prompt.index("Only Spanish speech.")
    assert "the instructions for this video win" in prompt


def test_the_job_dir_is_this_process_output_argument(tmp_path):
    job = tmp_path / "job"
    job.mkdir()
    argv = ["main.py", "-u", "https://x", "-o", str(job), "--format", "vertical"]
    assert instructions.job_dir_from_argv(argv) == str(job)
    assert instructions.job_dir_from_argv(["main.py", f"--output={job}"]) == str(job)
    assert instructions.job_dir_from_argv(["main.py", "-o", str(tmp_path / "missing")]) is None


def test_control_characters_are_dropped():
    assert instructions.clean(" a\x00b\r\nc\td\x1b ", 100) == "ab\nc\td"


# --- the API ----------------------------------------------------------------

def test_global_instructions_round_trip(client):
    assert client.get("/api/fork/instructions").json()["instructions"] == ""

    saved = client.put("/api/fork/instructions", json={"instructions": "  Third person.  "})

    assert saved.status_code == 200
    assert saved.json()["instructions"] == "Third person."
    assert client.get("/api/fork/instructions").json() == {
        "instructions": "Third person.",
        "max_chars": instructions.GLOBAL_MAX_CHARS,
        "job_max_chars": instructions.JOB_MAX_CHARS,
    }


def test_global_instructions_too_long_are_refused(client):
    too_long = "x" * (instructions.GLOBAL_MAX_CHARS + 1)

    response = client.put("/api/fork/instructions", json={"instructions": too_long})

    assert response.status_code == 400
    assert "too long" in response.json()["detail"]
    assert client.get("/api/fork/instructions").json()["instructions"] == ""


def test_job_instructions_are_read_from_json_and_form(client):
    as_json = client.post("/process", json={"url": "https://x", "clip_instructions": " Only fails. "})
    as_form = client.post("/process", data={"url": "https://x", "clip_instructions": "Only fails."},
                          files={"file": ("a.mp4", b"0", "video/mp4")})
    absent = client.post("/process", json={"url": "https://x"})

    assert as_json.json() == {"instructions": "Only fails."}
    assert as_form.json() == {"instructions": "Only fails."}
    assert absent.json() == {"instructions": ""}


def test_job_instructions_too_long_are_refused(client):
    too_long = "x" * (instructions.JOB_MAX_CHARS + 1)

    response = client.post("/process", json={"url": "https://x", "clip_instructions": too_long})

    assert response.status_code == 400
    assert response.json()["detail"].startswith("clip_instructions: too long")


def test_hosted_edition_has_none_of_it(client, monkeypatch, tmp_path):
    monkeypatch.setenv("BILLING_ENABLED", "true")

    assert client.get("/api/fork/instructions").status_code == 404
    assert client.put("/api/fork/instructions", json={"instructions": "x"}).status_code == 404
    assert client.post("/process", json={"clip_instructions": "Only fails."}).json() == {"instructions": ""}


# --- the hooks in upstream code --------------------------------------------

def test_clip_selection_calls_carry_the_instructions(monkeypatch, tmp_path):
    main = pytest.importorskip("main")
    instructions.save_job(str(tmp_path), "Only fails.")
    monkeypatch.setattr(instructions, "job_dir_from_argv", lambda argv=None: str(tmp_path))
    monkeypatch.setattr(main.llm_backend, "active", lambda: False)
    monkeypatch.setattr(main.llm_route, "wants", lambda stage: False)
    seen = {}

    def fake_call(client, model_name, prompt, schema):
        seen["prompt"] = prompt
        return {}, {}

    monkeypatch.setattr(main, "_model_stage_call", fake_call)

    main._run_gemini_stage(None, "m", "SCORE THESE WINDOWS", None)

    assert seen["prompt"].startswith("SCORE THESE WINDOWS\n\nOPERATOR INSTRUCTIONS")
    assert "Only fails." in seen["prompt"]


def test_hook_grounding_carries_the_instructions(monkeypatch, tmp_path):
    hg = pytest.importorskip("hook_grounding")
    instructions.save_job(str(tmp_path), "Write in the third person.")
    monkeypatch.setattr(instructions, "job_dir_from_argv", lambda argv=None: str(tmp_path))
    monkeypatch.setenv("GEMINI_API_KEY", "k")
    monkeypatch.setattr(hg, "frames_at", lambda path, times, width=None: [b"jpg"] * len(times))
    seen = {}

    def fake(frames, prompt, api_key):
        seen["prompt"] = prompt
        return {"viral_hook_text": "Él lo consigue", "video_title_for_youtube_short": "Él lo consigue"}

    monkeypatch.setattr(hg, "_ask_gemini", fake)
    clip = {"viral_hook_text": "Lo consigo", "video_title_for_youtube_short": "Lo consigo",
            "layout_ranges": [{"start": 0, "end": 30, "layout": "screencast"}]}

    hg.reground("clip.mp4", clip, {"language": "es", "segments": []}, 0, 30)

    assert "For this video:\n<<<\nWrite in the third person.\n>>>" in seen["prompt"]

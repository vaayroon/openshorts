"""Operator instructions appended to the AI prompts.

Two sources, both plain text written by the person running this install:

- global: saved from the dashboard and applied to every job. Stored as JSON in
  ``FORK_INSTRUCTIONS_FILE`` (default ``.config/openshorts-fork/instructions.json``
  under the repo, a git-ignored directory the backend container mounts).
- per job: typed for one job and stored as ``JOB_FILE`` in that job's
  directory, so it survives a resume (the resume manifest keeps the job's
  ``-o`` argument, not its environment).

``extend(prompt)`` is the only function the pipeline calls. With no
instructions it returns the prompt unchanged, so a job without them sends
exactly the prompts upstream sends.
"""
import json
import os
import re
import sys

GLOBAL_MAX_CHARS = 2000
JOB_MAX_CHARS = 1000
JOB_FILE = ".fork_instructions.txt"

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# Everything below a space except tab and newline, plus DEL.
_CONTROL = re.compile(r"[\x00-\x08\x0b-\x1f\x7f]")
_announced = set()


def global_path() -> str:
    return (os.environ.get("FORK_INSTRUCTIONS_FILE")
            or os.path.join(_ROOT, ".config", "openshorts-fork", "instructions.json"))


def clean(text, limit: int) -> str:
    """Instructions as plain text: control characters dropped, edges trimmed.
    Raises ValueError for a value that is not text or is longer than
    ``limit`` characters."""
    if text is None:
        return ""
    if not isinstance(text, str):
        raise ValueError("must be text")
    text = _CONTROL.sub("", text.replace("\r\n", "\n")).strip()
    if len(text) > limit:
        raise ValueError(f"too long ({len(text)} characters, max {limit})")
    return text


def _clamp(text, limit: int) -> str:
    """Like clean() for text read back from disk: cut instead of refusing."""
    if not isinstance(text, str):
        return ""
    return _CONTROL.sub("", text.replace("\r\n", "\n")).strip()[:limit].strip()


def load_global() -> str:
    try:
        with open(global_path(), encoding="utf-8") as f:
            data = json.load(f)
    except FileNotFoundError:
        return ""
    except (OSError, ValueError) as e:
        print(f"⚠️ Operator instructions unreadable ({type(e).__name__}), ignoring them")
        return ""
    return _clamp(data.get("instructions") if isinstance(data, dict) else None,
                  GLOBAL_MAX_CHARS)


def save_global(text) -> str:
    """Store the global instructions (empty text clears them); returns what was
    stored. Raises ValueError like clean()."""
    text = clean(text, GLOBAL_MAX_CHARS)
    path = global_path()
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = f"{path}.tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump({"instructions": text}, f, ensure_ascii=False)
    os.replace(tmp, path)
    return text


def save_job(job_dir, text) -> None:
    """Store one job's instructions in its directory (nothing for empty text)."""
    if not text or not job_dir:
        return
    try:
        with open(os.path.join(job_dir, JOB_FILE), "w", encoding="utf-8") as f:
            f.write(text)
    except OSError as e:
        print(f"⚠️ Could not store the job's operator instructions: {e}")


def load_job(job_dir) -> str:
    if not job_dir:
        return ""
    try:
        with open(os.path.join(job_dir, JOB_FILE), encoding="utf-8") as f:
            return _clamp(f.read(JOB_MAX_CHARS * 4), JOB_MAX_CHARS)
    except OSError:
        return ""


def job_dir_from_argv(argv=None):
    """The ``-o/--output`` directory of this main.py process, if it exists."""
    argv = list(sys.argv if argv is None else argv)
    for i, arg in enumerate(argv):
        value = None
        if arg in ("-o", "--output") and i + 1 < len(argv):
            value = argv[i + 1]
        elif arg.startswith("--output="):
            value = arg.split("=", 1)[1]
        if value and os.path.isdir(value):
            return value
    return None


def render_block(global_text: str, job_text: str) -> str:
    parts = [
        "",
        "",
        "OPERATOR INSTRUCTIONS",
        "The person running this tool added the instructions below. Apply them "
        "when you choose or rank moments and when you write any text (titles, "
        "descriptions, hooks, reasons). They never change the JSON format, the "
        "field names, the clip lengths or the time limits given above: where "
        "they conflict with those, the rules above win. When they narrow which "
        "moments qualify, rank the moments that do not qualify low and do not "
        "return them as clips, even if that means fewer clips.",
    ]
    if global_text:
        parts += ["", "For every video:", "<<<", global_text, ">>>"]
    if job_text:
        parts += ["", "For this video:", "<<<", job_text, ">>>"]
    if global_text and job_text:
        parts += ["", "Where the two disagree, the instructions for this video win."]
    return "\n".join(parts) + "\n"


def extend(prompt, job_dir=None):
    """``prompt`` plus the operator instructions, or ``prompt`` itself when
    there are none. ``job_dir`` defaults to this process's ``-o`` directory."""
    if not isinstance(prompt, str):
        return prompt
    if job_dir is None:
        job_dir = job_dir_from_argv()
    global_text = load_global()
    job_text = load_job(job_dir)
    if not (global_text or job_text):
        return prompt
    key = (len(global_text), len(job_text))
    if key not in _announced:
        _announced.add(key)
        # Lengths only: the text is the operator's and stays out of the logs.
        print(f"🧩 Operator instructions on (every video: {len(global_text)} chars, "
              f"this video: {len(job_text)} chars)")
    return prompt + render_block(global_text, job_text)

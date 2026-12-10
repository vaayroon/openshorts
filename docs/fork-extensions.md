# Fork extensions

Features that exist only in this fork. Their code lives in fork-owned files
(`fork_ext/`, `dashboard/src/fork/`, `tests/test_fork_*.py`); upstream files
only get short hooks, each marked with a `# fork:` (or `// fork`) comment, so
a rebase onto `upstream/main` has as little as possible to conflict with.

Find every hook with:

```bash
git grep -nE "(#|//|\{/\*) fork\b" -- ':!docs' ':!fork_ext' ':!dashboard/src/fork'
```

If a rebase conflicts on a hook, keep upstream's version of the surrounding
code and put the hook lines back at the equivalent spot (see the table below
for what each one must wrap).

## Operator instructions

Free-text instructions the AI follows when it picks moments and when it
writes titles, descriptions and hooks. Examples: "write every title, description
and hook in the third person", "only fails", "only moments where someone
speaks Spanish".

Two levels:

| Level        | Where it is set                                     | Stored in                                                          |
|--------------|-----------------------------------------------------|--------------------------------------------------------------------|
| Every video  | Dashboard → advanced options → "every video" → save | `.config/openshorts-fork/instructions.json` (`FORK_INSTRUCTIONS_FILE` overrides) |
| This video   | Dashboard → advanced options → "this video"         | `.fork_instructions.txt` in the job's directory                    |

Both are appended to the prompt as an `OPERATOR INSTRUCTIONS` block. The
block says they never change the JSON format or the clip lengths, and that
when they narrow which moments qualify the model should return fewer clips
rather than ones that do not qualify. Where both levels disagree, the
per-video instructions win. A job without instructions sends exactly the
upstream prompts.

Limits: 2000 characters for every video, 1000 for one video; control
characters are dropped. Only the lengths are logged, never the text.

### API

- `GET /api/fork/instructions` → `{"instructions", "max_chars", "job_max_chars"}`
- `PUT /api/fork/instructions` with `{"instructions": "..."}` (empty clears them); 400 when too long
- `POST /api/process` accepts `clip_instructions` (JSON or form); 400 when too long

All of it is self-host only: with `BILLING_ENABLED` the routes answer 404 and
`clip_instructions` is ignored.

### Hooks in upstream files

| File                                     | Hook                                                                 |
|------------------------------------------|----------------------------------------------------------------------|
| `main.py` `_run_gemini_stage`            | `prompt = fork_extend(prompt)`: scoring, detail and floor calls, on Gemini, xAI and a local LLM alike |
| `main.py` visual pass (`VISUAL_PROMPT_TEMPLATE`) | same, for silent footage picked from the video                |
| `hook_grounding.py` `reground`           | same, for the hook and title rewritten from the frames               |
| `app.py`, after the router includes      | `app.include_router(_fork_routes.router)`                           |
| `app.py` `process_endpoint`              | read `clip_instructions` after the JSON body is parsed; save it right after the job directory is created |
| `dashboard/src/components/MediaInput.jsx`| import, `clipInstructions` state, payload field, `<AiInstructions>` in the advanced options |
| `dashboard/src/App.jsx` `handleProcess`  | `clip_instructions` in the `advanced` request fields                 |

### Known limits

- Telling the streamer's own voice apart from game dialogue is a guess: the
  audio is transcribed as one mono track with no speaker labels, so the model
  only has the wording to go on.
- A language rule ("only Spanish speech") works on the transcript, which is
  transcribed in the language detected for the whole video.
- The clip floor still asks the model for more clips when it returns few; the
  instructions travel with that call too, so it should decline instead of
  padding, but nothing in code enforces it.
- A job run on a remote worker does not get the per-video instructions (the
  worker never receives dot files of the job directory). Self-host without a
  remote worker is not affected.
- Not covered: Thumbnail Studio, the editor's effects, pro mode's titles.

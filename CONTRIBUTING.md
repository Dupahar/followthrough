# Contributing

Thanks for helping. A few ground rules come from the setting this software
is meant for.

## Ground rules

- **No real patient data** anywhere: code, tests, issues, screenshots or
  commit messages. Use the synthetic demo data (`python -m followthrough.demo`).
- **No datasets or model weights** in the repository. Many chest X-ray
  datasets forbid redistribution. The model is exported locally with
  `tools/export_model.py`.
- **Patient-facing text never names the disease, the test, the body part or
  a result.** `messages.py` enforces this; extend its word lists rather than
  bypass them.
- **The clinician decides.** Agree/disagree must only happen through a
  recorded read, and the AI result stays hidden until the reader opens it.

## Development

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements\lambda-api.txt -r requirements\lambda-reader.txt
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
.\.venv\Scripts\python.exe -m pytest
```

On macOS/Linux use `.venv/bin/python` instead.

- Workflow rules live in `src/followthrough/workflow.py` and are pure
  functions; change the rules there and in `docs/workflow.md` together.
- Every state change goes through `services.py`, which writes the audit log.
- `requirements/` pins the exact versions bundled into the Lambdas. If you
  change a version, rebuild with `tools/build_lambda.py` and rerun the tests.

## Pull requests

Keep them focused, describe the why, and make sure `pytest` passes. CI runs
the same tests on every pull request.

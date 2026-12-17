# Contributing

Thank you for helping. Ikshif is built with the clinics that use it, so contributions from clinicians count as much as code.

## Ground rules

- **No real patient data, ever,** in issues, pull requests, test cases or screenshots. Use invented examples.
- Changes to prompts or safety checks need a test case that shows the improvement.
- Keep the box offline: no new runtime dependency may call the internet, load a CDN or phone home.

## Ways to help

- **Clinicians:** propose a task, report a draft that went wrong (with invented details), or write test cases in your dialect.
- **Engineers:** improve Arabic handling, add safety checks, test on real low-cost hardware and share the numbers.
- **Translators:** improve the Arabic interface text and the playbook.

## Development

```bash
pip install -e ".[dev]"
pytest -q
ruff check . && ruff format --check .
ikshif eval --mock
ikshif serve --mock
```

Open a pull request against `main` with a short description of what changed and why.

# Contribution guidelines

Contributing to this project should be as easy and transparent as possible, whether it's:

- Reporting a bug
- Discussing the current state of the code
- Submitting a fix
- Proposing new features

## Github is used for everything

Github is used to host code, to track issues and feature requests, as well as accept pull requests.

Pull requests are the best way to propose changes to the codebase. Read
[AGENTS.md](AGENTS.md) for the [framework workflow](docs/AGENTIC-DEVELOPMENT.md),
compatibility and cross-repository contract requirements.

1. Branch from the target named in the issue or by the maintainer; roadmap work
   targets `test/all-features`. Stack dependent work on its reviewed prerequisite.
2. Update affected documentation and link each acceptance criterion to test evidence.
3. Run relevant tests and read-only Ruff/mypy checks through tox as described below.
4. Open a draft PR, report actual CI evidence, obtain independent review and merge
   only with owner approval. No production tests, autonomous merge or release.

## Any contributions you make will be under the MIT Software License

In short, when you submit code changes, your submissions are understood to be under the same [MIT License](http://choosealicense.com/licenses/mit/) that covers the project. Feel free to contact the maintainers if that's a concern.

## Report bugs using Github's [issues](../../issues)

GitHub issues are used to track public bugs.
Report a bug by [opening a new issue](../../issues/new/choose); it's that easy!

## Write bug reports with detail, background, and sample code

**Great Bug Reports** tend to have:

- A quick summary and/or background
- Steps to reproduce
  - Be specific!
  - Give sample code if you can.
- What you expected would happen
- What actually happens
- Notes (possibly including why you think this might be happening, or stuff you tried that didn't work)

People *love* thorough bug reports. I'm not even kidding.

## Run tests and validation

Use Python 3.14, matching CI. From the repository root, create and activate a
virtual environment, then install and run the test tools:

```bash
python3.14 -m venv .venv
source .venv/bin/activate
python -m pip install tox==4.32.0 tox-gh-actions==3.5.0
tox
```

Tox runs pytest, Ruff lint and format checks, and mypy in isolated environments.
The Python 3.14 test environment pins Home Assistant and pytest-homeassistant
to 2026.12.2. Tox recreates this environment for each run so that it can
check the original dependency graph before removing the vulnerable
orjson distribution and verifies the meteorjson compatibility layer used by
Home Assistant. Before pytest, tox runs a strict `pip-audit` scan of all
installed distributions, including Home Assistant and the test dependencies.
The pytest environment disables external sockets, allowing only loopback access
for tests. For focused runs, use `tox -e py314 -- tests/test_init.py --no-cov`
or run Ruff directly with `ruff check --no-fix .` and `ruff format --check .`.
HACS and hassfest validation run in the **Validation** GitHub Actions workflow;
start it from the Actions tab with **Run workflow** when needed.

## Development and review

Use the [project guide](docs/AGENTIC-DEVELOPMENT.md) and
[compatibility checks](AGENTS.md#compatibility-and-verification).
Record evidence, upstream decisions and independent review in the PR.

## License

By contributing, you agree that your contributions will be licensed under its MIT License.

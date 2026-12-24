# Contributing to ShortsKit

Small reproducible examples are especially useful. Search existing issues,
then open a bug report or feature request. For sensitive problems, use the
[security policy](SECURITY.md). Please follow the [code of conduct](CODE_OF_CONDUCT.md).

## Local setup

Fork and clone the repository. Create and activate a virtual environment
using the [README](README.md#first-render) instructions. Install FFmpeg with
libass, libx264 and ffprobe. From the checkout, run the following.

```sh
python -m pip install -e ".[dev]"
shortskit doctor
python -m pytest -q
python -m ruff check .
python -m ruff format --check .
```

## Pull requests

1. Branch from `main`. Keep changes focused on one behavior.
2. Reproduce bugs in a test, then implement the fix. Use tiny original or
   redistributable assets and document their origin. Exclude private recordings.
3. Update user-facing examples and the changelog for behavior changes.
4. Run the [verification checklist](docs/development.md#verification).
   Include the commands, platform, versions, results and any skips in the PR.
5. Explain compatibility or licensing implications of new dependencies.

By submitting a contribution you agree that it may be distributed under
the project's [MIT license](LICENSE).

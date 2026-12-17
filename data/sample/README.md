# Sample Data Policy

`data/sample/` is reserved for small, reviewed, non-sensitive example fixtures used for tests, UI development, or documentation.

## Rules

- Raw downloads and large datasets must not be stored here; they remain outside Git.
- Keep fixtures small (target: a few kilobytes each) and never include secrets or personal data.
- Every tracked file in this directory must be explicitly whitelisted in `.gitignore` after review. By default, `.gitignore` ignores all contents of `data/sample/` except `.gitkeep`, this README, and whitelisted fixtures.
- Synthetic or hand-constructed fixtures must be clearly labelled as synthetic in their filename and metadata. They must never be presented as real observations, model outputs, or evidence.
- Prefer small, deterministic JSON or CSV fixtures that exercise schema validation and missing-data behaviour.
- Real curated datasets belong in `data/raw/`, `data/interim/`, or `data/processed/`, all of which are excluded from Git and managed through data manifests.

## Current contents

- `.gitkeep` — keeps the directory in Git.
- `README.md` — this policy document.

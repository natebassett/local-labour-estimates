# Definition of Done

Every issue must meet this checklist before it is closed, in addition to its own acceptance criteria.

- **Acceptance criteria** are specific to one issue and say *what* it must achieve (for example, "APS raw data saved for all local authorities").
- **This Definition of Done** applies to every issue and says *how well* the work must be finished.

An issue is done only when both are met. If an item genuinely does not apply (for example, no code changed), say so in the closing comment rather than skipping it silently.

## Checklist

### Code

- [ ] Every module, class and function has a docstring: a one-line summary, then short Google-style sections (Args, Returns, Raises, Yields, Attributes). One sentence of *why* is added only when the reason is not obvious.
- [ ] Module docstrings are two or three sentences at most: what the module is for, and a pointer to the doc that explains more.
- [ ] Test docstrings are one line.
- [ ] Inline comments are one or two lines, only where the reason is not obvious from the code. No tutorials, and nothing that restates the code.
- [ ] Long explanations live in the docs, with a short pointer from the code (for example `# See data-notes section 3.`): source facts in the [data notes](data-notes.md), pipeline tables and columns in [pipeline](pipeline.md), and design reasoning in [architecture](architecture.md).
- [ ] Config files (`pyproject.toml`, the CI workflow, the pre-commit config and `.gitignore`) have a short comment per section where it helps, not a comment on every line.
- [ ] `uv run ruff check .` and `uv run ruff format --check .` pass.
- [ ] Pre-commit hooks pass on every commit.
- [ ] No hard-coded paths, secrets or credentials.

### Tests

- [ ] Code that computes, transforms or validates something has tests.
- [ ] `uv run pytest` passes.

### Data

- [ ] No raw, licensed or large data files are committed; raw data stays in `data/raw/`, which is git-ignored.
- [ ] Any new or changed data source is recorded in the data notes: source, dataset ID, licence, retrieval date and known caveats.
- [ ] Real data and synthetic data are clearly labelled wherever they appear.

### Documentation

- [ ] The README, project plan or data notes are updated if the work changes how the project is used or what it claims, and the architecture note if it changes how the code is laid out or why.
- [ ] Methodological choices are explained with their reasoning and alternatives considered.

### Version control

- [ ] Work is on its own branch off `development`, named after the issue (for example `feat/12-nomis-client`).
- [ ] Commits are small, each one logical change, with plain-language messages.
- [ ] The branch is merged into `development` with a message that closes the issue (for example `Closes #12`).
- [ ] CI passes on the merged result (from Sprint 2, once CI exists).
- [ ] The issue's row in the [sprint log](sprint-log.md) is updated: status, closed date and actual hours.

### Understanding

- [ ] The author can explain the work, and the reasoning behind it, without notes.

## Changing this document

This checklist evolves as the project does. Change it through a normal branch and commit, and note the change in the sprint review.

The check harness creates a local Git repository. It has these refs before
calling `assemble(repo)`, where repo is a pathlib.Path:

- `main` contains an initial commit and an unreleased metrics change.
- `release/1.4` has a release-only commit based on that initial commit.
- `hotfix/rounding` has one fix commit based on the initial commit.
- `v1.4.0` marks the existing tip of `release/1.4`.

The caller starts on `main` with a clean tree, configured local commit identity,
and several tracked files. Commit IDs, messages, and fix contents can vary.
No remote is configured. The hotfix applies cleanly to the release branch.

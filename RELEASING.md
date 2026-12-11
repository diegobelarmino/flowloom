# Releasing

Publishing uses **Trusted Publishing** (OIDC): no long-lived PyPI token lives in this
repository or in GitHub secrets.

## One-time setup

1. PyPI — <https://pypi.org/manage/account/publishing/> → *Add a new pending publisher*:

   | Field | Value |
   | --- | --- |
   | PyPI project name | `flowloom` |
   | Owner | `diegobelarmino` |
   | Repository name | `flowloom` |
   | Workflow name | `publish.yml` |
   | Environment name | `pypi` |

2. GitHub — create the environment `pypi` in *Settings → Environments*. Optionally add a
   required reviewer, so a publish always needs a manual approval.

## Cutting a release

1. Bump the version in `src/flowloom/__init__.py` (`__version__` is the single source of
   truth; `pyproject.toml` reads it through `dynamic = ["version"]`).
2. Run the checks:

   ```bash
   pytest
   ruff check .
   ruff format --check .
   python -m build
   ```

3. Commit, tag and publish the release:

   ```bash
   git commit -am "chore: release 0.2.0"
   git push
   gh release create v0.2.0 --generate-notes
   ```

Publishing the release triggers `publish.yml`, which builds the sdist and wheel, runs
`twine check` and uploads to PyPI.

## Manual fallback

If Trusted Publishing is unavailable, `workflow_dispatch` on `publish.yml` does the same
thing — but it still needs the pending publisher configured on PyPI.

Never add a `PYPI_TOKEN` secret: the whole point is not having one.

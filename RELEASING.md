# Releasing `selec-em-modbus`

This document describes how to release a new version of `selec-em-modbus` to PyPI.

## Tagging Convention

> [!IMPORTANT]
> **Release tags must be bare semantic versions without a leading `v`** (e.g. `0.1.5`, `1.0.0`).
> Do not use `v`-prefixed tags like `v0.1.5`.

Release tags are directly substituted into `pyproject.toml` during the release workflow to set the package version according to PEP 440.

## Which number to raise

Versions follow [Semantic Versioning](https://semver.org/spec/v2.0.0.html):

- **Major:** a change that breaks callers, such as a removed or renamed field,
  property or class, or a changed value or unit.
- **Minor:** a new feature that keeps existing callers working, such as a new
  field or a new meter model.
- **Patch:** a fix only.

Before 1.0.0 a minor release may also break callers. A beta is `X.Y.ZbN`
(PEP 440), published as a GitHub pre-release.

## Release Process

1. **Update the changelog**: In `CHANGELOG.md`, turn **Unreleased** into a
   section `## [X.Y.Z] - YYYY-MM-DD` and start a new empty Unreleased above it.
   Commit and push.
2. **Verify CI**: Ensure that the `CI` workflow is green on the `main` branch.
3. **Draft a GitHub Release**:
   - Go to GitHub Releases: **Draft a new release**.
   - **Choose a tag**: Enter the new version number as a bare tag (e.g. `0.1.5`).
   - **Target**: `main`.
   - **Title**: Enter the version number (e.g. `0.1.5`).
   - **Description**: The changelog section for this version.
4. **Publish the Release**:
   - Click **Publish release**.
   - The `.github/workflows/publish.yml` workflow will automatically trigger, build the wheel and source distribution, and publish the package to PyPI via Trusted Publishing.

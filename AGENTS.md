# AGENTS.md

This file provides guidance to AI coding agents working with code in this repository.

Packages CFAST 7.7.4 to 7.7.7 as platform wheels. This branch, `cfast-7`, is never merged into `main`, which packages CFAST 8. Most of the logic lives in `scripts/prepare.py`.

## Commands

```sh
uv run scripts/prepare.py --platform linux --version 7.7.7   # macos | windows
uv build --wheel
uv venv && uv pip install dist/*.whl pytest  # the glob assumes dist/ holds a single wheel
.venv/bin/python -m pytest tests             # one test: tests/test_installed.py::test_executable
uvx pre-commit run --all-files               # ruff check --fix + ruff format, the CI lint job
```

Linux and macOS are compiled on the current machine with `gfortran`, or `$FC`; CI builds Linux in the `manylinux_2_28` container. The Windows installer is extracted with `7z`, on any system. `prepare.py` is a PEP 723 script (Python ≥ 3.12, own deps), so always run it with `uv run`; the package and tests target Python ≥ 3.9.

## Two-phase build

1. `prepare.py` stages one platform into gitignored paths: `src/cfast_bin/{bin,lib,LICENSES}/`, `src/cfast_bin/_version.py`, `.wheel-tag`, and `build/examples/` (the NIST verification cases). Each run replaces the previous one.
2. Hatchling reads the version from `_version.py` (`[tool.hatch.version]`), and `hatch_build.py` reads `.wheel-tag` for the `py3-none-<tag>` wheel tag. The `artifacts` list in `pyproject.toml` pulls the gitignored package files into the wheel; `license-files` puts the staged `LICENSES/` in `.dist-info/licenses/`. Without step 1 the build fails, and so does `import cfast_bin` (no `_version.py`).

The wheel tag is read from the binary, never hardcoded: Linux takes the highest `GLIBC_2.N` symbol (`manylinux_2_N_x86_64`), macOS the highest `LC_BUILD_VERSION` minos across the executable and its libraries. The README's platform requirements follow from these.

## Per-platform packaging

- **Linux and macOS**: compiled with the NIST makefile, always at `-O0`: at `-O2`, the solver of 7.7.4 and 7.7.5 fails to converge with some gfortran versions. The GCC runtime ships in `lib/` as shared libraries; do not link it statically, `libquadmath` is LGPL. The `license` expression in `pyproject.toml` must stay in step with what the wheels ship.
- **Windows**: the executable only.

## Versions and releases

- `RELEASES` in `prepare.py` lists the NIST tag and installer of each version.
- CI builds the versions listed in the matrix of `build.yml`. `publish.yml` publishes them all; run it from a version tag of this branch.

## Tests

`tests/` exercises the installed wheel, the way CI does after a pip install: the venv's `cfast` console script, run on the NIST verification cases in `build/examples/` (or `$CFAST_EXAMPLES`). It checks that each case ends normally, not its results. With `pytest-xdist`, `-n auto` runs the cases in parallel.

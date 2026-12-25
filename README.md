# cfast-bin

[![PyPI](https://img.shields.io/pypi/v/cfast-bin)](https://pypi.org/project/cfast-bin/)
[![Build](https://github.com/bewygs/cfast-bin/actions/workflows/build.yml/badge.svg?branch=main)](https://github.com/bewygs/cfast-bin/actions/workflows/build.yml)

The [CFAST](https://github.com/firemodels/cfast) fire model, as a Python wheel.

`cfast-bin` is an **unofficial** repackaging of the NIST CFAST binaries. The Windows wheels ship the `cfast` executable built by NIST, the Linux and macOS ones are compiled from the NIST source code.

## Usage

```sh
pip install cfast-bin
cfast model.in
```

From Python:

```python
import subprocess
import cfast_bin

subprocess.run([cfast_bin.executable(), "model.in"], check=True)
print(cfast_bin.CFAST_BUILD)  # CFAST version, e.g. 7.7.7
```

## Platforms

| Platform | Requirement |
| --- | --- |
| Linux x86_64 | glibc ≥ 2.27 |
| macOS arm64 | macOS ≥ 15 |
| Windows x64 | — |

> [!NOTE]
> On Linux and macOS, CFAST is compiled with the [optimization flag](https://gcc.gnu.org/onlinedocs/gcc/Optimize-Options.html) `-O0`. The NIST makefile uses `-O2` for 7.7.4, and for 7.7.5 on macOS, so results may differ slightly from your own build of these versions.

## Versioning

Versions follow CFAST, so `7.7.7` contains CFAST 7.7.7 and `7.7.7.post1` is a packaging-only fix of it. The CFAST 8 nightly builds are installed with `pip install --pre cfast-bin`.

## Licenses

- CFAST is NIST software, distributed under the [NIST notice](https://github.com/firemodels/cfast/blob/master/LICENSE.md).
- Linux and macOS wheels include the GCC runtime libraries: `libgfortran` and `libgcc_s`, under the GPLv3 with the GCC Runtime Library Exception, and `libquadmath`, under the LGPL 2.1 or later. Their source code is part of [GCC](https://gcc.gnu.org/releases.html).
- The code of this repository is under the MIT license.

## Development

```sh
uv run scripts/prepare.py --platform linux --version 7.7.7   # or macos, windows
uv build --wheel
uv venv && uv pip install dist/*.whl pytest
.venv/bin/python -m pytest tests
```

`prepare.py` stages the binary into `src/cfast_bin/`. It needs `gfortran` on Linux and macOS, and `7z` for the Windows installer.

"""Minimal tests of the installed wheel"""

import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

import cfast_bin

ROOT = Path(__file__).resolve().parent.parent
EXAMPLES = Path(os.environ.get("CFAST_EXAMPLES", ROOT / "build" / "examples"))
# The venv's console script, not the bare binary
CFAST = shutil.which("cfast", path=str(Path(sys.executable).parent))


def cfast(cwd, input_file):
    return subprocess.run(
        [CFAST, input_file], cwd=cwd, capture_output=True, text=True, timeout=300
    )


def test_executable():
    assert Path(cfast_bin.executable()).is_file()
    assert cfast_bin.CFAST_BUILD


@pytest.mark.parametrize("case", sorted(EXAMPLES.glob("*.in")), ids=lambda p: p.stem)
def test_verification_case(tmp_path, case):
    shutil.copy(case, tmp_path)
    result = cfast(tmp_path, case.name)
    assert result.returncode == 0, result.stdout + result.stderr
    assert list(tmp_path.glob(f"{case.stem}_*.csv"))
    log = (tmp_path / f"{case.stem}.log").read_text()
    assert "Normal exit from CFAST" in log
    assert cfast_bin.CFAST_BUILD in log


def test_rejected_input(tmp_path):
    (tmp_path / "bad.in").write_text("&FOO /\n")
    assert cfast(tmp_path, "bad.in").returncode != 0


@pytest.mark.skipif(sys.platform != "linux", reason="Intel runtime on Linux only")
def test_intel_runtime_from_venv():
    ldd = subprocess.run(
        ["ldd", cfast_bin.executable()], capture_output=True, text=True, check=True
    ).stdout
    for name in ("libimf.so", "libintlc.so.5"):
        match = re.search(rf"{re.escape(name)} => (\S+)", ldd)
        assert match, ldd
        assert Path(match[1]).resolve() == Path(sys.prefix, "lib", name).resolve()

# /// script
# requires-python = ">=3.12"
# dependencies = ["patchelf; sys_platform == 'linux'"]
# ///
"""Stage a CFAST 7 release into src/cfast_bin/ for `uv build --wheel`.

The NIST source code is compiled with gfortran on Linux and macOS. On Windows, the
executable comes from the NIST installer.
"""

import argparse
import datetime
import os
import re
import shutil
import struct
import subprocess
import sys
import tarfile
import tempfile
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PKG = ROOT / "src" / "cfast_bin"
REPO = "https://github.com/firemodels/cfast"
FC = os.environ.get("FC", "gfortran")
# NIST release tag, Windows installer, suffix of the makefile targets
RELEASES = {
    "7.7.4": ("CFAST7.7.4", "cfast7.7.4_SMV6.7.21.exe", "_64"),
    "7.7.5": ("CFAST-7.7.5", "CFAST-7.7.5_SMV-6.10.1.exe", "_64"),
    "7.7.6": ("CFAST-7.7.6", "CFAST-7.7.6-0_SMV-6.10.7-0_win.exe", ""),
    "7.7.7": ("CFAST-7.7.7", "CFAST-7.7.7_SMV-6.11.1.exe", ""),
}
LIBRARIES = {
    "linux": ("libgfortran.so.5", "libquadmath.so.0", "libgcc_s.so.1"),
    "macos": ("libgfortran.5.dylib", "libquadmath.0.dylib", "libgcc_s.1.1.dylib"),
}


def run(*args, cwd=None):
    return subprocess.run(
        args, cwd=cwd, check=True, stdout=subprocess.PIPE, text=True
    ).stdout


def download(tag, installer, tmp):
    """Extract the Windows installer and return cfast.exe."""
    path = tmp / installer
    urllib.request.urlretrieve(f"{REPO}/releases/download/{tag}/{installer}", path)
    run("7z", "x", "-y", f"-o{tmp}", path)
    return next(tmp.glob("**/cfast.exe"))


def compile_cfast(version, tag, target, tmp):
    """Compile the NIST release at -O0; also tell if the makefile was changed."""
    source = tmp / "cfast"
    run("git", "clone", "-q", "--depth=1", f"--branch={tag}", REPO, source)
    makefile = source / "Build" / "CFAST" / "makefile"
    # At -O2, the solver fails to converge with some gfortran versions
    flags = rf"(?m)^({target} : FFLAGS = )-O2"
    text, changed = re.subn(flags, r"\1-O0", makefile.read_text())
    if changed:
        makefile.write_text(text)
    build = makefile.parent / target
    date = f"{datetime.datetime.now():%b %d, %Y  %H:%M:%S}"
    gcc = run(FC, "-dumpfullversion").strip()
    date += f" | built by cfast-bin {version} | GCC {gcc} -O0"
    make = ["make", "-f", "../makefile", target]
    run(*make, f"FCOMPL={FC}", f"BUILD_DATE={date}", cwd=build)
    return next(build.glob("cfast7_*")), bool(changed)


def bundle_libraries(platform, exe):
    """Copy the GCC runtime into lib/ and load it from there."""
    lib = PKG / "lib"
    lib.mkdir()
    for name in LIBRARIES[platform]:
        shutil.copyfile(run(FC, f"-print-file-name={name}").strip(), lib / name)
    for path in [exe, *lib.iterdir()]:
        path.chmod(0o755)
        if platform == "linux":
            run("patchelf", "--force-rpath", "--set-rpath", "$ORIGIN/../lib", path)
            continue
        for line in run("otool", "-L", path).splitlines()[1:]:
            old = line.split()[0]
            name = Path(old).name
            if name in LIBRARIES[platform]:
                new = f"@loader_path/../lib/{name}"
                run("install_name_tool", "-change", old, new, path)
        run("codesign", "--force", "--sign", "-", path)


def stage(platform, binary, tag, changed):
    for name in ("bin", "lib", "LICENSES"):
        shutil.rmtree(PKG / name, ignore_errors=True)
    exe = PKG / "bin" / ("cfast.exe" if platform == "windows" else "cfast")
    exe.parent.mkdir()
    shutil.copy2(binary, exe)

    licenses = PKG / "LICENSES"
    licenses.mkdir()
    shutil.copy2(ROOT / "licenses" / "CFAST-LICENSE.md", licenses)
    if platform != "windows":
        bundle_libraries(platform, exe)
        for name in ("GPL-3.0.txt", "GCC-exception-3.1.txt", "LGPL-2.1.txt"):
            shutil.copy2(ROOT / "licenses" / name, licenses)
        flags = ", with -O2 replaced by -O0 in the makefile" if changed else ""
        (licenses / "NOTICE").write_text(
            f"cfast_bin/bin/cfast was compiled by cfast-bin on {datetime.date.today()} from\n"
            f"{REPO} ({tag}){flags}.\n\n"
            "cfast_bin/lib/ holds the GCC runtime libraries, with modified load paths:\n"
            "- libgfortran and libgcc_s: GPL-3.0-or-later with the GCC Runtime Library\n"
            "  Exception 3.1 (GPL-3.0.txt, GCC-exception-3.1.txt)\n"
            "- libquadmath: LGPL-2.1-or-later (LGPL-2.1.txt)\n"
            "They are shared libraries and can be replaced by compatible builds. Their\n"
            "source code is part of GCC: https://gcc.gnu.org/releases.html\n"
        )
    return exe


def fetch_verification_cases(ref):
    """Download the NIST verification cases of a tag or nightly build."""
    examples = ROOT / "build" / "examples"
    shutil.rmtree(examples, ignore_errors=True)
    examples.mkdir(parents=True)
    url = f"https://github.com/firemodels/cfast/archive/{ref}.tar.gz"
    with (
        urllib.request.urlopen(url) as response,
        tarfile.open(fileobj=response, mode="r|gz") as tar,
    ):
        for member in tar:
            path = Path(member.name)
            if path.suffix == ".in" and "Verification" in path.parts:
                (examples / path.name).write_bytes(tar.extractfile(member).read())


def macos_minos(path):
    data = path.read_bytes()
    start = 0
    if data[:4] == b"\xca\xfe\xba\xbe":  # universal binary: read its arm64 slice
        slices = [
            struct.unpack_from(">iiI", data, 8 + 20 * i)
            for i in range(struct.unpack_from(">I", data, 4)[0])
        ]
        start = next(offset for cputype, _, offset in slices if cputype == 0x0100000C)
    magic, ncmds = struct.unpack_from("<I12xI", data, start)
    if magic != 0xFEEDFACF:
        sys.exit(f"{path} is not a 64-bit Mach-O file")
    offset = start + 32
    for _ in range(ncmds):
        cmd, size = struct.unpack_from("<II", data, offset)
        if cmd == 0x32:  # LC_BUILD_VERSION
            return struct.unpack_from("<I", data, offset + 12)[0] >> 16
        offset += size
    sys.exit(f"No LC_BUILD_VERSION in {path}")


def wheel_tag(platform, exe):
    files = [exe, *(PKG / "lib").glob("*")]
    if platform == "linux":
        data = b"".join(p.read_bytes() for p in files)
        glibc = max(int(v) for v in re.findall(rb"GLIBC_2\.(\d+)", data))
        return f"manylinux_2_{glibc}_x86_64"
    if platform == "macos":
        return f"macosx_{max(macos_minos(p) for p in files)}_0_arm64"
    return "win_amd64"


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--platform", required=True, choices=("linux", "macos", "windows")
    )
    parser.add_argument("--version", required=True, help="7.7.7, 7.7.7.post1, ...")
    args = parser.parse_args()
    cfast = re.sub(r"\.post\d+$", "", args.version)
    tag, installer, suffix = RELEASES[cfast]

    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        changed = False
        if args.platform == "windows":
            binary = download(tag, installer, tmp)
        else:
            target = {"linux": "gnu_linux", "macos": "gnu_osx"}[args.platform] + suffix
            binary, changed = compile_cfast(args.version, tag, target, tmp)
        exe = stage(args.platform, binary, tag, changed)
    fetch_verification_cases(tag)
    for i in range(2, 7):  # under-ventilated cases that take too long
        (ROOT / "build" / "examples" / f"DOE20{i}.in").unlink(missing_ok=True)
    wheel = wheel_tag(args.platform, exe)
    (PKG / "_version.py").write_text(
        f'__version__ = "{args.version}"\nCFAST_BUILD = "{cfast}"\n'
    )
    (ROOT / ".wheel-tag").write_text(f"{wheel}\n")
    print(f"cfast-bin {args.version}: {wheel}")


if __name__ == "__main__":
    main()

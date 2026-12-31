import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

ROOT = Path(__file__).resolve().parent
BUILD = ROOT / "build"
SOURCES = json.loads((ROOT / "sources.json").read_text())
NDK = "30.0.16248370"
CMAKE = "4.4.5"
ABI = "arm64-v8a"
API = 31
RIME_VERSION = "1.19.1"
LIBRARIES = ("rime", "lua_static", "leveldb", "opencc", "marisa", "yaml-cpp")


def checksum(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def prepare(name, offline):
    source = SOURCES[name]
    digest = source["sha256"]
    archive = BUILD / "downloads" / (name if name.endswith("-license") else f"{name}.tar")
    folder = BUILD / "src" / name
    if not archive.is_file() or checksum(archive) != digest:
        if offline:
            raise SystemExit(f"Missing or invalid cached source: {name}")
        print(f"Downloading {name}", flush=True)
        with TemporaryDirectory(dir=archive.parent) as temporary:
            download = Path(temporary) / archive.name
            subprocess.run(["curl", "-fsSL", "--retry", "3", "--max-time", "600",
                            "-o", download, source["url"]], check=True)
            if checksum(download) != digest:
                raise SystemExit(f"Checksum mismatch: {name}")
            download.replace(archive)
    if name.endswith("-license") or (folder / digest).is_file():
        return
    print(f"Extracting {name}", flush=True)
    with TemporaryDirectory(dir=folder.parent) as temporary:
        staging = Path(temporary) / name
        staging.mkdir()
        command = ["tar", "-xf", archive, "-C", staging, "--strip-components=1"]
        if name == "boost":
            command.extend(["boost_1_90_0/boost", "boost_1_90_0/LICENSE_1_0.txt"])
        subprocess.run(command, check=True)
        (staging / digest).touch()
        if folder.exists():
            shutil.rmtree(folder)
        staging.rename(folder)


def prepare_sources(offline):
    for directory in ("downloads", "src"):
        (BUILD / directory).mkdir(parents=True, exist_ok=True)
    with ThreadPoolExecutor(max_workers=4) as pool:
        list(pool.map(lambda name: prepare(name, offline), SOURCES))
    if f"set(rime_version {RIME_VERSION})" not in (BUILD / "src/librime/CMakeLists.txt").read_text():
        raise SystemExit("Rime version does not match locked source")


def build(sdk, jobs, package, thinlto):
    binaries = sdk / "cmake" / CMAKE / "bin"
    cmake = binaries / "cmake"
    ninja = binaries / "ninja"
    toolchain = sdk / "ndk" / NDK / "build/cmake/android.toolchain.cmake"
    for required in (cmake, ninja, toolchain):
        if not required.is_file():
            raise SystemExit(f"Missing {required}. Install cmake;{CMAKE} and ndk;{NDK} via SDK Manager.")
    native = BUILD / ("native-thinlto" if thinlto else "native")
    subprocess.run([
        cmake, "-S", ROOT, "-B", native, "-G", "Ninja",
        f"-DCMAKE_MAKE_PROGRAM={ninja}", f"-DCMAKE_TOOLCHAIN_FILE={toolchain}",
        f"-DANDROID_ABI={ABI}", f"-DANDROID_PLATFORM=android-{API}",
        f"-DROBIN_THINLTO={'ON' if thinlto else 'OFF'}",
        "-DANDROID_STL=c++_static", "-DCMAKE_BUILD_TYPE=Release", f"-DRIME_VERSION={RIME_VERSION}",
    ], check=True)
    subprocess.run([cmake, "--build", native, "--target", "rime", "--parallel", str(jobs)], check=True)
    subprocess.run([cmake, "--install", native, "--prefix", package], check=True)


def package_licenses(package):
    source = BUILD / "src"
    licenses = package / "assets/licenses"
    licenses.mkdir(parents=True)
    for name in ("librime", "librime-lua", "leveldb", "opencc", "yaml-cpp"):
        shutil.copyfile(source / name / "LICENSE", licenses / f"{name}.txt")
    shutil.copyfile(source / "boost/LICENSE_1_0.txt", licenses / "boost.txt")
    shutil.copyfile(source / "marisa/COPYING.md", licenses / "marisa.txt")
    shutil.copyfile(source / "librime/include/COPYING.darts-clone", licenses / "darts-clone.txt")
    shutil.copyfile(source / "opencc/deps/darts-clone-0.32h/COPYING.md", licenses / "opencc-darts.txt")
    shutil.copyfile(BUILD / "downloads/rapidjson-license", licenses / "rapidjson.txt")
    lua = (source / "lua/src/lua.h").read_text()
    (licenses / "lua.txt").write_text(lua[lua.rindex("/*"):lua.rindex("*/") + 2] + "\n")
    utf8 = (source / "librime/include/utf8.h").read_text()
    (licenses / "utf8cpp.txt").write_text(utf8[:utf8.index("*/") + 2] + "\n")


def package_release(package, thinlto):
    native = package / ABI
    for name in LIBRARIES:
        if not (native / f"lib{name}.a").is_file():
            raise SystemExit(f"Missing library: {name}")
    package_licenses(package)
    metadata = {
        "librime": RIME_VERSION, "abi": ABI, "minSdk": API,
        "ndk": NDK, "cmake": CMAKE, "sources": SOURCES,
    }
    if thinlto:
        metadata["lto"] = "thin"
    (package / "manifest.json").write_text(json.dumps(metadata, indent=2) + "\n")
    dist = ROOT / "dist"
    dist.mkdir(exist_ok=True)
    suffix = "-thinlto" if thinlto else ""
    target = dist / f"robin-rime-{RIME_VERSION}-{ABI}{suffix}.zip"
    with ZipFile(target, "w") as archive:
        for file in sorted(package.rglob("*")):
            if file.is_file():
                entry = ZipInfo(file.relative_to(package).as_posix())
                entry.external_attr = 0o100644 << 16
                archive.writestr(entry, file.read_bytes(), compress_type=ZIP_DEFLATED)
    digest = checksum(target)
    target.with_suffix(".zip.sha256").write_text(f"{digest}  {target.name}\n")
    print(f"{target}\nSHA-256: {digest}")


def main():
    parser = argparse.ArgumentParser(description="Build Robin's static Rime + Lua libraries for Android.")
    default_sdk = Path.home() / ("Library/Android/sdk" if sys.platform == "darwin" else "Android/Sdk")
    parser.add_argument("--sdk", type=Path, default=os.environ.get("ANDROID_HOME", default_sdk))
    parser.add_argument("--offline", action="store_true", help="Use only previously downloaded sources")
    parser.add_argument("--thinlto", action="store_true", help="Build ThinLTO archives for release linking")
    parser.add_argument("-j", "--jobs", type=int, default=min(6, os.cpu_count() or 1))
    args = parser.parse_args()
    if args.jobs < 1:
        parser.error("--jobs must be positive")
    prepare_sources(args.offline)
    with TemporaryDirectory(dir=BUILD) as temporary:
        package = Path(temporary)
        build(args.sdk.resolve(), args.jobs, package, args.thinlto)
        package_release(package, args.thinlto)


if __name__ == "__main__":
    main()

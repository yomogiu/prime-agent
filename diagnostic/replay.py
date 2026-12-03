"""Run the historical staging test independently of the rest of pa-core."""

import hashlib
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import tomllib


TEST = "update::download::tests::stages_and_revalidates_a_release"
CARGO = ["cargo", "+1.98.1"]


def registry_packages(lock):
    with lock.open("rb") as stream:
        packages = tomllib.load(stream)["package"]
    return {
        (p["name"], p["version"], p["source"], p["checksum"])
        for p in packages if "source" in p
    }


def replay(source, work):
    sha = subprocess.check_output(["git", "-C", source, "rev-parse", "HEAD"], text=True).strip()
    if sha != os.environ["SOURCE_SHA"]:
        raise ValueError(f"Unexpected checkout {sha}")
    folders = work / "src" / "update"
    folders.mkdir(parents=True)
    modules = ["download", "install", "release", "version"]
    for name in modules:
        filename = f"{name}.rs"
        original = source / "crates" / "pa-core" / "src" / "update" / filename
        shutil.copyfile(original, folders / filename)
        print(filename, hashlib.sha256(original.read_bytes()).hexdigest(), flush=True)
    (work / "src" / "lib.rs").write_text("pub mod update;\n")
    (folders / "mod.rs").write_text("".join(f"pub mod {m};\n" for m in modules))

    shutil.copyfile(Path(__file__).with_name("Cargo.toml"), work / "Cargo.toml")
    shutil.copyfile(source / "Cargo.lock", work / "Cargo.lock")
    # Cargo prunes workspace members from the copied lock. Verify every
    # external dependency in the result against the original before testing.
    subprocess.run([*CARGO, "tree", "--quiet"], cwd=work, stdout=subprocess.DEVNULL, check=True)
    unexpected = registry_packages(work / "Cargo.lock") - registry_packages(source / "Cargo.lock")
    if unexpected:
        raise ValueError(f"Dependencies absent from historical lock: {sorted(unexpected)}")

    command = [*CARGO, "test", "--locked", "--lib", TEST, "--", "--exact", "--nocapture"]
    print(" ".join(command), flush=True)
    verdict = "NO TEST VERDICT"
    with subprocess.Popen(command, cwd=work, stdout=subprocess.PIPE,
                          stderr=subprocess.STDOUT, text=True, errors="replace") as proc:
        for line in proc.stdout:
            print(line, end="", flush=True)
            match = re.fullmatch(r"test " + re.escape(TEST) + r" \.\.\. (ok|FAILED)", line.strip())
            if match:
                verdict = {"ok": "PASS", "FAILED": "FAIL"}[match[1]]
        status = proc.wait()
    if (verdict == "PASS") != (status == 0):
        verdict = "NO TEST VERDICT"
    message = f"{verdict} | isolated updater | {sha} | {TEST} | cargo exit {status}"
    print(message, flush=True)
    with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as summary:
        print(message, file=summary)
    return 0 if verdict == "PASS" else 1


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(dir=os.environ["RUNNER_TEMP"], ignore_cleanup_errors=True) as temporary:
        sys.exit(replay(Path(sys.argv[1]).resolve(), Path(temporary)))

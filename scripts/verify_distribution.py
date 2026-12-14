"""Validate built artifacts and exercise the installed wheel outside the checkout.

Run after ``python -m build``. Only this project's CLI is executed; the synthetic
skill below is input data. Runtime audit requirements come from pip's complete
installation report in a fresh virtual environment, not a hand-maintained list.
"""
import argparse
from email.parser import BytesParser
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tarfile
import tempfile
import venv
import zipfile


PROJECT = "hermes-skillguard-toolkit"
ROOT = Path(__file__).resolve().parents[1]
GOOD = "---\nname: demo\ndescription: Review a staged skill.\n---\n# Review\n"


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def run(command, cwd, expected=0):
    environment = os.environ.copy()
    environment.update(PYTHONUTF8="1", PYTHONIOENCODING="utf-8")
    result = subprocess.run(
        [str(arg) for arg in command], cwd=cwd, capture_output=True,
        text=True, encoding="utf-8", timeout=180, env=environment,
    )
    require(result.returncode == expected,
            f"Command returned {result.returncode}, expected {expected}: "
            f"{command}\n{result.stdout}\n{result.stderr}")
    return result.stdout


def canonical_name(name):
    return re.sub(r"[-_.]+", "-", name).lower()


def check_artifacts(dist_dir):
    wheels = sorted(dist_dir.glob("*.whl"))
    sdists = sorted(dist_dir.glob("*.tar.gz"))
    require(len(wheels) == len(sdists) == 1,
            "Expected one wheel and one source distribution; use a clean dist directory.")
    with zipfile.ZipFile(wheels[0]) as archive:
        names = set(archive.namelist())
        require({"skillguard/__init__.py", "skillguard/__main__.py"} <= names,
                "Wheel is missing the CLI package.")
        for source in (ROOT / "skillguard").rglob("*.py"):
            name = source.relative_to(ROOT).as_posix()
            require(name in names and archive.read(name) == source.read_bytes(),
                    f"Wheel does not match the current source: {name}")
        metadata_paths = [name for name in names if name.endswith(".dist-info/METADATA")]
        require(len(metadata_paths) == 1, "Expected one wheel metadata file.")
        metadata = BytesParser().parsebytes(archive.read(metadata_paths[0]))
        require(canonical_name(metadata["Name"]) == PROJECT, "Unexpected wheel project.")
        require(metadata["License-Expression"] == "MIT", "Missing SPDX license metadata.")
        prefix = metadata_paths[0].rsplit("/", 1)[0]
        require(f"{prefix}/licenses/LICENSE" in names, "Wheel is missing its license.")
        entry_points = archive.read(f"{prefix}/entry_points.txt").decode("utf-8")
        require("skillguard = skillguard.__main__:main" in entry_points,
                "Wheel is missing the console entry point.")
    with tarfile.open(sdists[0], "r:gz") as archive:
        members = archive.getmembers()
        names = {member.name.split("/", 1)[-1] for member in members if member.isfile()}
        required = {
            "pyproject.toml", "README.md", "LICENSE", "SECURITY.md", "AGENTS.md",
            "skillguard/__main__.py", "tests/test_skillguard.py",
            "scripts/verify_distribution.py",
            *(str(path.relative_to(ROOT).as_posix()) for path in (ROOT / "skills").glob("*/SKILL.md")),
        }
        require(required <= names, f"Source distribution is missing: {sorted(required - names)}")
        require(all(member.isfile() or member.isdir() for member in members),
                "Source distribution contains a link or special file.")
    print(f"Validated wheel and source distribution for {PROJECT} {metadata['Version']}.")
    return wheels[0].resolve()


def smoke_test(wheel, requirements_output):
    with tempfile.TemporaryDirectory(prefix="skillguard-wheel-test-") as temp:
        work = Path(temp).resolve()
        require(not work.is_relative_to(ROOT), "Wheel test must run outside the checkout.")
        environment = work / "venv"
        venv.EnvBuilder(with_pip=True).create(environment)
        scripts = environment / ("Scripts" if os.name == "nt" else "bin")
        python = scripts / ("python.exe" if os.name == "nt" else "python")
        cli = scripts / ("skillguard.exe" if os.name == "nt" else "skillguard")
        install_report = work / "install.json"
        run([python, "-I", "-X", "utf8", "-m", "pip", "install", "--disable-pip-version-check",
             "--ignore-installed", "--report", install_report, wheel], work)
        run([python, "-I", "-X", "utf8", "-m", "pip", "check"], work)
        # Isolated imports cannot succeed by accidentally reading this checkout.
        run([python, "-I", "-X", "utf8", "-c",
             "import sys, skillguard; from pathlib import Path; "
             "from importlib.metadata import version; "
             "assert Path(skillguard.__file__).resolve().is_relative_to(Path(sys.prefix).resolve()); "
             f"assert skillguard.__version__ == version({PROJECT!r})"], work)
        run([cli, "--help"], work)
        bundle = work / "skills"
        skill = bundle / "demo" / "SKILL.md"
        skill.parent.mkdir(parents=True)
        skill.write_text(GOOD, encoding="utf-8")
        report = json.loads(run([cli, "check", bundle, "--strict"], work))
        require(report["skills"] == 1 and report["files"] == 1 and report["findings"] == [],
                "Installed CLI rejected a valid bundle.")
        require(skill.read_text(encoding="utf-8") == GOOD, "Inspection modified the bundle.")
        baseline = work / "baseline.json"
        baseline.write_text(run([cli, "manifest", bundle, "--strict"], work), encoding="utf-8")
        unchanged = json.loads(run([cli, "verify", bundle, baseline, "--strict"], work))
        require(not any(unchanged["changes"].values()), "Unchanged bundle failed verification.")
        skill.write_text(GOOD + "Changed.\n", encoding="utf-8")
        changed = json.loads(run([cli, "verify", bundle, baseline, "--strict"], work, expected=1))
        require(changed["changes"]["changed"] == ["demo/SKILL.md"],
                "Installed CLI did not detect changed content.")
        synthetic = "gh" + "p_" + "X" * 36
        skill.write_text(GOOD + synthetic, encoding="utf-8")
        secret_output = run([cli, "check", bundle, "--strict"], work, expected=1)
        require(synthetic not in secret_output, "Installed CLI exposed a synthetic secret.")
        require(any(item["code"] == "github-token"
                    for item in json.loads(secret_output)["findings"]),
                "Installed CLI missed a synthetic secret.")
        installation = json.loads(install_report.read_text(encoding="utf-8"))
        require(installation.get("version") == "1", "Unsupported pip installation report format.")
        resolved = installation["install"]
        require(any(canonical_name(item["metadata"]["name"]) == PROJECT for item in resolved),
                "Installation report does not contain the built project.")
        dependencies = sorted({
            f"{item['metadata']['name']}=={item['metadata']['version']}"
            for item in resolved
            if canonical_name(item["metadata"]["name"]) != PROJECT
        })
        require(dependencies, "No runtime dependencies collected for auditing.")
        requirements_output.parent.mkdir(parents=True, exist_ok=True)
        requirements_output.write_text(
            "# All resolved runtime dependencies from a clean wheel installation.\n"
            "# The locally built project itself is not a published dependency.\n"
            + "\n".join(dependencies) + "\n", encoding="utf-8")
        print("Installed-wheel smoke checks passed: import, entry point, check, manifest, verify, redaction.")
        print(f"Smoke-test Python: {sys.version.split()[0]}; pip: {installation['pip_version']}")
        print("Resolved runtime dependencies: " + ", ".join(dependencies))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dist-dir", type=Path, default=ROOT / "dist")
    parser.add_argument("--requirements-output", type=Path, default=ROOT / "dist/runtime-requirements.txt")
    args = parser.parse_args()
    smoke_test(check_artifacts(args.dist_dir.resolve()), args.requirements_output.resolve())


if __name__ == "__main__":
    main()

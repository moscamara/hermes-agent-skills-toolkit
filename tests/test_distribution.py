"""Adversarial distribution fixtures are inspected as bytes, never installed."""
import base64
import contextlib
import csv
import gzip
import hashlib
import io
import json
from pathlib import Path
import stat
import struct
import tarfile
import tempfile
import unittest
from unittest.mock import patch
import zipfile
import zlib

from scripts import verify_distribution as verifier


class DistributionTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name) / "project"
        self.root.mkdir()
        for name in verifier.ROOT_FILES:
            (self.root / name).write_text("# Fixture data.\n", encoding="utf-8")
        (self.root / "pyproject.toml").write_text(
            '[build-system]\nrequires = ["setuptools==84.2.1"]\n'
            'build-backend = "setuptools.build_meta"\n'
            '[project]\nname = "hermes-skillguard-toolkit"\nversion = "0.1.3"\n'
            'requires-python = ">=3.11"\ndependencies = ["PyYAML==6.0.4"]\n'
            'readme = "README.md"\nlicense = "MIT"\nlicense-files = ["LICENSE"]\n'
            '[project.scripts]\nskillguard = "skillguard.__main__:main"\n', encoding="utf-8")
        (self.root / "requirements-runtime.txt").write_text(
            "PyYAML==6.0.4 --hash=sha256:" + "a" * 64 + "\n", encoding="utf-8")
        for name in ["skillguard/__init__.py", "skillguard/__main__.py",
                     "skillguard/new_helper.py", "scripts/verify_distribution.py",
                     "scripts/tool_environment.py", "tests/test_tool_environment.py",
                     "tests/test_skillguard.py", "docs/review.md", "skills/demo/SKILL.md"]:
            path = self.root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("# Inert fixture; never executed.\n", encoding="utf-8")
        self.project = verifier.project_config(self.root)
        self.sources = verifier.expected_sources(self.root)
        self.prefix = "hermes_skillguard_toolkit-0.1.3.dist-info"
        self.archive_root = "hermes_skillguard_toolkit-0.1.3"
        self.egg_info = "hermes_skillguard_toolkit.egg-info"
        self.files = {name: body for name, body in self.sources.items() if name.startswith("skillguard/")}
        metadata = (
            "Metadata-Version: 2.4\nName: hermes-skillguard-toolkit\nVersion: 0.1.3\n"
            "Requires-Python: >=3.11\nLicense-Expression: MIT\nLicense-File: LICENSE\n"
            "Requires-Dist: PyYAML==6.0.4\nDescription-Content-Type: text/markdown\n\n"
        ).encode() + self.sources["README.md"]
        self.files.update({
            f"{self.prefix}/METADATA": metadata,
            f"{self.prefix}/WHEEL": b"Wheel-Version: 1.0\nRoot-Is-Purelib: true\nTag: py3-none-any\n",
            f"{self.prefix}/entry_points.txt": b"[console_scripts]\nskillguard = skillguard.__main__:main\n",
            f"{self.prefix}/top_level.txt": b"skillguard\n",
            f"{self.prefix}/licenses/LICENSE": self.sources["LICENSE"],
        })
        self.update_record()
        self.source_archive = dict(self.sources)
        self.source_archive.update({
            "PKG-INFO": metadata,
            "setup.cfg": b"[egg_info]\ntag_build = \ntag_date = 0\n\n",
            f"{self.egg_info}/PKG-INFO": metadata,
            f"{self.egg_info}/dependency_links.txt": b"\n",
            f"{self.egg_info}/entry_points.txt": self.files[f"{self.prefix}/entry_points.txt"],
            f"{self.egg_info}/requires.txt": b"PyYAML==6.0.4\n",
            f"{self.egg_info}/top_level.txt": b"skillguard\n",
            f"{self.egg_info}/SOURCES.txt": b"",
        })
        listed = sorted(set(self.source_archive) - {"PKG-INFO", "setup.cfg"})
        self.source_archive[f"{self.egg_info}/SOURCES.txt"] = ("\n".join(listed) + "\n").encode()

    def update_record(self):
        record_path = f"{self.prefix}/RECORD"
        text = io.StringIO(newline="")
        writer = csv.writer(text, lineterminator="\n")
        for name, body in sorted(self.files.items()):
            if name != record_path:
                digest = base64.urlsafe_b64encode(hashlib.sha256(body).digest()).rstrip(b"=").decode()
                writer.writerow([name, "sha256=" + digest, str(len(body))])
        writer.writerow([record_path, "", ""])
        self.files[record_path] = text.getvalue().encode()

    def wheel_bytes(self, extras=()):
        stream = io.BytesIO()
        with zipfile.ZipFile(stream, "w", compression=zipfile.ZIP_DEFLATED) as archive:
            for name, body in self.files.items():
                archive.writestr(name, body)
            for member, body in extras:
                archive.writestr(member, body)
        return stream.getvalue()

    @staticmethod
    def raw_zip_bytes(name, flags=0):
        # Build inert headers directly: ZipInfo can normalize backslashes or
        # truncate NULs while creating fixtures as well as reading archives.
        body = b"fixture"
        checksum, size = zlib.crc32(body), len(body)
        local = struct.pack(
            "<4s5H3I2H", b"PK\x03\x04", 20, flags, 0, 0, 33,
            checksum, size, size, len(name), 0,
        ) + name + body
        central = struct.pack(
            "<4s6H3I5H2I", b"PK\x01\x02", (3 << 8) | 20, 20, flags,
            0, 0, 33, checksum, size, size, len(name), 0, 0, 0, 0,
            (stat.S_IFREG | 0o600) << 16, 0,
        ) + name
        end = struct.pack("<4s4H2IH", b"PK\x05\x06", 0, 0, 1, 1,
                          len(central), len(local), 0)
        return local + central + end

    def tar_bytes(self, extras=()):
        stream = io.BytesIO()
        with tarfile.open(fileobj=stream, mode="w:gz") as archive:
            directory = tarfile.TarInfo(self.archive_root)
            directory.type = tarfile.DIRTYPE
            archive.addfile(directory)
            for name, body in self.source_archive.items():
                member = tarfile.TarInfo(self.archive_root + "/" + name)
                member.size = len(body)
                archive.addfile(member, io.BytesIO(body))
            for member, body in extras:
                archive.addfile(member, io.BytesIO(body))
        return stream.getvalue()

    def check_wheel(self):
        verifier.validate_wheel(verifier.zip_files(self.wheel_bytes()),
                                self.project, self.sources)

    def check_source_archive(self, data=None):
        files, directories = verifier.tar_files(data or self.tar_bytes(), self.archive_root)
        verifier.validate_sdist(files, directories, self.project, self.sources, self.files, self.prefix)

    def test_valid_distributions_and_new_reviewed_helper(self):
        dist = Path(self.temporary.name) / "dist"
        dist.mkdir()
        wheel = dist / (self.archive_root + "-py3-none-any.whl")
        wheel.write_bytes(self.wheel_bytes())
        (dist / (self.archive_root + ".tar.gz")).write_bytes(self.tar_bytes())
        with patch.object(verifier, "ROOT", self.root), patch.object(
                verifier, "run", side_effect=AssertionError("Validation must never install a fixture")):
            with contextlib.redirect_stdout(io.StringIO()):
                path, digest, snapshot = verifier.check_artifacts(dist)
        self.assertEqual(snapshot, self.sources)
        self.assertEqual(path, wheel.resolve())
        self.assertEqual(digest, hashlib.sha256(wheel.read_bytes()).hexdigest())
        self.assertIn("skillguard/new_helper.py", self.files)
        self.assertIn("scripts/tool_environment.py", self.sources)
        self.assertIn("tests/test_tool_environment.py", self.sources)
        self.assertFalse(any(name.startswith(("scripts/", "tests/")) for name in self.files))

    def test_non_ascii_readme_must_match_the_wheel_exactly(self):
        key = f"{self.prefix}/METADATA"
        readme = "# คู่มือใช้งาน · SkillGuard\n".encode("utf-8")
        self.files[key] = self.files[key].removesuffix(self.sources["README.md"]) + readme
        self.sources["README.md"] = readme
        self.update_record()
        self.check_wheel()
        self.files[key] = self.files[key].replace("คู่มือ".encode(), "แก้ไข".encode())
        self.update_record()
        with self.assertRaisesRegex(RuntimeError, "description"):
            self.check_wheel()

    def test_encoded_metadata_body_is_rejected(self):
        key = f"{self.prefix}/METADATA"
        self.files[key] = self.files[key].replace(
            b"\n\n", b"\nContent-Transfer-Encoding: base64\n\n", 1)
        self.update_record()
        with self.assertRaisesRegex(RuntimeError, "description"):
            self.check_wheel()

    def test_unreviewed_executable_files_are_rejected(self):
        for name in ["extra_payload.pth", "skillguard/hidden.py", "other_package/__init__.py"]:
            with self.subTest(name=name):
                self.files[name] = b"# Inert fixture.\n"
                self.update_record()
                with self.assertRaises(RuntimeError):
                    self.check_wheel()
                del self.files[name]
        self.update_record()

    def test_reviewed_source_bytes_must_match(self):
        self.files["skillguard/new_helper.py"] += b"# Changed content.\n"
        self.update_record()
        with self.assertRaisesRegex(RuntimeError, "reviewed source"):
            self.check_wheel()

    def test_added_runtime_dependency_is_rejected(self):
        key = f"{self.prefix}/METADATA"
        self.files[key] = self.files[key].replace(b"\n\n", b"\nRequires-Dist: unreviewed-example==1.0\n\n", 1)
        self.update_record()
        with self.assertRaisesRegex(RuntimeError, "dependencies"):
            self.check_wheel()

    def test_duplicate_metadata_and_changed_constraints_are_rejected(self):
        key = f"{self.prefix}/METADATA"
        original = self.files[key]
        for modified in [
            original.replace(b"Version: 0.1.3\n", b"Version: 0.1.3\nVersion: 0.1.3\n"),
            original.replace(b"Requires-Python: >=3.11", b"Requires-Python: >=3.8"),
            original.replace(b"License-Expression: MIT", b"License-Expression: Proprietary"),
            original.replace(b"PyYAML==6.0.4", b"PyYAML>=6.0.4"),
        ]:
            with self.subTest(metadata=modified.split(b"\n")[0]):
                self.files[key] = modified
                self.update_record()
                with self.assertRaises(RuntimeError):
                    self.check_wheel()

    def test_extra_entrypoint_and_wheel_tags_are_rejected(self):
        entry = f"{self.prefix}/entry_points.txt"
        self.files[entry] += b"extra = hidden:main\n"
        self.update_record()
        with self.assertRaisesRegex(RuntimeError, "entry points"):
            self.check_wheel()
        self.files[entry] = b"[console_scripts]\nskillguard = skillguard.__main__:main\n"
        self.files[f"{self.prefix}/WHEEL"] = b"Wheel-Version: 1.0\nRoot-Is-Purelib: false\nTag: cp315-none-any\n"
        self.update_record()
        with self.assertRaises(RuntimeError):
            self.check_wheel()

    def test_record_digest_size_and_coverage_are_enforced(self):
        key = f"{self.prefix}/RECORD"
        original = self.files[key]
        for modified in [
            original.replace(b"sha256=", b"sha512=", 1),
            original.replace(b"sha256=", b"sha256=x", 1),
            b"\n".join(original.splitlines()[1:]) + b"\n",
            original + original.splitlines()[0] + b"\n",
            original.replace(b"/RECORD,,", b"/RECORD,,0"),
        ]:
            with self.subTest(record_size=len(modified)):
                self.files[key] = modified
                with self.assertRaisesRegex(RuntimeError, "RECORD"):
                    self.check_wheel()

    def test_zip_duplicate_and_case_colliding_members_are_rejected(self):
        name = "skillguard/__main__.py"
        with self.assertWarns(UserWarning):
            data = self.wheel_bytes([(name, self.files[name])])
        with self.assertRaisesRegex(RuntimeError, "colliding"):
            verifier.zip_files(data)
        with self.assertRaisesRegex(RuntimeError, "colliding"):
            verifier.zip_files(self.wheel_bytes([("skillguard/__MAIN__.py", b"# Fixture\n")]))

    def test_archive_paths_are_portable_and_confined(self):
        names = ["../outside", "/absolute", "a//b", "a\\b", "C:stream", "a/NUL.txt",
                 "a/COM1", "a/LPT¹.txt", "a/trailing.", "a/trailing ", "a/\x1bcontrol",
                 'a/quote".py', "a/question?.py", "a/star*.py", "a/pipe|.py", "a/<angle>.py"]
        for name in names:
            with self.subTest(name=repr(name)):
                with self.assertRaises(RuntimeError):
                    verifier.zip_files(self.raw_zip_bytes(name.encode("utf-8"), 0x800))

    def test_raw_zip_paths_are_rejected_before_host_normalization(self):
        for name in (b"a\\b", b"a\x00hidden"):
            data = self.raw_zip_bytes(name)
            for separator in ("/", "\\"):
                with self.subTest(name=name, separator=separator), patch.object(
                        verifier.zipfile.os, "sep", separator), patch.object(
                        verifier.zipfile, "ZipFile",
                        side_effect=AssertionError("Raw paths must be checked before ZipInfo")):
                    with self.assertRaises(RuntimeError):
                        verifier.zip_files(data)

    def test_raw_zip_filename_encoding_is_respected(self):
        name = "caf\u00e9.py"
        for encoding, flags in (("cp437", 0), ("utf-8", 0x800)):
            with self.subTest(encoding=encoding):
                self.assertEqual(verifier.zip_files(self.raw_zip_bytes(name.encode(encoding), flags)),
                                 {name: b"fixture"})
        with patch.object(verifier.zipfile, "ZipFile",
                          side_effect=AssertionError("Invalid UTF-8 must be rejected before ZipInfo")):
            with self.assertRaisesRegex(RuntimeError, "encoding"):
                verifier.zip_files(self.raw_zip_bytes(b"invalid-\xff.py", 0x800))

    def test_zip_links_and_special_files_are_rejected(self):
        for mode in [stat.S_IFLNK, stat.S_IFIFO, stat.S_IFCHR]:
            with self.subTest(mode=mode):
                member = zipfile.ZipInfo("inert-special")
                member.create_system = 3
                member.external_attr = (mode | 0o600) << 16
                with self.assertRaisesRegex(RuntimeError, "special"):
                    verifier.zip_files(self.wheel_bytes([(member, b"fixture")]))

    def test_zip_size_and_entry_budgets_are_enforced(self):
        data = self.wheel_bytes()
        for name, limit in [("MAX_MEMBER_BYTES", 8), ("MAX_TOTAL_BYTES", 32), ("MAX_MEMBERS", 1)]:
            with self.subTest(limit=name), patch.object(verifier, name, limit):
                with self.assertRaises(RuntimeError):
                    verifier.zip_files(data)

    def test_zip_actual_records_are_bounded_before_zipinfo_allocation(self):
        data = bytearray(self.wheel_bytes())
        end = data.rfind(b"PK\x05\x06")
        # An attacker can understate the EOCD count while keeping many records.
        struct.pack_into("<HH", data, end + 8, 1, 1)
        with patch.object(verifier, "MAX_MEMBERS", 3), patch.object(
                verifier.zipfile, "ZipFile", side_effect=AssertionError("No ZipInfo allocation allowed")):
            with self.assertRaisesRegex(RuntimeError, "Too many"):
                verifier.zip_files(bytes(data))

    def test_zip_trailing_and_inconsistent_directory_data_are_rejected(self):
        original = self.wheel_bytes()
        invalid = bytearray(original)
        end = invalid.rfind(b"PK\x05\x06")
        struct.pack_into("<I", invalid, end + 12, 1)
        for data in [original + b"hidden", bytes(invalid)]:
            with self.subTest(size=len(data)), patch.object(
                    verifier.zipfile, "ZipFile", side_effect=AssertionError("No ZipInfo allocation allowed")):
                with self.assertRaises(RuntimeError):
                    verifier.zip_files(data)

    def test_tar_traversal_and_multiple_roots_are_rejected(self):
        for name in ["../escape", "/absolute", "other-root/extra.txt"]:
            with self.subTest(name=name):
                member = tarfile.TarInfo(name)
                member.size = 1
                with self.assertRaises(RuntimeError):
                    verifier.tar_files(self.tar_bytes([(member, b"x")]), self.archive_root)

    def test_tar_duplicates_links_and_special_files_are_rejected(self):
        for kind in [tarfile.SYMTYPE, tarfile.LNKTYPE, tarfile.FIFOTYPE]:
            with self.subTest(kind=kind):
                member = tarfile.TarInfo(self.archive_root + "/inert-special")
                member.type = kind
                if kind in {tarfile.SYMTYPE, tarfile.LNKTYPE}:
                    member.linkname = "README.md"
                with self.assertRaises(RuntimeError):
                    verifier.tar_files(self.tar_bytes([(member, b"")]), self.archive_root)
        member = tarfile.TarInfo(self.archive_root + "/README.md")
        member.size = 1
        with self.assertRaisesRegex(RuntimeError, "colliding"):
            verifier.tar_files(self.tar_bytes([(member, b"x")]), self.archive_root)

    def test_gzip_budget_is_checked_before_tar_parser(self):
        data = gzip.compress(b"x" * 257)
        with patch.object(verifier, "MAX_TOTAL_BYTES", 256), patch.object(
                verifier.tarfile, "open", side_effect=AssertionError("Tar parser must not see oversized data")):
            with self.assertRaisesRegex(RuntimeError, "expanded byte"):
                verifier.tar_files(data, self.archive_root)

    def test_pax_metadata_is_bounded_before_tarinfo_allocation(self):
        member = tarfile.TarInfo(self.archive_root + "/inert-extra")
        member.pax_headers = {f"key{index}": "value" for index in range(500)}
        data = self.tar_bytes([(member, b"")])
        with patch.object(verifier.tarfile, "open", side_effect=AssertionError("No PAX parser allocation allowed")):
            with self.assertRaisesRegex(RuntimeError, "PAX"):
                verifier.tar_files(data, self.archive_root)
        for key in ["size", "GNU.sparse.size"]:
            member.pax_headers = {key: "999999999999"}
            data = self.tar_bytes([(member, b"")])
            with self.subTest(key=key), patch.object(
                    verifier.tarfile, "open", side_effect=AssertionError("No PAX parser allocation allowed")):
                with self.assertRaisesRegex(RuntimeError, "PAX"):
                    verifier.tar_files(data, self.archive_root)

    def test_small_setuptools_pax_timestamp_is_supported(self):
        member = tarfile.TarInfo(self.archive_root + "/inert-extra")
        member.pax_headers = {"mtime": "1700000000.123456"}
        files, _ = verifier.tar_files(self.tar_bytes([(member, b"")]), self.archive_root)
        self.assertEqual(files["inert-extra"], b"")

    def test_source_content_and_generated_configuration_are_checked(self):
        self.source_archive["docs/review.md"] += b"changed"
        with self.assertRaisesRegex(RuntimeError, "reviewed file"):
            self.check_source_archive()
        self.source_archive["docs/review.md"] = self.sources["docs/review.md"]
        self.source_archive["setup.cfg"] += b"[options]\ninstall_requires = unreviewed-example\n"
        with self.assertRaisesRegex(RuntimeError, "configuration"):
            self.check_source_archive()

    def test_source_manifest_and_unexpected_files_are_rejected(self):
        key = f"{self.egg_info}/SOURCES.txt"
        original = self.source_archive[key]
        self.source_archive[key] += b"../outside\n"
        with self.assertRaisesRegex(RuntimeError, "manifest"):
            self.check_source_archive()
        self.source_archive[key] = original
        self.source_archive["unreviewed-file.txt"] = b"fixture"
        with self.assertRaisesRegex(RuntimeError, "Unexpected"):
            self.check_source_archive()

    def test_archive_disk_budget_and_symlink_are_rejected(self):
        path = Path(self.temporary.name) / "oversized.whl"
        path.write_bytes(b"x" * 11)
        with self.assertRaises(RuntimeError):
            verifier.bounded_file(path, 10)
        link = Path(self.temporary.name) / "linked.whl"
        try:
            link.symlink_to(path)
        except OSError:
            return  # Other tests exercise link archive entries on every OS.
        with self.assertRaises(RuntimeError):
            verifier.bounded_file(link, 100)

    def test_malformed_and_unhashed_locks_are_rejected(self):
        path = self.root / "requirements-invalid.txt"
        for text in [
            "PyYAML==6.0.4\n",
            "PyYAML>=6.0.4 --hash=sha256:" + "a" * 64,
            "PyYAML @ https://example.invalid/pkg.whl --hash=sha256:" + "a" * 64,
            "PyYAML==6.0.4 --hash=sha1:" + "a" * 40,
            "PyYAML==6.0.4 --hash=sha256:" + "a" * 64 + " --extra-index-url https://example.invalid",
            "PyYAML==6.0.4 \\\n",
        ]:
            with self.subTest(requirement=text.split()[0]):
                path.write_text(text, encoding="utf-8")
                with self.assertRaises((RuntimeError, ValueError)):
                    verifier.locked_requirements([path])

    def runtime_report(self):
        return {
            "version": "1", "pip_version": "26.3.1", "install": [{
                "metadata": {"name": "PyYAML", "version": "6.0.4"},
                "download_info": {"archive_info": {"hashes": {"sha256": "a" * 64}}},
            }],
        }

    def test_runtime_report_is_bound_to_hash_lock(self):
        records = verifier.locked_requirements([self.root / "requirements-runtime.txt"])
        report = self.runtime_report()
        self.assertEqual(len(verifier.validate_runtime_report(report, self.project, records)), 1)
        for modification in ["hash", "version", "schema", "missing", "duplicate"]:
            bad = json.loads(json.dumps(report))
            if modification == "hash":
                bad["install"][0]["download_info"]["archive_info"]["hashes"]["sha256"] = "b" * 64
            elif modification == "version":
                bad["install"][0]["metadata"]["version"] = "6.0.3"
            elif modification == "schema":
                bad["version"] = "2"
            elif modification == "missing":
                bad["install"] = []
            else:
                bad["install"] *= 2
            with self.subTest(modification=modification), self.assertRaises(RuntimeError):
                verifier.validate_runtime_report(bad, self.project, records)

    def test_runtime_graph_rejects_missing_and_url_dependencies(self):
        records = verifier.locked_requirements([self.root / "requirements-runtime.txt"])
        for dependency in ["missing-example==1.0", "missing-example @ https://example.invalid/package.whl"]:
            report = self.runtime_report()
            report["install"][0]["metadata"]["requires_dist"] = [dependency]
            with self.subTest(dependency=dependency), self.assertRaises(RuntimeError):
                verifier.validate_runtime_report(report, self.project, records)

    def test_runtime_graph_rejects_unneeded_locked_packages(self):
        path = self.root / "requirements-runtime.txt"
        path.write_text(path.read_text() + "unneeded-example==1.0 --hash=sha256:" + "b" * 64 + "\n")
        records = verifier.locked_requirements([path])
        report = self.runtime_report()
        report["install"].append({
            "metadata": {"name": "unneeded-example", "version": "1.0"},
            "download_info": {"archive_info": {"hashes": {"sha256": "b" * 64}}},
        })
        with self.assertRaisesRegex(RuntimeError, "outside"):
            verifier.validate_runtime_report(report, self.project, records)
        report["install"][0]["metadata"]["requires_dist"] = ["unneeded-example==1.0"]
        self.assertEqual(len(verifier.validate_runtime_report(report, self.project, records)), 2)

    def test_advisory_input_includes_platform_conditional_tools(self):
        path = self.root / "requirements-tools.txt"
        path.write_text("colorama==0.4.6 ; os_name == 'nt' \\\n"
                        "    --hash=sha256:" + "b" * 64 + "\n")
        output = Path(self.temporary.name) / "advisories.txt"
        with contextlib.redirect_stdout(io.StringIO()):
            verifier.write_audit_requirements([path], output)
        self.assertIn("colorama==0.4.6 --hash=sha256:", output.read_text())
        self.assertNotIn("os_name", output.read_text())

    def test_smoke_subprocess_isolates_credentials_and_home(self):
        caller_home = Path(self.temporary.name) / "caller-home"
        caller_home.mkdir()
        (caller_home / ".netrc").write_text("inert credential-file fixture\n")
        sentinel = "synthetic-" + "private-value"
        inherited = {
            "PYTHONPATH": "/unreviewed", "PIP_EXTRA_INDEX_URL": "https://example.invalid",
            "GITHUB_TOKEN": sentinel, "CUSTOM_PRIVATE_VALUE": sentinel,
            "SSH_AUTH_SOCK": sentinel, "HTTPS_PROXY": sentinel,
            "HOME": str(caller_home), "USERPROFILE": str(caller_home),
        }
        homes = []

        def child(command, *, cwd, env, **limits):
            for key in inherited.keys() - {"HOME", "USERPROFILE"}:
                self.assertNotIn(key, env)
            self.assertNotIn(sentinel, repr(env))
            home = Path(env["HOME"])
            homes.append(home)
            self.assertTrue(home.is_dir())
            self.assertNotEqual(home, caller_home)
            self.assertFalse((home / ".netrc").exists())
            self.assertEqual(env["PYTHONIOENCODING"], "utf-8")
            return 0, b"ok", b""

        # A regression must not put real caller credentials into an assertion's
        # failure representation: every supplied value here is synthetic.
        with patch.dict("os.environ", inherited, clear=True), patch.object(verifier, "run_bounded", child):
            self.assertEqual(verifier.run([verifier.sys.executable], self.root), "ok")
        self.assertEqual(len(homes), 1)
        self.assertFalse(homes[0].exists())
        self.assertTrue((caller_home / ".netrc").exists())

    def test_smoke_subprocess_failures_do_not_echo_command_or_output(self):
        sentinel = "gh" + "p_" + "X" * 36
        with patch.object(verifier, "run_bounded", return_value=(2, sentinel.encode(), sentinel.encode())):
            with self.assertRaises(RuntimeError) as failure:
                verifier.run([verifier.sys.executable, sentinel], self.root)
        self.assertNotIn(sentinel, str(failure.exception))

    def test_offline_build_checks_every_wheelhouse_artifact(self):
        wheelhouse = Path(self.temporary.name) / "dependency wheels"
        wheelhouse.mkdir()
        # These are inert hash fixtures. The build subprocess is always mocked.
        artifacts = {"build": ("1.6.1", b"approved build fixture"),
                     "pyyaml": ("6.0.4", b"approved runtime fixture")}
        for name, (version, body) in artifacts.items():
            (wheelhouse / f"{name}-{version}-py3-none-any.whl").write_bytes(body)
            digest = hashlib.sha256(body).hexdigest()
            kind = "build" if name == "build" else "runtime"
            (self.root / f"requirements-{kind}.txt").write_text(
                f"{name}=={version} --hash=sha256:{digest}\n")
        with patch.object(verifier, "ROOT", self.root):
            with patch.dict("os.environ", {"PYTHONPATH": "/unreviewed", "PIP_INDEX_URL": "https://example.invalid"}, clear=True):
                with patch.object(verifier, "run_bounded", return_value=(0, b"", b"")) as build:
                    verifier.build_offline(wheelhouse, Path(self.temporary.name) / "dist")
            environment = build.call_args.kwargs["env"]
            self.assertEqual(environment["PIP_NO_INDEX"], "1")
            self.assertEqual(environment["PIP_FIND_LINKS"], wheelhouse.as_uri())
            self.assertNotIn("PIP_INDEX_URL", environment)
            self.assertNotIn("PYTHONPATH", environment)
            (wheelhouse / "pyyaml-6.0.4-py3-none-any.whl").write_bytes(b"changed content")
            with patch.object(verifier, "run_bounded", return_value=(0, b"", b"")) as build:
                with self.assertRaisesRegex(RuntimeError, "Unreviewed"):
                    verifier.build_offline(wheelhouse, Path(self.temporary.name) / "dist")
            build.assert_not_called()


if __name__ == "__main__":
    unittest.main()

import contextlib
import os
from pathlib import Path
import stat
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from skillguard import filesystem as fs


class FilesystemTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="skillguard-filesystem-test-")
        self.addCleanup(self.temp.cleanup)
        self.base = Path(self.temp.name)
        self.root = self.base / "candidate"
        self.child = self.root / "demo"
        self.child.mkdir(parents=True)
        self.file = self.child / "SKILL.md"
        self.file.write_bytes(b"inside fixture")
        self.outside = self.base / "outside"
        self.outside.mkdir()
        (self.outside / "SKILL.md").write_bytes(b"outside fixture")

    @contextlib.contextmanager
    def walk(self, anchored=None, **options):
        options.setdefault("max_entries", 100)
        if anchored is None:
            with fs.walk_tree(self.root, **options) as entries:
                yield entries
        else:
            if anchored and not fs._supports_anchored_walk():
                self.skipTest("Descriptor-relative traversal unavailable")
            with patch.object(fs, "_supports_anchored_walk", return_value=anchored):
                with fs.walk_tree(self.root, **options) as entries:
                    yield entries

    def read_all(self, anchored=None, **options):
        result = {}
        with self.walk(anchored, **options) as entries:
            for entry in entries:
                if entry.error is None and stat.S_ISREG(entry.info.st_mode):
                    result[entry.relative] = entry.read(100)
        return result

    def link_directory(self, destination, target):
        try:
            destination.symlink_to(target, target_is_directory=True)
        except OSError:
            self.skipTest("Directory symlinks unavailable")

    def test_normal_and_bounded_reads_both_backends(self):
        for anchored in ([False, True] if fs._supports_anchored_walk() else [False]):
            with self.subTest(anchored=anchored), self.walk(anchored) as entries:
                seen = []
                for entry in entries:
                    if entry.name == "SKILL.md":
                        self.assertEqual(entry.read(3), b"insi")
                        self.assertEqual(entry.read(100), b"inside fixture")
                        with self.assertRaises(ValueError):
                            entry.read(-1)
                        seen.append(entry.relative)
                self.assertEqual(seen, ["demo/SKILL.md"])

    def test_capability_detection_uses_all_required_apis(self):
        for name in ("supports_fd", "supports_dir_fd", "supports_follow_symlinks"):
            with self.subTest(capability=name), patch.object(os, name, set()):
                self.assertFalse(fs._supports_anchored_walk())

    def test_static_links_are_not_followed(self):
        self.link_directory(self.root / "linked", self.outside)
        with self.walk() as entries:
            names = []
            for entry in entries:
                names.append(entry.relative)
                if entry.name == "linked":
                    self.assertTrue(fs.is_link(entry.info))
                    with self.assertRaises(fs.UnsafeFileError):
                        entry.read(100)
            self.assertNotIn("linked/SKILL.md", names)

    def test_root_link_rejected_before_resolution(self):
        alias = self.base / "alias"
        self.link_directory(alias, self.root)
        with self.assertRaises(ValueError), fs.walk_tree(alias, max_entries=100) as entries:
            list(entries)

    def test_authoritative_hardlink_rejection(self):
        try:
            os.link(self.file, self.child / "linked.txt")
        except OSError:
            self.skipTest("Hard links unavailable")
        for anchored in ([False, True] if fs._supports_anchored_walk() else [False]):
            with self.subTest(anchored=anchored), self.walk(anchored) as entries:
                for entry in entries:
                    if entry.name == "linked.txt":
                        with self.assertRaises(fs.UnsafeFileError):
                            entry.read(100)

    def test_fifo_rejected_without_opening(self):
        if not hasattr(os, "mkfifo"):
            self.skipTest("FIFOs unavailable")
        os.mkfifo(self.root / "pipe")
        original = fs._open
        def checked_open(path, *args, **kwargs):
            self.assertNotEqual(Path(path).name, "pipe")
            return original(path, *args, **kwargs)
        with patch.object(fs, "_open", checked_open), self.walk() as entries:
            for entry in entries:
                if entry.name == "pipe":
                    with self.assertRaises(fs.UnsafeFileError):
                        entry.read(100)

    def test_unsafe_and_excluded_directories_are_not_entered(self):
        for name in ("unsafe", "excluded"):
            (self.root / name).mkdir()
            (self.root / name / "unvisited.txt").write_text("fixture")
        with self.walk(skip_dirs={"excluded"},
                       path_filter=lambda value: not value.startswith("unsafe")) as entries:
            found = {entry.relative: entry.error for entry in entries}
        self.assertEqual(found["unsafe"], "unsafe-path")
        self.assertIsNone(found["excluded"])
        self.assertNotIn("unsafe/unvisited.txt", found)
        self.assertNotIn("excluded/unvisited.txt", found)

    def test_entry_and_depth_budgets_fail_closed(self):
        for number in range(8):
            (self.root / f"file-{number}.txt").write_text("fixture")
        with self.assertRaises(fs.TraversalError) as error:
            self.read_all(max_entries=3)
        self.assertEqual(error.exception.code, "entry-limit")
        (self.child / "deeper").mkdir()
        with self.assertRaises(fs.TraversalError) as error:
            self.read_all(max_depth=1)
        self.assertEqual(error.exception.code, "depth-limit")

    def test_cross_device_entry_rejected(self):
        original = fs._Directory.stat_child
        def changed_device(directory, name):
            info = original(directory, name)
            if name != "demo":
                return info
            values = {key: getattr(info, key) for key in dir(info) if key.startswith("st_")}
            values["st_dev"] += 1
            return SimpleNamespace(**values)
        with patch.object(fs._Directory, "stat_child", changed_device):
            with self.assertRaises(fs.TraversalError) as error:
                self.read_all()
        self.assertEqual(error.exception.code, "cross-device")

    def test_missing_identity_never_matches_zero_to_zero(self):
        original = fs._Directory.stat_child
        def missing_identity(directory, name):
            info = original(directory, name)
            if name != "SKILL.md":
                return info
            values = {key: getattr(info, key) for key in dir(info) if key.startswith("st_")}
            values["st_ino"] = 0
            return SimpleNamespace(**values)
        with patch.object(fs._Directory, "stat_child", missing_identity):
            with self.assertRaises(fs.FileChangedError):
                self.read_all(False)

    def test_direct_reader_is_bounded_and_never_enumerates_siblings(self):
        with patch.object(fs, "_scandir", side_effect=AssertionError("Unexpected enumeration")):
            for anchored in ([False, True] if fs._supports_anchored_walk() else [False]):
                with self.subTest(anchored=anchored), \
                        patch.object(fs, "_supports_anchored_walk", return_value=anchored):
                    self.assertEqual(fs.read_regular_file(self.file, 3), b"insi")
                    self.assertEqual(fs.read_regular_file(self.file, 100), b"inside fixture")

    @contextlib.contextmanager
    def windows_file_metadata(self, *, path_change=None, handle_change=None,
                              birthtime=True, handle_ctime=200, windows=True):
        original_path, original_handle = fs._Directory.stat_child, fs._fstat
        calls = {"path": 0, "handle": 0}

        def metadata(info, source):
            if not stat.S_ISREG(info.st_mode):
                return info
            calls[source] += 1
            values = {name: getattr(info, name) for name in dir(info)
                      if name.startswith("st_")}
            values.pop("st_birthtime_ns", None)
            values["st_ctime_ns"] = 100 if source == "path" else handle_ctime
            if birthtime:
                values["st_birthtime_ns"] = 100
            change = path_change if source == "path" else handle_change
            if change is not None:
                change(values, calls[source])
            return SimpleNamespace(**values)

        def path_stat(directory, name):
            return metadata(original_path(directory, name), "path")

        def handle_stat(fd):
            return metadata(original_handle(fd), "handle")

        with patch.object(fs, "_WINDOWS_STAT", windows), \
                patch.object(fs, "_supports_anchored_walk", return_value=False), \
                patch.object(fs._Directory, "stat_child", path_stat), \
                patch.object(fs, "_fstat", handle_stat):
            yield calls

    def test_windows_cross_api_creation_and_change_times_can_differ(self):
        with self.windows_file_metadata() as calls:
            self.assertEqual(fs.read_regular_file(self.file, 100), b"inside fixture")
        self.assertEqual(calls, {"path": 3, "handle": 2})

    def test_windows_descriptor_ctime_change_still_rejected(self):
        def change(values, number):
            if number == 2:
                values["st_ctime_ns"] += 1
        with self.windows_file_metadata(handle_change=change):
            with self.assertRaises(fs.FileChangedError):
                fs.read_regular_file(self.file, 100)

    def test_windows_path_ctime_change_still_rejected(self):
        def change(values, number):
            if number == 3:
                values["st_ctime_ns"] += 1
        with self.windows_file_metadata(path_change=change):
            with self.assertRaises(fs.FileChangedError):
                fs.read_regular_file(self.file, 100)

    def test_windows_without_birthtime_retains_strict_ctime_check(self):
        with self.windows_file_metadata(birthtime=False, handle_ctime=100):
            self.assertEqual(fs.read_regular_file(self.file, 100), b"inside fixture")
        with self.windows_file_metadata(birthtime=False):
            with self.assertRaises(fs.FileChangedError):
                fs.read_regular_file(self.file, 100)

    def test_windows_compatible_comparison_keeps_other_guards(self):
        changes = [
            ("st_ino", 0), ("st_nlink", 2), ("st_size", 999),
            ("st_mtime_ns", -999), ("st_birthtime_ns", 101),
            ("st_birthtime_ns", None), ("st_birthtime_ns", "missing"),
        ]
        for field, value in changes:
            def change(values, number):
                if value == "missing":
                    values.pop(field)
                else:
                    values[field] = value
            with self.subTest(field=field, value=value), \
                    self.windows_file_metadata(handle_change=change, handle_ctime=100):
                with self.assertRaises((fs.FileChangedError, fs.UnsafeFileError)):
                    fs.read_regular_file(self.file, 100)

    def test_non_windows_cross_api_ctime_comparison_remains_strict(self):
        with self.windows_file_metadata(windows=False):
            with self.assertRaises(fs.FileChangedError):
                fs.read_regular_file(self.file, 100)

    def test_direct_reader_rejects_hardlinks(self):
        try:
            os.link(self.file, self.base / "linked-file")
        except OSError:
            self.skipTest("Hard links unavailable")
        with self.assertRaises(fs.UnsafeFileError):
            fs.read_regular_file(self.file, 100)

    def test_direct_reader_rejects_symlink_parent(self):
        alias = self.base / "alias"
        self.link_directory(alias, self.child)
        with self.assertRaises(fs.TraversalError):
            fs.read_regular_file(alias / "SKILL.md", 100)

    def test_direct_reader_replacement_at_open_is_rejected(self):
        original = fs._open
        replaced = []
        def replace_before_open(path, flags, **kwargs):
            if Path(path).name == "SKILL.md" and not replaced:
                self.file.rename(self.child / "original-file")
                self.file.write_bytes(b"outside fixture")
                replaced.append(True)
            return original(path, flags, **kwargs)
        with patch.object(fs, "_open", replace_before_open):
            with self.assertRaises((fs.FileChangedError, fs.TraversalError)):
                fs.read_regular_file(self.file, 100)
        self.assertTrue(replaced)

    def _assert_root_swap_rejected(self, anchored):
        probe = self.base / "probe"
        self.link_directory(probe, self.outside)
        probe.unlink()
        original = fs._scandir
        swapped = []
        def swap_before_scandir(path):
            if not swapped:
                self.root.rename(self.base / "original-root")
                self.root.symlink_to(self.outside, target_is_directory=True)
                swapped.append(True)
            return original(path)
        with patch.object(fs, "_scandir", swap_before_scandir):
            with self.assertRaises(fs.TraversalError):
                self.read_all(anchored)
        self.assertTrue(swapped)

    def test_anchored_root_swap_rejected(self):
        self._assert_root_swap_rejected(True)

    def test_portable_root_swap_rejected(self):
        self._assert_root_swap_rejected(False)

    def _swap_child(self):
        try:
            self.child.rename(self.base / "original-child")
            self.child.symlink_to(self.outside, target_is_directory=True)
        except OSError:
            self.skipTest("Open directory replacement unavailable on this platform")

    def test_anchored_child_swap_before_open_rejected(self):
        if not fs._supports_anchored_walk():
            self.skipTest("Descriptor-relative traversal unavailable")
        original = fs._open
        swapped = []
        def swap_before_open(path, flags, **kwargs):
            if path == "demo" and not swapped:
                self._swap_child()
                swapped.append(True)
            return original(path, flags, **kwargs)
        with patch.object(fs, "_open", swap_before_open):
            with self.assertRaises(fs.TraversalError):
                self.read_all(True)
        self.assertTrue(swapped)

    def test_portable_child_swap_before_scandir_rejected(self):
        probe = self.base / "probe"
        self.link_directory(probe, self.outside)
        probe.unlink()
        original = fs._scandir
        swapped = []
        def swap_before_scandir(path):
            if Path(path) == self.child and not swapped:
                self._swap_child()
                swapped.append(True)
            return original(path)
        with patch.object(fs, "_scandir", swap_before_scandir):
            with self.assertRaises(fs.TraversalError):
                self.read_all(False)
        self.assertTrue(swapped)

    def _assert_parent_swap_at_file_open_rejected(self, anchored):
        probe = self.base / "probe"
        self.link_directory(probe, self.outside)
        probe.unlink()
        original = fs._open
        swapped = []
        opened_file_ids = []
        outside_id = (self.outside / "SKILL.md").stat().st_ino
        def swap_before_open(path, flags, **kwargs):
            is_file = Path(path).name == "SKILL.md"
            if is_file and not swapped:
                self._swap_child()
                swapped.append(True)
            fd = original(path, flags, **kwargs)
            if is_file:
                opened_file_ids.append(os.fstat(fd).st_ino)
            return fd
        with patch.object(fs, "_open", swap_before_open):
            with self.assertRaises((fs.TraversalError, fs.FileChangedError)):
                self.read_all(anchored)
        self.assertTrue(swapped)
        if anchored:
            self.assertNotIn(outside_id, opened_file_ids)

    def test_anchored_parent_swap_cannot_redirect_file_open(self):
        self._assert_parent_swap_at_file_open_rejected(True)

    def test_portable_parent_swap_rejected_before_read(self):
        self._assert_parent_swap_at_file_open_rejected(False)

    def test_file_replacement_after_yield_rejected(self):
        with self.walk() as entries:
            for entry in entries:
                if entry.name != "SKILL.md":
                    continue
                self.file.unlink()
                self.file.write_bytes(b"replacement")
                with self.assertRaises((fs.FileChangedError, fs.TraversalError)):
                    entry.read(100)
                break

    def test_hardlink_created_during_read_rejected(self):
        original = fs._fstat
        regular_calls = []
        def add_link_before_final_stat(fd):
            info = original(fd)
            if stat.S_ISREG(info.st_mode):
                regular_calls.append(True)
                if len(regular_calls) == 2:
                    try:
                        os.link(self.file, self.base / "new-link")
                    except OSError:
                        self.skipTest("Hard links unavailable")
                    return original(fd)
            return info
        with patch.object(fs, "_fstat", add_link_before_final_stat):
            with self.assertRaises(fs.UnsafeFileError):
                self.read_all()

    def test_posix_same_size_rewrite_with_restored_mtime_rejected(self):
        if not fs._supports_anchored_walk():
            self.skipTest("POSIX metadata change-time semantics unavailable")
        original = fs._fstat
        before = self.file.stat()
        regular_calls = []
        def rewrite_before_final_stat(fd):
            info = original(fd)
            if stat.S_ISREG(info.st_mode):
                regular_calls.append(True)
                if len(regular_calls) == 2:
                    self.file.write_bytes(b"INSIDE FIXTURE")
                    os.utime(self.file, ns=(before.st_atime_ns, before.st_mtime_ns))
                    changed = original(fd)
                    if changed.st_ctime_ns == before.st_ctime_ns:
                        self.skipTest("Filesystem change-time resolution cannot distinguish rewrite")
                    return changed
            return info
        with patch.object(fs, "_fstat", rewrite_before_final_stat):
            with self.assertRaises(fs.FileChangedError):
                self.read_all(True)

    def test_borrowed_reader_expires(self):
        saved = None
        with self.walk() as entries:
            for entry in entries:
                if entry.name == "SKILL.md":
                    saved = entry
                    break
        self.assertIsNotNone(saved)
        with self.assertRaises(fs.FileChangedError):
            saved.read(100)

    def test_descriptor_and_iterator_cleanup_and_wide_tree_bound(self):
        for number in range(40):
            (self.root / f"directory-{number}").mkdir()
        original_open, original_close, original_scandir = fs._open, fs._close, fs._scandir
        descriptors, iterators, peak = set(), set(), [0]
        def tracked_open(*args, **kwargs):
            fd = original_open(*args, **kwargs)
            descriptors.add(fd)
            peak[0] = max(peak[0], len(descriptors))
            return fd
        def tracked_close(fd):
            try:
                return original_close(fd)
            finally:
                descriptors.discard(fd)
        class TrackedIterator:
            def __init__(self, value):
                self.value = value
                iterators.add(id(self))
            def __next__(self):
                return next(self.value)
            def close(self):
                try:
                    return self.value.close()
                finally:
                    iterators.discard(id(self))
        def tracked_scandir(*args, **kwargs):
            return TrackedIterator(original_scandir(*args, **kwargs))
        with patch.object(fs, "_open", tracked_open), patch.object(fs, "_close", tracked_close), \
                patch.object(fs, "_scandir", tracked_scandir):
            self.read_all()
            self.assertLessEqual(peak[0], 3)
            self.assertEqual(descriptors, set())
            self.assertEqual(iterators, set())
            with self.walk() as entries:
                for entry in entries:
                    if entry.name == "SKILL.md":
                        entry.read(1)
                        break
            self.assertEqual(descriptors, set())
            self.assertEqual(iterators, set())
            with self.assertRaises(RuntimeError), self.walk() as entries:
                next(entries)
                raise RuntimeError("synthetic caller failure")
            self.assertEqual(descriptors, set())
            self.assertEqual(iterators, set())
            with self.assertRaises(fs.TraversalError):
                self.read_all(max_entries=1)
            self.assertEqual(descriptors, set())
            self.assertEqual(iterators, set())
            class BrokenReader:
                def __enter__(self):
                    return self
                def __exit__(self, *args):
                    return False
                def read(self, limit):
                    raise OSError("Synthetic read failure")
            with patch.object(os, "fdopen", return_value=BrokenReader()):
                with self.assertRaises(fs.FileChangedError):
                    self.read_all()
            self.assertEqual(descriptors, set())
            self.assertEqual(iterators, set())

    def test_actual_fd_bound_includes_scandir_duplicates(self):
        fd_directory = Path("/proc/self/fd")
        if not fd_directory.is_dir() or not fs._supports_anchored_walk():
            self.skipTest("Linux descriptor accounting unavailable")
        nested = self.root
        depth = 8
        for number in range(depth):
            nested = nested / f"level-{number}"
            nested.mkdir()
        (nested / "leaf.txt").write_bytes(b"fixture")
        baseline = len(os.listdir(fd_directory))
        peak = [baseline]
        original = fs._open
        def measured_open(*args, **kwargs):
            fd = original(*args, **kwargs)
            peak[0] = max(peak[0], len(os.listdir(fd_directory)))
            return fd
        with patch.object(fs, "_open", measured_open):
            self.read_all(True, max_depth=depth)
        self.assertLessEqual(peak[0], baseline + 2 * (depth + 1) + 1)
        self.assertEqual(len(os.listdir(fd_directory)), baseline)
        with self.assertRaises(fs.TraversalError):
            self.read_all(True, max_depth=depth - 1)
        self.assertEqual(len(os.listdir(fd_directory)), baseline)


if __name__ == "__main__":
    unittest.main()

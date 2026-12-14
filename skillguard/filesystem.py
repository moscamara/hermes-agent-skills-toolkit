"""Bounded, non-executing filesystem traversal for staged skill inspection.

On capable platforms every child lookup is relative to an already-open directory
descriptor. The portable backend detects observed path/metadata changes, but it
cannot make pathname operations atomic. Neither backend is a filesystem snapshot
or a sandbox for hostile mounts/filesystems.
"""
from contextlib import contextmanager
from dataclasses import dataclass, field
import os
from pathlib import Path
import stat


# Keep test injection separate from platform capability detection.
_open = os.open
_stat = os.stat
_fstat = os.fstat
_scandir = os.scandir
_close = os.close
_WINDOWS_STAT = os.name == "nt"


class UnsafeFileError(ValueError):
    """An entry is a link/special file or has multiple links."""


class FileChangedError(ValueError):
    """A file identity or its metadata cannot be verified as unchanged."""


class TraversalError(ValueError):
    """A redacted traversal failure with a stable machine-readable code."""

    def __init__(self, code):
        super().__init__("Inspection could not safely continue.")
        self.code = code


def is_link(info):
    return stat.S_ISLNK(info.st_mode) or bool(
        getattr(info, "st_file_attributes", 0)
        & getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0)
    )


def _supports_anchored_walk():
    return (
        os.open in os.supports_dir_fd
        and os.stat in os.supports_dir_fd
        and os.stat in os.supports_follow_symlinks
        and os.scandir in os.supports_fd
        and hasattr(os, "O_DIRECTORY")
        and hasattr(os, "O_NOFOLLOW")
    )


def _identity(info):
    device, inode = getattr(info, "st_dev", None), getattr(info, "st_ino", None)
    # In particular, do not treat Windows DirEntry's missing (zero) identity as
    # a successful match. All entry metadata below uses authoritative stat calls.
    if type(device) is not int or device < 0 or type(inode) is not int or inode <= 0:
        raise FileChangedError("File identity is unavailable.")
    return device, inode, stat.S_IFMT(info.st_mode)


def _stamp(info):
    values = tuple(getattr(info, name, None) for name in
                   ("st_size", "st_mtime_ns", "st_ctime_ns", "st_nlink"))
    if any(type(value) is not int for value in values) or values[-1] < 1:
        raise FileChangedError("File metadata is unavailable.")
    if hasattr(info, "st_birthtime_ns"):
        birthtime = info.st_birthtime_ns
        if type(birthtime) is not int:
            raise FileChangedError("File metadata is unavailable.")
        values += (birthtime,)
    return _identity(info) + values


def _same_file_snapshot(path_info, opened_info):
    path_stamp, opened_stamp = _stamp(path_info), _stamp(opened_info)
    if (_WINDOWS_STAT and hasattr(path_info, "st_birthtime_ns")
            and hasattr(opened_info, "st_birthtime_ns")):
        # CPython Windows stat/lstat can report creation time as ctime while
        # fstat reports change time (python/cpython#157671). Only cross-API
        # comparisons omit ctime; identity, size, mtime, nlink and birthtime
        # still match. Same-API comparisons retain every stamp field.
        return path_stamp[:5] + path_stamp[6:] == opened_stamp[:5] + opened_stamp[6:]
    # Older Windows without birthtime and all other platforms remain strict.
    # A one-sided missing birthtime also cannot match the full stamp.
    return path_stamp == opened_stamp


def _require_regular(info):
    if is_link(info) or not stat.S_ISREG(info.st_mode) or info.st_nlink > 1:
        raise UnsafeFileError("Unsafe file.")
    _stamp(info)


def _file_flags():
    return (os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0)
            | getattr(os, "O_NONBLOCK", 0) | getattr(os, "O_BINARY", 0)
            | getattr(os, "O_CLOEXEC", 0))


@dataclass
class _Directory:
    path: Path
    relative: str
    info: os.stat_result
    anchored: bool
    parent: object = None
    fd: object = None
    iterator: object = None

    def close(self):
        try:
            if self.iterator is not None:
                self.iterator.close()
        finally:
            self.iterator = None
            if self.fd is not None:
                fd, self.fd = self.fd, None
                _close(fd)

    def stat_child(self, name):
        if self.anchored:
            return _stat(name, dir_fd=self.fd, follow_symlinks=False)
        return (self.path / name).lstat()

    def _verify_one(self):
        try:
            if self.anchored:
                current = _fstat(self.fd)
                visible = (self.path.lstat() if self.parent is None
                           else self.parent.stat_child(self.path.name))
                if is_link(visible) or _identity(visible) != _identity(self.info):
                    raise TraversalError("directory-changed")
            else:
                current = self.path.lstat()
            if (is_link(current) or not stat.S_ISDIR(current.st_mode)
                    or _stamp(current) != _stamp(self.info)):
                raise TraversalError("directory-changed")
        except (OSError, FileChangedError):
            raise TraversalError("directory-changed") from None

    def verify(self):
        if self.anchored:
            self._verify_one()
        else:
            # A changed ancestor redirects every descendant pathname operation.
            # Check all known ancestors around portable operations, not just the
            # final path component. This is detection, not an atomic guarantee.
            current = self
            while current is not None:
                current._verify_one()
                current = current.parent


def _open_directory(path, relative, expected, anchored, parent=None, *, enumerate_entries=True):
    frame = _Directory(path, relative, expected, anchored, parent)
    try:
        if is_link(expected) or not stat.S_ISDIR(expected.st_mode):
            raise TraversalError("directory-changed")
        _stamp(expected)
        if parent is not None:
            parent.verify()
        if anchored:
            flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | getattr(os, "O_CLOEXEC", 0)
            frame.fd = (_open(path, flags) if parent is None
                        else _open(path.name, flags, dir_fd=parent.fd))
            opened = _fstat(frame.fd)
            if is_link(opened) or _stamp(opened) != _stamp(expected):
                raise TraversalError("directory-changed")
            if enumerate_entries:
                frame.iterator = _scandir(frame.fd)
        elif enumerate_entries:
            frame.iterator = _scandir(path)
        frame.verify()
        if parent is not None:
            parent.verify()
        return frame
    except (OSError, FileChangedError):
        frame.close()
        raise TraversalError("walk-error") from None
    except BaseException:
        frame.close()
        raise


@dataclass
class Entry:
    """Metadata and a bounded reader, valid only until traversal advances."""
    relative: str
    name: str
    info: object
    error: object = None
    _directory: object = field(default=None, repr=False)
    _active: bool = field(default=True, repr=False)

    def read(self, maximum):
        if not self._active or self.error is not None or self._directory is None:
            raise FileChangedError("Entry is no longer available.")
        if type(maximum) is not int or maximum < 0:
            raise ValueError("Read limit must be a nonnegative integer.")
        parent = self._directory
        fd = None
        try:
            parent.verify()
            before = parent.stat_child(self.name)
            _require_regular(before)
            if _stamp(before) != _stamp(self.info):
                raise FileChangedError("File changed during inspection.")
            if parent.anchored:
                fd = _open(self.name, _file_flags(), dir_fd=parent.fd)
            else:
                fd = _open(parent.path / self.name, _file_flags())
            opened = _fstat(fd)
            _require_regular(opened)
            if not _same_file_snapshot(before, opened):
                raise FileChangedError("File changed during inspection.")
            # Detect an observed portable ancestor replacement before reading.
            parent.verify()
            with os.fdopen(fd, "rb", closefd=False) as stream:
                data = stream.read(maximum + 1)
            final = _fstat(fd)
            _require_regular(final)
            if _stamp(final) != _stamp(opened):
                raise FileChangedError("File changed during inspection.")
            visible = parent.stat_child(self.name)
            _require_regular(visible)
            if (_stamp(visible) != _stamp(before)
                    or not _same_file_snapshot(visible, final)):
                raise FileChangedError("File changed during inspection.")
            parent.verify()
            return data
        except OSError:
            raise FileChangedError("Could not safely read file.") from None
        finally:
            if fd is not None:
                _close(fd)


def read_regular_file(path, maximum):
    """Read one file through a verified parent; do not enumerate its siblings.

    The direct parent must be a real directory, with trusted ancestors. This
    deliberately applies the same conservative checks as candidate-file reads.
    """
    path = Path(path)
    if not path.is_absolute():
        path = Path.cwd() / path
    directory = None
    entry = None
    try:
        info = path.parent.lstat()
        directory = _open_directory(path.parent, "", info, _supports_anchored_walk(),
                                    enumerate_entries=False)
        info = directory.stat_child(path.name)
        if info.st_dev != directory.info.st_dev:
            raise TraversalError("cross-device")
        entry = Entry(path.name, path.name, info, _directory=directory)
        return entry.read(maximum)
    except OSError:
        raise FileChangedError("Could not safely read file.") from None
    finally:
        if entry is not None:
            entry._active = False
        if directory is not None:
            directory.close()


def _walk(root, max_entries, max_depth, skip_dirs, path_filter):
    root = Path(root)
    # Preserve OS pathname semantics (including '..' after an ancestor link).
    # Do not resolve away a root link before obtaining/verifying its descriptor.
    if not root.is_absolute():
        root = Path.cwd() / root
    try:
        info = root.lstat()
    except OSError:
        raise ValueError("Could not inspect the root directory.") from None
    if is_link(info) or not stat.S_ISDIR(info.st_mode):
        raise ValueError("Root must be a real directory.")
    anchored = _supports_anchored_walk()
    frames = []
    count = 0
    try:
        frames.append(_open_directory(root, "", info, anchored))
        while frames:
            current = frames[-1]
            current.verify()
            try:
                item = next(current.iterator)
            except StopIteration:
                current.verify()
                frames.pop().close()
                continue
            except OSError:
                raise TraversalError("walk-error") from None
            count += 1
            if count > max_entries:
                raise TraversalError("entry-limit")
            name = item.name
            relative = current.relative + "/" + name if current.relative else name
            error, entry_info = None, None
            if not path_filter(relative):
                error = "unsafe-path"
            else:
                try:
                    entry_info = current.stat_child(name)
                except OSError:
                    error = "read-error"
                if entry_info is not None and entry_info.st_dev != info.st_dev:
                    raise TraversalError("cross-device")
            current.verify()
            entry = Entry(relative, name, entry_info, error, current)
            try:
                yield entry
            finally:
                entry._active = False
            current.verify()
            if (error is None and stat.S_ISDIR(entry_info.st_mode)
                    and not is_link(entry_info) and name not in skip_dirs):
                if len(frames) > max_depth:
                    raise TraversalError("depth-limit")
                frames.append(_open_directory(current.path / name, relative,
                                              entry_info, anchored, current))
    finally:
        cleanup_error = None
        while frames:
            try:
                frames.pop().close()
            except OSError as error:
                cleanup_error = error
        if cleanup_error is not None:
            raise TraversalError("walk-error") from None


@contextmanager
def walk_tree(root, *, max_entries, max_depth=64, skip_dirs=frozenset(),
              path_filter=lambda relative: True):
    """Yield entries with bounded DFS descriptors and guaranteed early cleanup.

    At most ``max_depth + 1`` traversal frames are open concurrently; wide trees
    do not retain a handle for every queued directory. Each anchored frame owns
    one descriptor and one scandir iterator (which may duplicate that descriptor).
    File reads add one descriptor temporarily. Use the context manager even when
    stopping early.
    """
    if type(max_entries) is not int or max_entries < 0:
        raise ValueError("Entry limit must be a nonnegative integer.")
    if type(max_depth) is not int or max_depth < 0:
        raise ValueError("Depth limit must be a nonnegative integer.")
    iterator = _walk(root, max_entries, max_depth, skip_dirs, path_filter)
    try:
        yield iterator
    finally:
        iterator.close()

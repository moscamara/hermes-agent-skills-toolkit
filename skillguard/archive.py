"""Read a deliberately limited ZIP subset as data. Never extract or import files.

Bound and count actual directory records before allocating per-entry state.
Require one unambiguous file tree and exact agreement between central and
local records. A member's *actual* expansion is capped, even for forged sizes.
"""
from contextlib import contextmanager
from dataclasses import dataclass
import stat
import struct
from types import SimpleNamespace
import unicodedata
import zlib

from .filesystem import TraversalError, read_regular_file
from .policy import private_component, safe_relative


MAX_ARCHIVE_BYTES = 34_000_000
END = struct.Struct('<4s4H2IH')
CENTRAL = struct.Struct('<4s6H3I5H2I')
LOCAL = struct.Struct('<4s5H3I2H')
DESCRIPTOR = struct.Struct('<III')
MESSAGES = {
    'archive-format': 'Invalid or unsupported ZIP. Use an unencrypted, single-volume stored or deflated archive.',
    'archive-path': 'ZIP path is unsafe, ambiguous or contains a potential secret. Member name withheld.',
    'archive-type': 'ZIP contains a link or special file.',
    'archive-size': 'ZIP exceeds a compressed, per-file or total expansion limit. Split the archive.',
    'archive-data': 'ZIP content, expanded size or checksum differs from its header.',
}


def _require(ok, code='archive-format'):
    if not ok:
        raise TraversalError(code)


def _extra(data):
    # Timestamps, Unix ownership and NTFS metadata are never applied. Reject
    # ZIP64, alternate names and extensions that could change interpretation.
    _require(len(data) <= 4096)
    pos = 0
    while pos < len(data):
        kind, length = struct.unpack_from('<HH', data, pos)
        _require(kind in {0x5455, 0x5855, 0x7855, 0x7875, 0x000A, 0xCAFE})
        pos += 4 + length
    _require(pos == len(data))


@dataclass
class _Member:
    relative: str
    directory: bool
    compressed: memoryview
    method: int
    size: int
    crc: int
    error: str | None = None

    @property
    def name(self):
        return self.relative.rsplit('/', 1)[-1]

    @property
    def info(self):
        return SimpleNamespace(st_mode=stat.S_IFDIR if self.directory else stat.S_IFREG, st_nlink=1)

    def read(self, maximum):
        _require(self.size <= maximum, 'archive-size')
        if self.method == 0:
            data = bytes(self.compressed)
        else:
            decoder = zlib.decompressobj(-zlib.MAX_WBITS)
            try:
                data = decoder.decompress(self.compressed, self.size + 1)
            except zlib.error:
                raise TraversalError('archive-data') from None
            _require(decoder.eof and not decoder.unconsumed_tail and not decoder.unused_data, 'archive-data')
        _require(len(data) == self.size and zlib.crc32(data) == self.crc, 'archive-data')
        return data


def _content(blob, start, limit, name, version, flags, method, expected):
    _require(start + LOCAL.size <= limit)
    magic, need, options, compression, _, _, crc, packed, size, n, extra = LOCAL.unpack_from(blob, start)
    _require(magic == b'PK\x03\x04' and (need, options, compression) == (version, flags, method))
    pos = start + LOCAL.size
    _require(n == len(name) and blob[pos:pos+n] == name)
    pos += n
    _require(pos + extra <= limit and extra <= 4096)
    _extra(blob[pos:pos+extra])
    pos += extra
    end = pos + expected[1]
    _require(end <= limit)
    content = memoryview(blob)[pos:end]
    if flags & 8:
        _require((crc, packed, size) in ((0, 0, 0), expected))
        if blob[end:end+4] == b'PK\x07\x08':
            end += 4
        _require(end + DESCRIPTOR.size <= limit and DESCRIPTOR.unpack_from(blob, end) == expected)
        end += DESCRIPTOR.size
    else:
        _require((crc, packed, size) == expected)
    return content, end


def _members(blob, max_entries, max_depth, max_bytes, max_total):
    end = blob.rfind(b'PK\x05\x06', max(0, len(blob) - 65557))
    _require(end >= 0)
    _, disk, first, count, total, width, start, comment = END.unpack_from(blob, end)
    _require(disk == first == 0 and 0 < count == total <= max_entries
             and start + width == end and end + END.size + comment == len(blob))
    pos, expanded = start, 0
    entries, ranges, paths, declared = [], [], {}, set()
    while pos < end:
        _require(len(entries) < count and pos + CENTRAL.size <= end)
        (magic, _, version, flags, method, _, _, crc, packed, size, n, extra,
         note, volume, _, attr, offset) = CENTRAL.unpack_from(blob, pos)
        _require(magic == b'PK\x01\x02' and volume == 0 and version in (10, 20)
                 and method in (0, 8) and flags & ~0x080E == 0 and 0 < n <= 2048 and extra <= 4096)
        expanded += size
        _require(size <= max_bytes and expanded <= max_total, 'archive-size')
        _require(method != 0 or size == packed)
        pos += CENTRAL.size
        _require(pos + n + extra + note <= end)
        raw = blob[pos:pos+n]
        _extra(blob[pos+n:pos+n+extra])
        pos += n + extra + note
        name = raw.decode('utf-8' if flags & 0x800 else 'cp437')
        directory = name.endswith('/')
        name = name.removesuffix('/')
        _require(safe_relative(name) and name not in declared, 'archive-path')
        declared.add(name)
        parts = name.split('/')
        _require(len(parts) - int(not directory) <= max_depth, 'depth-limit')
        mode = stat.S_IFMT(attr >> 16)
        _require(mode in (0, stat.S_IFDIR if directory else stat.S_IFREG)
                 and not attr & 0x400 and (directory or not attr & 0x10), 'archive-type')
        # Implicit parent directories matter too: reject 'A/a' with 'a/b',
        # file/directory conflicts, and excessive implied directory counts.
        key = unicodedata.normalize('NFC', name).casefold()
        current = name
        for index in range(len(parts), 0, -1):
            item = (current, directory or index < len(parts))
            if key in paths:
                _require(paths[key] == item, 'archive-path')
                break
            paths[key] = item
            _require(len(paths) <= max_entries, 'entry-limit')
            key, current = key.rpartition('/')[0], current.rpartition('/')[0]
        content, finish = _content(blob, offset, start, raw, version, flags, method, (crc, packed, size))
        ranges.append((offset, finish))
        entry = _Member(name, directory, content, method, size, crc)
        if directory:
            _require(not size)
            entry.read(0)
        entries.append(entry)
    _require(pos == end and len(entries) == count)
    covered = 0
    for offset, finish in sorted(ranges):
        _require(offset == covered)
        covered = finish
    _require(covered == start)
    return entries


def _visible(entries, skip_dirs):
    skipped = set()
    for entry in entries:
        parts = entry.relative.split('/')
        for i, part in enumerate(parts):
            directory = i < len(parts) - 1 or entry.directory
            protected = private_component(part)
            if protected or (directory and part in skip_dirs):
                prefix = '/'.join(parts[:i+1])
                if prefix not in skipped:
                    skipped.add(prefix)
                    yield _Member(prefix, directory, memoryview(b''), 0, 0, 0,
                                  'unsafe-path' if protected else None)
                break
        else:
            yield entry


@contextmanager
def archive_entries(path, *, max_entries, max_depth, max_bytes, max_total, skip_dirs):
    blob = read_regular_file(path, MAX_ARCHIVE_BYTES)
    _require(len(blob) <= MAX_ARCHIVE_BYTES, 'archive-size')
    try:
        entries = _members(blob, max_entries, max_depth, max_bytes, max_total)
    except (struct.error, UnicodeDecodeError):
        raise TraversalError('archive-format') from None
    yield _visible(entries, skip_dirs)

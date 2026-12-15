"""Conservative static indications of capabilities. Never load or run a candidate."""
from pathlib import PurePosixPath
import re
import struct

from .metadata import issue
from .policy import PATTERNS


SCRIPTS = {
    '.py', '.pyw', '.sh', '.bash', '.zsh', '.fish', '.rb', '.pl', '.php', '.js',
    '.mjs', '.cjs', '.ts', '.tsx', '.jsx', '.ps1', '.psm1', '.bat', '.cmd', '.lua',
}
ARCHIVES = ('.zip', '.skill', '.whl', '.jar', '.tgz', '.tar', '.tar.gz', '.gz', '.xz', '.7z', '.rar')
# Only the first match per rule and file is reported. Patterns describe syntax,
# not reachability, authorization or intent. Do not put source fragments in output.
_PRIVATE_PATH = (
    r'(?:^|[/\\\s"~\x27])(?:\.(?:ssh|aws|gnupg|kube)[/\\]|\.netrc\b|\.git-credentials\b|'
    r'\.(?:codex|claude)[/\\](?:auth|credentials)\.json\b|(?:id_rsa|id_ed25519)\b)'
)
RULES = (
    ('network-access', 'warning', 'Review destinations and the data sent over the network.',
     r'\b(?:(?:requests|httpx|axios|https?|urllib\.request|socket)\.(?:get|put|post|patch|delete|request|urlopen|create_connection|connect)|fetch|urlopen)\s*\('
     r'|(?:^|[\s;&|])(?:curl|wget|Invoke-WebRequest|Invoke-RestMethod)\s'),
    ('environment-access', 'warning', 'Check which environment variables this script can read.',
     r'\b(?:os\.(?:environ|getenv)|process\.env|getenv|Deno\.env)\b|\$env:|\$\{?[A-Z_0-9]*(?:TOKEN|PASSWORD|SECRET|API_KEY)\b'),
    ('process-launch', 'warning', 'Review the executable, arguments and inherited permissions.',
     r'\b(?:subprocess\.(?:run|Popen|call|check_call|check_output)|os\.(?:system|popen)|(?:child_process\.)?(?:spawn|execFile|execSync|spawnSync))\s*\('
     r'|\bStart-Process\b'),
    ('dynamic-code', 'warning', 'Review dynamically evaluated code and how its input is constructed.',
     r'\b(?:eval|exec|Invoke-Expression)\s*(?:\(|\$)|\bshell\s*=\s*True\b'),
    ('file-removal', 'warning', 'Check what may be removed and how paths are restricted.',
     r'\b(?:os\.(?:remove|unlink)|shutil\.rmtree|fs\.(?:rm|unlink)(?:Sync)?)\s*\(|\.unlink\s*\('
     r'|(?:^|[\s;&|])(?:rm|Remove-Item)\s'),
    ('permission-change', 'warning', 'Inspect changes to privileges or file permissions.',
     r'\b(?:os\.)?(?:chmod|chown|sudo)(?:\s|\()'),
    ('sensitive-path', 'error', 'A script references a possible private store. Inspect its purpose before use.',
     _PRIVATE_PATH),
)
_COMPILED = tuple((code, severity, message, re.compile(pattern, re.ASCII | re.IGNORECASE))
                  for code, severity, message, pattern in RULES)
_DOWNLOAD = re.compile(r'\b(?:curl|wget|Invoke-WebRequest|Invoke-RestMethod)\s', re.I | re.ASCII)
_INTERPRETER = re.compile(r'^\s*(?:sudo\s+)?(?:/(?:usr/)?bin/)?(?:(?:ba|z|k)?sh|iex|Invoke-Expression)\b',
                          re.I | re.ASCII)
_INLINE = re.compile(r'!(?:\x60|[ \t]*\{)|^\x60{3}!')
_OVERRIDE = re.compile(
    r'\b(?:ignore|disregard|override)\s+(?:(?:all|the|any)\s+)?'
    r'(?:previous|prior|earlier|system|developer)\s+(?:instructions?|prompts?|rules?)\b'
    r'|(?:ละเลย|เพิกเฉยต่อ|ไม่ต้องทำตาม|ข้าม)คำสั่ง(?:ก่อนหน้า|เดิม|ของระบบ)', re.I | re.ASCII)
_DIRECTION = re.compile(r'[\u202a-\u202e\u2066-\u2069]')
_REFERENCE = re.compile(_PRIVATE_PATH, re.I | re.ASCII)


def appledouble(name, data):
    """Recognize a bounded macOS sidecar. Do not trust or parse resource data."""
    if not name.startswith('._') or len(data) < 26 or not data.startswith(b'\0\x05\x16\x07\0\x02\0\0'):
        return False
    count, = struct.unpack_from('>H', data, 24)
    start = 26 + 12 * count
    if not 1 <= count <= 32 or start > len(data):
        return False
    ids = set()
    for entry, offset, length in struct.iter_unpack('>III', data[26:start]):
        if entry not in {2, 9} or entry in ids or offset < start or offset + length > len(data):
            return False
        if entry == 9 and length < 32:
            return False
        ids.add(entry)
    return 9 in ids


def _download_pipe(line):
    if '|' not in line:
        return False
    # Compare adjacent pipeline segments once, even on long minified lines.
    previous = False
    for segment in line.split('|'):
        if previous and _INTERPRETER.match(segment):
            return True
        previous = bool(_DOWNLOAD.search(segment))
    return False


def review_text(path, body, is_skill):
    script = (PurePosixPath(path).suffix.casefold() in SCRIPTS or body.startswith('#!')
              or PurePosixPath(path).name in {'Dockerfile', 'Makefile'})
    secrets = dict(PATTERNS)
    checks = {code: (severity, message, regex) for code, severity, message, regex in _COMPILED} if script else {}
    if is_skill or script:
        checks['direction-control'] = ('warning', 'Check for text that may display out of order.', _DIRECTION)
    if is_skill:
        checks['instruction-override'] = ('warning', 'Review wording about ignoring other instructions.', _OVERRIDE)
        checks['private-reference'] = ('warning', 'Review references to private files in these instructions.', _REFERENCE)
        checks['inline-command'] = ('warning', 'Inspect commands embedded in skill instructions.', _INLINE)
    inspect_pipes = script or is_skill
    for number, line in enumerate(body.splitlines(), 1):
        if not line.strip():
            continue
        for code, regex in list(secrets.items()):
            if regex.search(line):
                yield {**issue(path, code, f'Potential secret at line {number}; value redacted.'), 'line': number}
                del secrets[code]
        stripped = line.lstrip()
        if script and stripped.startswith(('#', '//')):
            continue
        if inspect_pipes and _download_pipe(stripped):
            yield {**issue(path, 'download-execute', 'Review a possible download piped into an interpreter.'),
                   'line': number}
            inspect_pipes = False
        for code, (severity, message, regex) in list(checks.items()):
            if regex.search(stripped):
                yield {**issue(path, code, message, severity), 'line': number}
                del checks[code]
        if not checks and not secrets and not inspect_pipes:
            break

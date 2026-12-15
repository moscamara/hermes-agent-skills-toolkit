"""Shared text and portable-path policy; standard-library dependencies only."""
import re
import unicodedata


MAX_PATH_LENGTH = 512
PATTERNS = {
    'private-key': re.compile(r'-----BEGIN (?:[A-Z0-9]+ )*PRIVATE KEY-----'),
    # A token can be embedded in a filename or next to an underscore. Word
    # boundaries would miss those matches and could expose them in reports.
    'github-token': re.compile(r'(?:gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{40,})'),
    # Allow underscore-prefixed keys without matching words such as task-...
    'openai-key-like': re.compile(r'(?<![A-Za-z0-9])sk-(?:proj-|svcacct-)?[A-Za-z0-9_-]{30,}'),
    'telegram-token-like': re.compile(r'\d{8,12}:[A-Za-z0-9_-]{30,}'),
    'aws-key-like': re.compile(r'(?:AKIA|ASIA)[A-Z0-9]{16}'),
}
RESERVED_NAMES = {'CON', 'PRN', 'AUX', 'NUL', 'CONIN$', 'CONOUT$'} | {
    prefix + suffix for prefix in ('COM', 'LPT') for suffix in '123456789¹²³'
}


def safe_relative(path):
    """Reject ambiguous, nonportable, non-display, or credential-like paths."""
    return (isinstance(path, str) and 0 < len(path) <= MAX_PATH_LENGTH
            and not any(unicodedata.category(c) in {'Cc', 'Cf', 'Cs', 'Zl', 'Zp'} for c in path)
            and not any(character in '<>:"\\|?*' for character in path)
            and all(part not in ('', '.', '..') and not part.endswith((' ', '.'))
                    and part.split('.', 1)[0].rstrip(' ').upper() not in RESERVED_NAMES
                    for part in path.split('/'))
            and not any(pattern.search(path) for pattern in PATTERNS.values()))


# Reject common local credential stores even when force-added or populated
# with low-entropy values. The sample file still goes through all detectors.
PRIVATE_NAMES = {
    '.ssh', '.aws', '.azure', '.gnupg', '.hermes', '.kube', '.docker',
    '.netrc', '_netrc', '.npmrc', '.pypirc', '.git-credentials', '.envrc',
    'id_rsa', 'id_dsa', 'id_ecdsa', 'id_ed25519', 'credentials.json',
    'application_default_credentials.json', 'service-account.json', 'secrets.json',
    'auth.json', '.envdir', '.gcloud', '.password-store', '.pgpass', '.my.cnf',
}
PRIVATE_SUFFIXES = ('.pem', '.key', '.p12', '.pfx', '.jks', '.kdbx', '.keychain', '.keychain-db')
PRIVATE_DATA = re.compile(
    r'\.?(?:cookies?|credentials?|secrets?|(?:access[-_]|refresh[-_]|oauth[-_])?tokens?)'
    r'(?:\.(?:txt|json|jsonl|ya?ml|toml|ini|cfg|db|sqlite3?|pkl|pickle|env))?'
)


def private_component(name):
    name = name.casefold()
    return (name in PRIVATE_NAMES or name.endswith(PRIVATE_SUFFIXES) or PRIVATE_DATA.fullmatch(name) is not None
            or name == '.env' or (name.startswith('.env.') and name != '.env.example'))


def inspectable_path(path):
    return safe_relative(path) and not any(private_component(part) for part in path.split('/'))

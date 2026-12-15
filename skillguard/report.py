"""Local reports. Only display validated paths, fixed messages and counts."""
from collections import defaultdict
from html import escape
import json
import os
from pathlib import Path
import tempfile

from . import __version__
from .policy import private_component


GUIDANCE = {
    'PASS': 'No findings within the checks performed. Review the source before enabling a skill.',
    'REVIEW': 'Inspect the warnings and any gaps in coverage before deciding whether to use these files.',
    'BLOCKED': 'Resolve errors and scan again. Do not rely on a partial inspection.',
    'CHANGED': 'Compare these files with the trusted copy. Keep the original baseline until review is complete.',
}


def _by_skill(paths, findings):
    """Assign each finding once, to the nearest containing skill folder."""
    rows = {}
    for path in sorted(paths):
        folder = path.rpartition('/')[0]
        rows.setdefault(folder, {'path': path, 'errors': 0, 'warnings': 0, 'error_rules': set()})
    for item in findings:
        if item['path'] in ('.', '[redacted path]'):
            continue
        folder = item['path'].rpartition('/')[0]
        while folder and folder not in rows:
            folder = folder.rpartition('/')[0]
        if folder in rows:
            row = rows[folder]
            if item['severity'] == 'error':
                row['errors'] += 1
                row['error_rules'].add(item['code'])
            else:
                row['warnings'] += 1
    for row in rows.values():
        row['error_rules'] = sorted(row['error_rules'])
    return sorted(rows.values(), key=lambda row: (-row['errors'], -row['warnings'], row['path']))


def report(result, profile, strict, *, changes=None):
    errors = sum(item['severity'] == 'error' for item in result['findings'])
    warnings = len(result['findings']) - errors
    state = ('BLOCKED' if errors else 'CHANGED' if changes and any(changes.values())
             else 'REVIEW' if warnings else 'PASS')
    data = {
        'version': __version__, 'profile': profile, 'strict': strict, 'status': state,
        'skills': result['skills'], 'files': result['files'],
        'summary': {'errors': errors, 'warnings': warnings},
        'findings': result['findings'],
    }
    if len(result.get('skill_paths', [])) > 1:
        data['by_skill'] = _by_skill(result['skill_paths'], result['findings'])
    if changes is not None:
        data['changes'] = changes
    if 'sources' in result:
        data['sources'] = result['sources']
    return data, int(state in ('BLOCKED', 'CHANGED') or (strict and warnings > 0))


def quantity(count, noun):
    return f"{count} {noun}" + ("" if count == 1 else "s")


def _source_counts(source):
    return ', '.join(quantity(source[noun + 's'], noun) for noun in ('skill', 'file', 'finding'))


def _location(item):
    return item['path'] + (f":{item['line']}" if 'line' in item else '')


def groups(data, severity):
    grouped = defaultdict(list)
    for finding in data['findings']:
        if finding['severity'] == severity:
            grouped[finding['code']].append(finding)
    # Group by rule so one noisy dependency cannot hide more important results.
    for code in sorted(grouped, key=lambda key: (-len(grouped[key]), key)):
        yield code, grouped[code]


def _advice(items):
    if 'line' in items[0] and items[0]['message'].startswith('Potential secret at line'):
        return 'Review this possible credential privately. The value is withheld.'
    return items[0]['message']


def text_report(data):
    summary = data['summary']
    lines = [
        f"SkillGuard {__version__}  {data['status']}  /  {data['profile']}" + ('  /  strict' if data['strict'] else ''),
        f"{quantity(data['skills'], 'skill')} found   {quantity(data['files'], 'file')} hashed   "
        f"{quantity(summary['errors'], 'error')}   {quantity(summary['warnings'], 'warning')}",
        GUIDANCE[data['status']],
    ]
    for source in data.get('sources', []):
        lines.append(f"{source['source']} ({source['profile']}) · {_source_counts(source)}")
    for change, names in data.get('changes', {}).items():
        lines.extend(f"{change.upper()}  {name}" for name in names)
    affected = [row for row in data.get('by_skill', []) if row['errors']]
    if affected:
        lines.append(f"\nSkills with errors ({quantity(len(affected), 'folder')}). Review shared findings below too.")
        for row in affected[:6]:
            lines.append(f"  {row['path']}  [{', '.join(row['error_rules'])}]")
        if len(affected) > 6:
            lines.append('  See the HTML or JSON report for all affected skill folders.')
    compact = len(data['findings']) > 40
    omitted = 0
    for severity in ('error', 'warning'):
        for code, items in groups(data, severity):
            lines.append(f"\n{severity.upper()}  [{code}]  {len(items)}  {_advice(items)}")
            shown = items[:4] if compact else items
            lines.extend(f"  {_location(item)}" for item in shown)
            if len(shown) < len(items):
                omitted += len(items) - len(shown)
                lines.append(f"  ... {len(items)-len(shown)} more")
    if omitted:
        lines.append(f"\n{omitted} locations omitted. Use --format json or --format html for every location.")
    lines.append('Static review only. Candidate instructions and scripts were not executed.')
    return '\n'.join(lines) + '\n'


_STYLE = """
:root{color-scheme:light;--ink:#142d36;--muted:#485f68;--line:#d8e2e5;--teal:#006b58;--amber:#875000;--red:#a12934}
*{box-sizing:border-box}
body{margin:0;background:#f4f7f7;color:var(--ink);font:16px/1.55 system-ui,sans-serif}
main{max-width:1040px;margin:auto;padding:36px 5%}
header,.row,.meta{display:flex;align-items:center;gap:14px;flex-wrap:wrap}
header{justify-content:space-between;border-bottom:1px solid var(--line);padding-bottom:18px}
.brand{display:flex;align-items:center;gap:10px;font-size:21px;font-weight:750;letter-spacing:-.04em}
.mark{width:22px;height:26px;background:var(--teal);clip-path:polygon(50% 0,100% 16%,92% 69%,50% 100%,8% 69%,0 16%)}
small,.meta,footer{color:var(--muted);font-size:14px}
h1,h2,p{margin:0}h1{font-size:clamp(34px,6vw,50px);letter-spacing:-.04em;line-height:1.15;margin:28px 0 10px}
h2{font-size:20px;letter-spacing:-.02em;margin:32px 0 10px}
.pass{color:var(--teal)}.review,.warning,.changed{color:var(--amber)}.error,.blocked{color:var(--red)}
.stats,.group{background:white;border:1px solid var(--line);border-radius:14px}
.stats{display:grid;grid-template-columns:repeat(4,1fr);margin-top:22px;padding:18px 0}
.stat{padding:0 18px}.stat+.stat{border-left:1px solid var(--line)}
strong{display:block;font-size:30px;line-height:1.15;font-variant-numeric:tabular-nums}
article{padding:16px 20px;break-inside:avoid}article+article{border-top:1px solid var(--line)}
.row{gap:8px 15px;font-size:14px}.row b{font-size:12px;letter-spacing:.06em}
code{font:14px/1.5 ui-monospace,monospace;overflow-wrap:anywhere}
article p{margin-top:6px}
details+details{border-top:1px solid var(--line)}
summary{cursor:pointer;padding:16px 20px;overflow-wrap:anywhere}
summary:hover{background:#edf4f5}summary:focus-visible{outline:3px solid var(--teal);outline-offset:2px}
summary b{font-size:15px;margin-left:6px}
summary small{float:right;background:#eaf0f1;color:var(--ink);padding:0 9px;border-radius:20px;font-variant-numeric:tabular-nums}
details p{margin:0 20px 12px;color:var(--muted)}
.locations{list-style:none;margin:0 20px 18px;padding:0;border-left:3px solid var(--line)}
.locations li{padding:4px 12px;overflow-wrap:anywhere}
.locations li:nth-child(even){background:#f5f8f9}
footer{margin:32px 0;border-top:1px solid var(--line);padding-top:15px}
@media(max-width:620px){main{padding:22px 4%}.stats{grid-template-columns:1fr 1fr;row-gap:16px}.stat:nth-child(3){border:0}
article{padding:14px}.row{align-items:flex-start;flex-direction:column;gap:3px}}
@media print{body{background:white}main{padding:0}h2{break-after:avoid}}
"""


def html_report(data):
    status = data['status']
    strict = ' · strict' if data['strict'] else ''
    parts = [
        '<!doctype html><html lang="en"><head><meta charset="utf-8">',
        '<meta name="viewport" content="width=device-width,initial-scale=1">',
        '<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; '
        'style-src \'unsafe-inline\'; base-uri \'none\'; form-action \'none\'">',
        f'<title>SkillGuard · {status}</title><style>{_STYLE}</style></head><body><main>',
        '<header><div class="brand"><span class="mark" aria-hidden="true"></span>SkillGuard</div>',
        f'<div class="meta">Local inspection · {escape(data["profile"])}{strict} · v{__version__}</div></header>',
        f'<h1 class="{status.lower()}">{status}</h1><p>{GUIDANCE[status]}</p><div class="stats">',
    ]
    for key, count in [('Skills found', data['skills']), ('Files hashed', data['files']),
                       ('Errors', data['summary']['errors']), ('Warnings', data['summary']['warnings'])]:
        parts.append(f'<div class="stat"><strong>{count}</strong><small>{key}</small></div>')
    parts.append('</div>')
    if 'sources' in data:
        parts.append('<h2>Locations</h2><div class="group">')
        for source in data['sources']:
            parts.append(f'<article class="row"><code>{escape(source["source"])}</code>'
                         f'<small>{escape(source["profile"])} · {_source_counts(source)}</small></article>')
        parts.append('</div>')
    affected = [row for row in data.get('by_skill', []) if row['errors']]
    if affected:
        parts.append(f'<h2>Skills with errors · {quantity(len(affected), "folder")}</h2><div class="group">')
        for row in affected:
            rules = escape(', '.join(row['error_rules']))
            parts.append(f'<article class="row"><code><bdi>{escape(row["path"])}</bdi></code>'
                         f'<small class="error">{row["errors"]} total · {rules}</small></article>')
        parts.append('</div><p><small>Grouped by the nearest skill folder. Review shared files and '
                     'unassigned findings in the full list below.</small></p>')
    if 'changes' in data:
        parts.append('<h2>Baseline comparison</h2><div class="group">')
        if not any(data['changes'].values()):
            parts.append('<article>No differences among the hashed files.</article>')
        for change, names in data['changes'].items():
            for name in names:
                parts.append(f'<article class="row"><b>{escape(change.upper())}</b>'
                             f'<code><bdi>{escape(name)}</bdi></code></article>')
        parts.append('</div>')
    for severity, label in [('error', 'Errors'), ('warning', 'Warnings')]:
        if data['summary'][label.lower()]:
            parts.append(f'<h2>{label}</h2><div class="group">')
            for code, items in groups(data, severity):
                expanded = ' open' if severity == 'error' or len(data['findings']) <= 12 else ''
                parts.append(f'<details{expanded}><summary><small>{len(items)}</small>'
                             f'<b class="{severity}">{escape(code)}</b></summary>'
                             f'<p>{escape(_advice(items))}</p><ul class="locations">')
                for item in items:
                    detail = item['message'] if item['message'] != items[0]['message'] and 'line' not in item else ''
                    extra = f' <small>{escape(detail)}</small>' if detail else ''
                    parts.append(f'<li><code><bdi>{escape(_location(item))}</bdi></code>{extra}</li>')
                parts.append('</ul></details>')
            parts.append('</div>')
    parts.append('<footer>Static review only. Candidate instructions and scripts were not executed. '
                 'A report cannot certify safety. File names may be private.</footer></main></body></html>')
    return '\n'.join(parts) + '\n'


def render(data, fmt):
    if fmt == 'json':
        return (json.dumps(data, indent=2, ensure_ascii=True) + '\n').encode('ascii')
    return (html_report(data) if fmt == 'html' else text_report(data)).encode('utf-8')


class OutputError(ValueError):
    """Only fixed, safe messages may be exposed."""


def write_new(path, data, roots):
    """Publish a complete private file without following or replacing an existing name."""
    path = Path(path)
    if private_component(path.name):
        raise OutputError('Use a new report or baseline name outside protected credential files.')
    try:
        parent = path.parent.resolve(strict=True)
        destination = parent / path.name
        for root in roots:
            root = root.resolve(strict=True)
            if destination.is_relative_to(root) or (root.is_dir() and
                    any(root.samefile(d) for d in (parent, *parent.parents))):
                raise OutputError('Save the file outside the inspected location.')
        if path.is_symlink() or path.exists():
            raise OutputError('Output already exists. Choose a new name.')
        # A same-directory hard link allows a no-replace commit after all bytes
        # have been written. Fail closed on filesystems without link support.
        with tempfile.NamedTemporaryFile(dir=parent, prefix='.skillguard-', delete=False) as out:
            temporary = Path(out.name)
            try:
                out.write(data)
                out.flush()
                os.fsync(out.fileno())
                out.close()
                os.link(temporary, destination)
            finally:
                temporary.unlink(missing_ok=True)
    except FileExistsError:
        raise OutputError('Output already exists. Choose a new name.') from None
    except OSError:
        raise OutputError('Cannot save file. Use an existing writable local folder with hard-link support.') from None

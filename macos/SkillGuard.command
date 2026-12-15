#!/bin/sh
# Local launcher. Never evaluate a pasted path or search a candidate's PATH.
set -eu
unset CDPATH
base="$(cd -P -- "$(/usr/bin/dirname -- "$0")" && pwd)"
for py in /opt/homebrew/bin/python3 /usr/local/bin/python3 /Library/Frameworks/Python.framework/Versions/Current/bin/python3 /usr/bin/python3; do
    if [ -x "$py" ] && "$py" -I -S -c 'import sys;sys.exit(sys.version_info < (3,11))' 2>/dev/null; then
        if [ "$#" -gt 0 ]; then
            exec "$py" -I -S -X utf8 "$base/skillguard.pyz" "$@"
        fi
        exec "$py" -I -S -X utf8 "$base/menu.py"
    fi
done
echo 'SkillGuard requires Python 3.11 or later.' >&2
exit 2

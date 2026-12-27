#!/bin/sh
# macOS and Linux. On Windows use:  py run.py
cd "$(dirname "$0")" || exit 1
for python in python3.13 python3.12 python3.11 python3.10 python3; do
  if command -v "$python" >/dev/null 2>&1 && "$python" -c 'import sys; sys.exit(sys.version_info < (3, 10))'; then
    exec "$python" run.py "$@"
  fi
done
echo "Python 3.10 or newer is needed: https://www.python.org/downloads/" >&2
exit 1

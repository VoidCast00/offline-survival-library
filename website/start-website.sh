#!/bin/sh
# Starts the library website on this computer and opens the browser. Stop it with Ctrl+C.
here=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd) || exit 1
for py in python3 python; do
  if command -v "$py" >/dev/null 2>&1 && "$py" -c 'import sys, sqlite3; sys.exit(sys.version_info < (3, 10))' 2>/dev/null; then
    exec "$py" "$here/server.py" --open "$@"
  fi
done
echo "Python 3.10 or newer is needed. Without it, open the folder 1-emergency: the pages are plain text files."
exit 1

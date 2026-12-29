#!/usr/bin/env bash
# Builds your own offline survival library. Run it and answer the questions, or see: ./build.sh --help
cd "$(dirname "${BASH_SOURCE[0]}")" || exit 1
for py in python3 python; do
  command -v "$py" >/dev/null 2>&1 && "$py" -c 'import sys, sqlite3; sys.exit(sys.version_info < (3, 10))' 2>/dev/null && exec "$py" build/build.py "$@"
done
echo "Python 3.10 or newer is needed. Install it first, for example: sudo apt install python3"
exit 1

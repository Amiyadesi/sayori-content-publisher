#!/bin/sh
cd "$(dirname "$0")" || exit 1
if ! python3 -c 'import sqlite3,sys;sys.exit(sys.version_info < (3,10))'; then
  echo 'Python 3.10+ and sqlite3 required. https://www.python.org/downloads/'
  exit 1
fi
exec python3 -X utf8 -B desk.py "$@"

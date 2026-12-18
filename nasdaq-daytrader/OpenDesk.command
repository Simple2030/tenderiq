#!/bin/sh
set -eu
cd "$(dirname "$0")"
if ! test -x state/desk-env/bin/python; then
  echo 'יש להכין את סביבת המחקר לפי ההוראות בקובץ CONSOLE_HE.md'
  exit 1
fi
if ! curl -fsS --max-time 2 http://127.0.0.1:8765/desk >/dev/null 2>&1; then
  state/desk-env/bin/python -m daytrader.console &
  pid=$!
  for i in 1 2 3 4 5 6 7 8 9 10; do
    sleep 1
    kill -0 "$pid" || exit 1
    if curl -fsS --max-time 2 http://127.0.0.1:8765/desk >/dev/null 2>&1; then
      break
    fi
  done
fi
open http://127.0.0.1:8765/
if test -n "${pid:-}"; then wait "$pid"; fi

#!/bin/bash
# Flexi: double-click to start the demo server and open the site.
# Keep this window open during the demo; close it to stop the site.
cd "$(dirname "$0")/flexi-mvp" || exit 1
URL="http://localhost:8000"

if curl -s -o /dev/null "$URL/api/health"; then
  echo "Flexi already running: $URL"
  open "$URL"
  exit 0
fi

(sleep 1.5; open "$URL") &
echo "Flexi: $URL"
echo "Keep this window open. Close it to stop the site."
exec python3 server/main.py

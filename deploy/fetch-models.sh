#!/bin/bash
# Download the models listed in deploy/models.sha256 and check each against its
# checksum, so the server only ever runs the file this code was built for.
# A failed download does not stop a deploy: the app falls back to another ranker.
set -euo pipefail
cd "$(dirname "$0")/.."

BASE="https://huggingface.co/Skywalker1910/movie-rec-models/resolve/main"
mkdir -p models

while read -r sum file; do
    target="models/$file"
    if echo "$sum  $target" | sha256sum --check --status 2>/dev/null; then
        echo "$file is up to date"
    elif curl -fsSL --max-time 600 -o "$target.download" "$BASE/$file" &&
         echo "$sum  $target.download" | sha256sum --check --status; then
        mv "$target.download" "$target"
        echo "$file updated"
    else
        rm -f "$target.download"
        echo "WARNING: could not fetch a matching $file"
    fi
done < deploy/models.sha256

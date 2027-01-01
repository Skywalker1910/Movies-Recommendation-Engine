#!/bin/bash
# Make models/ match backend/models.sha256, downloading from the pinned revision in
# backend/models.revision. The model repository is private: set HF_TOKEN to a
# read-only token when a file has to be downloaded.
#
# Nothing is replaced unless every listed file can be verified, so the server never
# ends up with a mix of model versions.
set -euo pipefail
cd "$(dirname "$0")/.."

REVISION="$(tr -d '[:space:]' < backend/models.revision)"
BASE="https://huggingface.co/Skywalker1910/movie-rec-models/resolve/$REVISION"
mkdir -p models
trap 'rm -f models/*.download' EXIT

download() {
    if [ -n "${HF_TOKEN:-}" ]; then
        # Passed on stdin so the token does not appear in the process list.
        printf 'header = "Authorization: Bearer %s"\n' "$HF_TOKEN" |
            curl -fsSL --max-time 600 --config - -o "$2" "$BASE/$1"
    else
        curl -fsSL --max-time 600 -o "$2" "$BASE/$1"
    fi
}

changed=()
while read -r sum file; do
    target="models/$file"
    if echo "$sum  $target" | sha256sum --check --status 2>/dev/null; then
        echo "$file is up to date"
        continue
    fi
    if ! download "$file" "$target.download" ||
       ! echo "$sum  $target.download" | sha256sum --check --status; then
        echo "ERROR: could not fetch a matching $file" >&2
        [ -n "${HF_TOKEN:-}" ] || echo "HF_TOKEN is not set and the model repository is private." >&2
        exit 1
    fi
    changed+=("$file")
done < <(tr -d '\r' < backend/models.sha256)

for file in ${changed[@]+"${changed[@]}"}; do
    mv "models/$file.download" "models/$file"
    echo "$file updated"
done

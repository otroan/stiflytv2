#!/bin/sh
# Say which commit the code is, for the About page (/om): written where the code is copied from, before it is copied.
#   deploy/stamp.sh && rsync ... src/ <server>:stiflytv2/src/
# The file is not in git: it is made anew on every copy.
set -eu
cd "$(dirname "$0")/.."
commit=$(git rev-parse --short HEAD)
date=$(git log -1 --format=%cI)
subject=$(git log -1 --format=%s | sed 's/\\/\\\\/g; s/"/\\"/g')
changed=$(git status --porcelain --untracked-files=no -- src | wc -l | tr -d ' ')
printf '{"commit": "%s", "date": "%s", "subject": "%s", "uncommitted_files": %s}\n' \
  "$commit" "$date" "$subject" "$changed" > src/stiflyt2/build.json
cat src/stiflyt2/build.json

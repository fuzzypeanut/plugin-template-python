#!/usr/bin/env bash
# Template CI helper: turn the project tools/check-template.sh rendered for KIND into a Git repository with one commit
# (the release tools record the commit they build) and print PROJECT=<its path> for $GITHUB_ENV.
# Usage: bash tools/generated.sh application|provider OUTPUT_DIR
set -euo pipefail
case "${1:-}" in
    application) project=$2/hello-world ;;
    provider) project=$2/provider/greeting-provider ;;
    *) echo 'Usage: bash tools/generated.sh application|provider OUTPUT_DIR' >&2; exit 2 ;;
esac
git -C "$project" init -q -b main
git -C "$project" add -A
git -C "$project" -c user.name='Template CI' -c user.email=template-ci@example.invalid commit -q -m 'Render the template'
echo "PROJECT=$project"

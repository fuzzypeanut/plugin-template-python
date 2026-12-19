#!/usr/bin/env bash
# Protect main: pull requests only, the required checks below, enforced for administrators, no force
# pushes or deletion. Needs admin rights on the repository and the gh CLI.
# Usage: bash tools/protect-main.sh OWNER/REPOSITORY
# The check names are this project's job names; keep them in step when you rename or add jobs.
set -euo pipefail
repository=${1:?usage: bash tools/protect-main.sh OWNER/REPOSITORY}
gh api -X PUT "repos/$repository/branches/main/protection" --input - <<'JSON'
{
  "required_status_checks": {
    "strict": true,
    "contexts": ["test (ubuntu-24.04)", "test (ubuntu-24.04-arm)", "licenses", "sign-off", "public-history", "compat (pinned)",
                 "dry-run", "install (ubuntu-24.04)", "install (ubuntu-24.04-arm)"]
  },
  "enforce_admins": true,
  "required_pull_request_reviews": {"required_approving_review_count": 0},
  "restrictions": null,
  "allow_force_pushes": false,
  "allow_deletions": false
}
JSON
echo "Protected main on $repository."

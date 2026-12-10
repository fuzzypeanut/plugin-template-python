# Contributing

1. Read [AGENTS.md](AGENTS.md). Its rules apply to every change.
2. Work on a branch and open a pull request against `main`.
3. Sign off every commit (`git commit -s`) to certify the
   [Developer Certificate of Origin](https://developercertificate.org/). The DCO check enforces it.
4. Include tests for behavior changes, and run `bash tests/run.sh` before asking for review.
5. Do not commit secrets, keys or generated credentials.

## Recommended branch protection for `main`

Require pull requests, require the `CI`, `DCO` and `History` checks to pass, block force-pushes and
deletions, and do not allow bypassing. With the GitHub CLI:

```bash
gh api -X PUT "repos/OWNER/REPO/branches/main/protection" --input - <<'JSON'
{
  "required_status_checks": {"strict": true, "contexts": ["test (ubuntu-24.04)", "test (ubuntu-24.04-arm)", "licenses", "sign-off", "public-history"]},
  "enforce_admins": true,
  "required_pull_request_reviews": {"required_approving_review_count": 0},
  "restrictions": null,
  "allow_force_pushes": false,
  "allow_deletions": false
}
JSON
```

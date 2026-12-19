# Contributing

1. Read [AGENTS.md](AGENTS.md). Its rules apply to every change.
2. Work on a branch and open a pull request against `main`.
3. Sign off every commit (`git commit -s`) to certify the
   [Developer Certificate of Origin](https://developercertificate.org/). The DCO check enforces it.
4. Include tests for behavior changes, and run `bash tests/run.sh` before asking for review.
5. Do not commit secrets, keys or generated credentials.

## Branch protection for `main`

Require pull requests, require the `CI`, `DCO`, `History`, pinned `Compatibility` and `Release` (dry run and
install) checks to pass, block force-pushes and deletions, and do not allow bypassing. An administrator
applies exactly that with `bash tools/protect-main.sh OWNER/REPO` (GitHub CLI).

## Releases

Maintainers release by tagging (README, "Releasing"; skill `release`). Change release steps in
`tools/release.sh`, which the pull request dry run and install also run, never only in the workflow.

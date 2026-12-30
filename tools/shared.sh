#!/usr/bin/env bash
# The files that the Python, TypeScript and Rust templates share byte for byte, listed in tools/shared.sha256.
#   bash tools/shared.sh check           every listed file has the listed content (tools/check-template.sh runs this)
#   bash tools/shared.sh update          write the list again after a change; then copy the files and the list
#   bash tools/shared.sh compare OTHER   the checkout OTHER of another template has the same list and the same files
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."
list=tools/shared.sha256
case "${1:-check}" in
    check)
        sha256sum --quiet --strict -c "$list" || {
            echo "FAIL a file that all three templates share was changed here only (AGENTS.md, 'Keep the three templates aligned')"; exit 1; }
        echo "PASS the $(wc -l <"$list") files shared by the three templates are unchanged" ;;
    update)
        cut -c67- "$list" | xargs -d '\n' sha256sum >"$list.new"
        mv "$list.new" "$list" ;;
    compare)
        cmp "$list" "$2/$list"
        bash "$2/tools/shared.sh" check ;;
    *) echo "usage: bash tools/shared.sh [check|update|compare OTHER]" >&2; exit 2 ;;
esac

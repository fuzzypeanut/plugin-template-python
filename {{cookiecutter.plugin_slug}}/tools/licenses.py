"""Third-party license inventory and policy check. Run through tools/licenses.sh.

Covers everything a release ships:
- packages: the shipped backend dependencies (JSON from tools/licenses.sh), the crates that a wheel's SBOM names, and
  every web/package-lock.json package;
- runtime: the reviewed rows in tools/runtime-licenses.txt (language runtime and base-image Debian packages).
  Debian rows must match the packages actually present in the pinned runtime base image, so a base-image
  update that adds, removes or upgrades a package fails until the table is reviewed again.
Writes THIRD_PARTY_LICENSES.md and fails if a license is undeclared or has no acceptable option. Writes the license texts
of everything in the image to THIRD-PARTY-NOTICES.txt and fails if one is missing (tools/notices.py).
Record a reviewed package exception in tools/license-exceptions.txt as "<name> <license expression> <reason>".
"""
import json
from pathlib import Path
import re
import sys
import tempfile

import notices

ROOT = Path(__file__).resolve().parents[1]
# Permissive licenses, plus MPL-2.0 (file-level copyleft: ship its notice, keep its files unmodified).
ACCEPTED = {
    "0BSD", "Apache-2.0", "Apache-2.0 WITH LLVM-exception", "BSD-2-Clause", "BSD-3-Clause", "BSL-1.0", "blessing",
    "bzip2-1.0.6", "CC0-1.0", "CDLA-Permissive-2.0", "CNRI-Python", "ISC", "MIT", "MIT-0", "MPL-2.0", "PSF-2.0",
    "Python-2.0", "Unicode-3.0", "Unicode-DFS-2016", "Unlicense", "X11", "Zlib",
}


def acceptable(expression: str) -> bool:
    """True if some OR-alternative consists only of accepted licenses."""
    expression = expression.replace("/", " OR ").replace("(", " ").replace(")", " ")
    for alternative in re.split(r"\s+OR\s+", expression.strip()):
        parts = [part.strip() for part in re.split(r"\s+AND\s+", alternative) if part.strip()]
        if parts and all(part in ACCEPTED for part in parts):
            return True
    return False


def npm(lock: dict):
    """Every package in the frontend lock file; bundling can pull any of them into main.js."""
    for path, package in sorted(lock["packages"].items()):
        if path:
            yield "npm", path.split("node_modules/")[-1], package["version"], package.get("license") or ""


def debs(directory: Path) -> dict[str, str]:
    """Package name to version, from a distroless /var/lib/dpkg/status.d directory."""
    found = {}
    for path in directory.iterdir():
        if path.suffix != ".md5sums":
            fields = dict(re.findall(r"^(Package|Version): (.+)$", path.read_text(), re.MULTILINE))
            found[fields["Package"]] = fields["Version"]
    return found


def runtime(installed: dict[str, str], problems: list[str]):
    """Reviewed runtime rows: "kind | name | version | license | exception reason (if not accepted)"."""
    seen = {}
    for line in (ROOT / "tools/runtime-licenses.txt").read_text().splitlines():
        if line.strip() and not line.startswith("#"):
            kind, name, version, license, reason = (field.strip() for field in (line + " |").split("|")[:5])
            if kind == "deb":
                seen[name] = version
            yield kind, name, version, license, reason
    for name in sorted(set(installed) | set(seen)):
        if installed.get(name) != seen.get(name):
            problems.append(f"deb {name}: image has {installed.get(name) or 'nothing'}, "
                            f"tools/runtime-licenses.txt has {seen.get(name) or 'nothing'}")


def bundled(wheels: Path, reviewed: set[tuple[str, str]], problems: list[str]):
    """The crates compiled into a wheel, by its SBOM. Any other component needs a row "NAME (in WHEEL)" in the table."""
    for path in sorted(wheels.glob("*/sboms/*.json")):
        wheel = path.parts[-3]
        for part in json.loads(path.read_text()).get("components", []):
            if part.get("purl", "").startswith("pkg:cargo/") and "download_url=file" not in part["purl"]:
                found = [item.get("expression") or item["license"].get("id") or item["license"]["name"]
                         for item in part.get("licenses", [])]
                license = found[0] if len(found) == 1 else " AND ".join(f"({item})" for item in found)
                yield f"crate (in {wheel})", part["name"], part["version"], license
            elif part["type"] == "library" and "download_url=file" not in part.get("purl", ""):
                if (f"{part['name']} (in {wheel})", part["version"]) not in reviewed:
                    problems.append(f"{wheel} contains {part['name']} {part['version']}: add it to tools/runtime-licenses.txt")


def runtime_text(name: str, version: str, work: Path) -> str:
    """The text of CPython, of a library in it (from the release that built it), or of the OpenSSL in cryptography."""
    if name == "cpython":
        return notices.read(work / "cpython-license.txt")
    library, _, host = name.partition(" (in ")
    if host == "cpython)":
        library = {"openssl": "openssl-3", "xz": "liblzma"}.get(library, library)
        release = (work / "cpython-build").read_text().strip()
        url = f"astral-sh/python-build-standalone/{release}/LICENSE.{library}.txt"
    elif library == "openssl":
        url = f"openssl/openssl/openssl-{version}/LICENSE.txt"
    else:
        sys.exit(f"Error: tools/licenses.py does not know where the license text of {name} is")
    return notices.download(f"https://raw.githubusercontent.com/{url}").decode()


def main():
    work = Path(sys.argv[1])
    shipped = json.loads((work / "shipped.json").read_text())
    installed = debs(work / "status.d")
    lock_file = ROOT / "web/package-lock.json"  # absent in a provider, which has no frontend
    lock = json.loads(lock_file.read_text()) if lock_file.exists() else {"packages": {}}
    exceptions = {}
    for line in (ROOT / "tools/license-exceptions.txt").read_text().splitlines():
        if line.strip() and not line.startswith("#"):
            name, license, *_ = line.split(maxsplit=2)
            exceptions[name] = license
    rows = [(item["ecosystem"], item["name"], item["version"], item["license"] or "") for item in shipped]
    problems = []
    runtime_rows = list(runtime(installed, problems))
    crates = list(dict.fromkeys(bundled(work / "pypi", {row[1:3] for row in runtime_rows}, problems)))
    rows += crates + list(npm(lock))
    for kind, name, version, license in rows:
        if not (acceptable(license) or exceptions.get(name) == license):
            problems.append(f"{kind} {name} {version}: {license or 'no license declared'}")
    for kind, name, version, license, reason in runtime_rows:
        if not license or not (acceptable(license) or reason):
            problems.append(f"{kind} {name} {version}: {license or 'no license declared'} needs a reviewed reason")
    packages = [(item["name"], item["version"], item["license"], work / "pypi" / item["name"]) for item in shipped]
    with tempfile.TemporaryDirectory() as unpacked:
        packages += [(name, version, license, notices.crate(name, version, Path(unpacked))) for _, name, version, license in crates]
        texts = notices.bundle(
            "Third-party software in the backend image of this plugin, with its license texts.\n"
            "Generated by `bash tools/licenses.sh`. The frontend module carries its own.",
            packages, ROOT / "licenses/reviewed", problems,
            plain=[(name, version, license, runtime_text(name, version, work))
                   for kind, name, version, license, _ in runtime_rows if kind == "runtime"]
            + list(notices.debian(work / "share", [row[1:4] for row in runtime_rows if row[0] == "deb"])))
    lines = ["# Third-party licenses", "",
             "Generated by `bash tools/licenses.sh`: shipped backend packages, web/package-lock.json, and the reviewed",
             "runtime table tools/runtime-licenses.txt (checked against the pinned runtime base image).", "",
             "## Packages", "",
             "| Ecosystem | Package | Version | License |", "| --- | --- | --- | --- |"]
    lines += [f"| {kind} | {name} | {version} | {license or 'undeclared'} |" for kind, name, version, license in rows]
    lines += ["", "## Runtime image", "", "| Kind | Component | Version | License | Exception |", "| --- | --- | --- | --- | --- |"]
    lines += [f"| {kind} | {name} | {version} | {license} | {reason} |" for kind, name, version, license, reason in runtime_rows]
    (ROOT / "THIRD_PARTY_LICENSES.md").write_text("\n".join(lines) + "\n")
    if not problems:
        (ROOT / "THIRD-PARTY-NOTICES.txt").write_text(texts)
    for problem in problems:
        print("ERROR license needs review:", problem)
    if problems:
        sys.exit("Replace the dependency, or record a reviewed exception (see the docstring of tools/licenses.py) or a "
                 "reviewed text in licenses/reviewed.")
    print(f"PASS {len(rows) + len(runtime_rows)} third-party components have acceptable or reviewed licenses; "
          "wrote THIRD_PARTY_LICENSES.md and THIRD-PARTY-NOTICES.txt")


if __name__ == "__main__":
    main()

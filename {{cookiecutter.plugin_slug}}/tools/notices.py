"""The license texts of third-party packages, for tools/licenses.py, which writes them to THIRD-PARTY-NOTICES.txt.

A package's text is every license, copyright and notice file that it ships, or the license section of its README. A
package that ships none needs the file licenses/reviewed/NAME-VERSION.txt, reviewed for exactly that version ("/" in a
name is written "__"). Without either, tools/licenses.sh fails.
"""
import io
import json
from pathlib import Path
import re
import tarfile
import urllib.error
import urllib.request

RULE = "-" * 78
NAMED = re.compile(r"(un)?licen[cs]es?([._-].*)?|copying([._-].*)?|copyright([._-].*)?|notice([._-].*)?|ofl([._-].*)?", re.I)
CODE = re.compile(r"\.(rs|py|js|mjs|cjs|ts|json|html?|toml|css|map)$", re.I)
# How a license begins and ends, in its own words (as in the platform's notices.mjs): a name or a link is no text.
LICENSES = [re.compile(".*".join(parts), re.I) for parts in (
    ("permission is hereby granted, free of charge", "dealings (in|with) the (font )?software"),  # MIT, BSL-1.0, OFL-1.1
    ("permission is hereby granted, free of charge", "prior written authorization of the copyright holder"),  # Unicode
    ("permission to use, copy, modify,?( and/or| and|/or)? distribute", "use or performance of this software"),  # ISC
    ("permission is granted to anyone to use this software", "removed or altered from any source distribution"),  # Zlib
    ("redistribution and use in source and binary forms", "even if advised of the possibility of such damage"),  # BSD
    ("terms and conditions for use, reproduction, and distribution", "accepting any such warranty or additional liability"),
    ("mozilla public license", "covered software", "as defined by the mozilla public license, v. 2.0"),
    ("this is free and unencumbered software", "dealings in the software"),  # Unlicense
    ("creative commons", "affirmer", "duty or obligation with respect to this cc0"),  # CC0-1.0
    ("each contributor licenses you", "under any kind of legal claim"),  # BlueOak-1.0.0
    ("data recipient may use, modify, and share", "results means any outcome obtained by computational analysis"),
    ("python software foundation license version 2", "agrees to be bound by the terms and conditions of this license"),
    ("the artistic license 2.0", "everyone is permitted to copy and distribute", "disclaimer of warranty"),
    ("gnu (lesser |library |affero )?general public license", "terms and conditions", "end of terms and conditions"),
)]


def is_license(text: str) -> bool:
    plain = re.sub(r"[\s>*#\"“”]+", " ", text)
    return any(license.search(plain) for license in LICENSES)


def files(directory: Path):
    """The license files of a package, also those in a directory named like licenses."""
    for path in sorted(directory.iterdir()):
        if NAMED.fullmatch(path.name):
            if path.is_dir():
                yield from sorted(item for item in path.rglob("*") if item.is_file())
            elif not CODE.search(path.name):
                yield path


def read(path: Path) -> str:
    lines = path.read_bytes().decode("utf-8", "replace").replace("\r\n", "\n").replace("\f", "\n").split("\n")
    return "\n".join(line.rstrip() for line in lines).strip("\n")


def own(directory: Path) -> list[str]:
    """What a package ships about its license: its files, or else the README or list of authors that has the text."""
    found = [read(path) for path in files(directory)]
    if not any(map(is_license, found)):
        for path in sorted(directory.iterdir()):
            if path.is_file() and re.fullmatch(r"(readme|authors)([._-].*)?", path.name, re.I) and is_license(text := read(path)):
                section = re.split(r"^(?=#+ .*licen[cs]e)", text, flags=re.I | re.M)[-1]
                found.append(section if is_license(section) else text)
    return [text for text in found if text]


def bundle(title: str, packages, reviewed: Path, problems: list[str], plain=()) -> str:
    """All texts, each once with everything that uses it. PACKAGES are (name, version, license, directory or None).

    PLAIN are (name, version, license, text) whose text the caller has read, such as Debian's copyright files.
    """
    texts: dict[str, list[str]] = {}
    for name, version, license, directory in packages:
        found = own(directory) if directory else []
        if not any(map(is_license, found)):
            review = reviewed / f"{name.replace('/', '__')}-{version}.txt"
            if not review.is_file() or not is_license(read(review)):
                problems.append(f"{name} {version} ({license or 'no license declared'}): no license text. Put it into "
                                f"licenses/reviewed/{review.name}")
                continue
            found.append(read(review))
        for text in dict.fromkeys(found):
            texts.setdefault(text, []).append(f"{name} {version} ({license})")
    for name, version, license, text in plain:
        if text.strip():
            texts.setdefault(text.strip("\n"), []).append(f"{name} {version} ({license})")
        else:
            problems.append(f"{name} {version} ({license}): its license text is empty or missing")
    return title + "\n" + "".join(f"\n{RULE}\n{chr(10).join(dict.fromkeys(users))}\n{RULE}\n\n{text}\n" for text, users in texts.items())


def debian(share: Path, rows):
    """The copyright file of each Debian package (name, version, license), and the common texts that they refer to."""
    for name, version, license in rows:
        path = share / "doc" / name / "copyright"
        yield f"Debian package {name}", version, license, read(path) if path.is_file() else ""
    for path in sorted((share / "common-licenses").iterdir()):
        if path.is_file() and not path.is_symlink():
            yield "Debian common license", path.name, "referred to by the copyright files above", read(path)


def download(url: str) -> bytes:
    with urllib.request.urlopen(url, timeout=60) as answer:
        return answer.read()


def crate(name: str, version: str, directory: Path) -> Path:
    """Unpack a published crate and return its directory. Without a text in it, add its repository's, at its commit."""
    with tarfile.open(fileobj=io.BytesIO(download(f"https://static.crates.io/crates/{name}/{name}-{version}.crate"))) as archive:
        archive.extractall(directory, filter="data")
    root = directory / f"{name}-{version}"
    if not any(map(is_license, own(root))):
        repository = re.search(r'^repository = "https://github\.com/([^/"]+/[^/"]+)', (root / "Cargo.toml").read_text(), re.M)
        commit = root / ".cargo_vcs_info.json"
        if repository and commit.is_file():
            github(repository[1].removesuffix(".git"), json.loads(commit.read_text())["git"]["sha1"], root)
    return root


def github(repository: str, ref: str, directory: Path, names=("LICENSE", "LICENSE.md", "LICENSE.txt", "LICENSE-MIT", "COPYING")):
    """Save the license files at the top of a GitHub repository at REF (a commit, tag or HEAD) as LICENSE-NAME."""
    directory.mkdir(parents=True, exist_ok=True)
    for name in names:
        try:
            content = download(f"https://raw.githubusercontent.com/{repository}/{ref}/{name}")
        except urllib.error.HTTPError as error:
            if error.code != 404:
                raise
            continue
        (directory / ("LICENSE-" + name.replace("/", "-"))).write_bytes(content)

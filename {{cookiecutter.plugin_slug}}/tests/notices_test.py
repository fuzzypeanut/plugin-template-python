"""Tests of tools/notices.py: a missing license text must stop tools/licenses.sh. Run by tests/run.sh."""
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import notices  # noqa: E402

MIT = 'Permission is hereby granted, free of charge, to any person. THE SOFTWARE IS PROVIDED "AS IS".\nOTHER DEALINGS IN THE\nSOFTWARE.\n'


class Notices(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.reviewed = self.root / "reviewed"
        self.reviewed.mkdir()

    def package(self, name, **files):
        directory = self.root / name
        directory.mkdir()
        for path, text in files.items():
            (directory / path).write_text(text)
        return name, "1.0.0", "MIT", directory

    def bundle(self, *packages, plain=()):
        problems = []
        return notices.bundle("Title", packages, self.reviewed, problems, plain), problems

    def test_every_license_and_notice_file_is_taken_and_equal_texts_appear_once(self):
        text, problems = self.bundle(self.package("a", LICENSE="Copyright A\n" + MIT, NOTICE="Made by A"),
                                     self.package("b", COPYING=MIT), self.package("c", LICENSE_MIT=MIT))
        self.assertEqual(problems, [])
        self.assertIn("Copyright A", text)
        self.assertIn("Made by A", text)
        self.assertIn("b 1.0.0 (MIT)\nc 1.0.0 (MIT)\n", text)

    def test_a_package_without_a_text_is_a_problem(self):
        for number, files in enumerate(({}, {"LICENSE": "MIT, see https://opensource.org/licenses/MIT"}, {"NOTICE": "Made by A"},
                                        {"LICENSE": MIT[:60]}, {"README.md": "## License\n\nMIT"}, {"license.py": MIT})):
            text, problems = self.bundle(self.package(f"p{number}", **files))
            self.assertEqual(len(problems), 1, files)
            self.assertIn(f"licenses/reviewed/p{number}-1.0.0.txt", problems[0])
        self.assertEqual(len(self.bundle(("x", "1.0.0", "", None))[1]), 1)

    def test_a_reviewed_text_counts_for_its_version_only_and_must_be_a_license(self):
        (self.reviewed / "@s__a-1.0.0.txt").write_text(MIT)
        (self.reviewed / "b-1.0.0.txt").write_text("MIT")
        self.assertEqual(self.bundle(("@s/a", "1.0.0", "MIT", None))[1], [])
        self.assertEqual(len(self.bundle(("@s/a", "1.0.1", "MIT", None))[1]), 1)
        self.assertEqual(len(self.bundle(("b", "1.0.0", "MIT", None))[1]), 1)

    def test_the_readme_counts_when_it_has_the_text(self):
        text, problems = self.bundle(self.package("a", **{"README.md": "# A\n\nUsage\n\n## License\n\n" + MIT}))
        self.assertEqual(problems, [])
        self.assertNotIn("Usage", text)

    def test_an_empty_text_and_a_debian_package_without_a_copyright_file_are_problems(self):
        (self.root / "doc/present").mkdir(parents=True)
        (self.root / "doc/present/copyright").write_text("Public domain.")
        (self.root / "common-licenses").mkdir()
        (self.root / "common-licenses/GPL-3").write_text("GPL")
        plain = notices.debian(self.root, [("present", "1", "X"), ("absent", "1", "X")])
        text, problems = self.bundle(plain=[*plain, ("runtime", "1", "X", " \n")])
        self.assertIn("Public domain.", text)
        self.assertIn("Debian common license GPL-3", text)
        self.assertEqual([problem.split(" 1 ")[0] for problem in problems], ["Debian package absent", "runtime"])


unittest.main()

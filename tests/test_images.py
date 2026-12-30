import tempfile
import unittest
from pathlib import Path
from struct import pack

from digibib.dki import MAGIC, decode
from digibib.images import Illustrations, read_archive


def archive(version, name, picture, kind, *, length=None):
    offset = 32 + 95
    entry = bytes((len(name),)) + name
    entry = entry.ljust(30, b"\0")
    entry += pack("<HHIIB", 4, 4, offset, len(picture) if length is None else length, kind)
    return pack("<III", MAGIC, version, 1).ljust(32, b"\0") + entry.ljust(95, b"\0") + picture


class IllustrationTokenTest(unittest.TestCase):
    def test_block_and_inline_pictures(self):
        body = (
            b"\x01\x04Text"
            b"\x0a\x84\x03\x9c\x02\x0cHELL0299.png$"
            b"\x86\x2b\x00\x28\x00\x0cBR10012f.png"
            b"\x03"
        )
        page = decode(body, modern=True)
        self.assertEqual(page.illustrations, ("HELL0299.png", "BR10012f.png"))
        self.assertEqual(page.text, "Text")


class ArchiveTest(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.data = self.root / "Data"
        self.images = self.root / "Images"
        self.data.mkdir()
        self.images.mkdir()

    def test_archive_versions_and_picture_kinds(self):
        for version, kind in ((239, 2), (270, 1), (287, 5), (380, 10)):
            with self.subTest(version=version, kind=kind):
                (self.images / "images.lib").write_bytes(archive(version, b"bl10009a", b"picture", kind))
                found = Illustrations(self.data).read("BL10009a.jpg")
                self.assertEqual(found.read(), b"picture")

    def test_unknown_version_and_truncated_picture_are_skipped(self):
        path = self.images / "images.lib"
        path.write_bytes(archive(9999, b"bl10009a", b"picture", 2))
        self.assertEqual(read_archive(path), {})
        path.write_bytes(archive(324, b"bl10009a", b"picture", 2, length=5000))
        self.assertEqual(read_archive(path), {})

    def test_numbered_folders_below_huge(self):
        folder = self.images / "Huge" / "01"
        folder.mkdir(parents=True)
        (folder / "MWM00387.jpg").write_bytes(b"picture")
        self.assertEqual(Illustrations(self.data).read("MWM00387.jpg"), folder / "MWM00387.jpg")

    def test_hyphenated_reference_and_footnote_anchor(self):
        (self.images / "VS01_000.BMP").write_bytes(b"picture")
        illustrations = Illustrations(self.data)
        self.assertEqual(illustrations.find("vs01-000.bmp"), self.images / "VS01_000.BMP")
        self.assertIsNone(illustrations.find("f1"))


if __name__ == "__main__":
    unittest.main()

"""Locate loose illustrations and read the IMAGES.LIB directory (versions 239 to 380)."""
from io import BytesIO
from pathlib import Path, PureWindowsPath
from struct import unpack_from

from .dki import MAGIC
from .library import named_child

SUFFIXES = {".bmp", ".gif", ".jpeg", ".jpg", ".png", ".tif", ".tiff"}


def to_ppm(image, width: int, height: int) -> bytes:
    """Convert a Pillow image to the binary PPM format built into Tk."""
    image.thumbnail((width, height))
    rgb = image.convert("RGB")
    header = f"P6\n{rgb.width} {rgb.height}\n255\n".encode("ascii")
    return header + rgb.tobytes()


def image_name(reference: str) -> PureWindowsPath:
    return PureWindowsPath(reference.strip("\x00 "))


class Illustrations:
    def __init__(self, folder: Path):
        self.loose = {}
        self.packed = {}
        directories = (folder, folder.parent) if folder.name.casefold() == "data" else (folder,)
        for directory in directories:
            images = named_child(directory, "images")
            if images is None or not images.is_dir():
                continue
            for entry in images.iterdir():
                if entry.is_dir() and entry.name in ("1", "2", "3", "4"):
                    self.index_files(entry.iterdir(), int(entry.name))
                elif entry.is_dir() and entry.name.casefold() == "huge":
                    # "Kunst für Kenner" keeps its pictures in numbered subfolders.
                    for part in entry.iterdir():
                        if part.is_dir() and not part.name.startswith("@"):
                            self.index_files(part.iterdir(), 5)
                elif entry.is_file():
                    self.index_files((entry,), 0)
            for entry in images.iterdir():
                if entry.name.casefold() == "images.lib" and entry.is_file():
                    for stem, (offset, length) in read_archive(entry).items():
                        self.packed.setdefault(stem, (entry, offset, length))

    def index_files(self, entries, level):
        for entry in entries:
            if entry.suffix.casefold() not in SUFFIXES or (level < 5 and not entry.is_file()):
                continue
            for key in (entry.name.casefold(), entry.stem.casefold()):
                if key not in self.loose or level > self.loose[key][0]:
                    self.loose[key] = level, entry

    def find(self, reference: str) -> Path | tuple[Path, int, int] | None:
        """Return a loose file or an archive slice without reading the picture."""
        name = image_name(reference)
        stem = name.stem.casefold()
        # Early discs refer to VS01-000 but store VS01_000.
        alternative = stem.replace("-", "_")
        file = (self.loose.get(name.name.casefold()) or self.loose.get(stem)
                or self.loose.get(alternative))
        if file:
            return file[1]
        return self.packed.get(stem) or self.packed.get(alternative)

    def read(self, reference: str) -> Path | BytesIO | None:
        found = self.find(reference)
        if not isinstance(found, tuple):
            return found
        archive, offset, length = found
        with archive.open("rb") as file:
            file.seek(offset)
            return BytesIO(file.read(length))


def read_archive(path: Path) -> dict[str, tuple[int, int]]:
    # Observed on DB012 to DB098. Each entry has a name and five 13-byte rendition slots.
    with path.open("rb") as file:
        header = file.read(32)
        if len(header) != 32:
            return {}
        magic, version, count = unpack_from("<III", header)
        file_size = path.stat().st_size
        table_end = 32 + count * 95
        if magic != MAGIC or not 200 <= version < 400 or table_end > file_size:
            return {}
        index = {}
        for _ in range(count):
            entry = file.read(95)
            if len(entry) != 95 or not 1 <= entry[0] < 10:
                return {}
            stem = entry[1:1 + entry[0]].decode("cp1252", errors="replace").casefold()
            variants = []
            for slot in range(30, 95, 13):
                width, height, offset, length, kind = unpack_from("<HHIIB", entry, slot)
                if (1 <= kind <= 10 and width and height and table_end <= offset
                        and 0 < length <= 32 * 1024 * 1024 and offset + length <= file_size):
                    variants.append((width * height, offset, length))
            if variants:
                _, offset, length = max(variants)
                index[stem] = offset, length
    return index

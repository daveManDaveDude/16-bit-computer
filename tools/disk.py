"""Passive disk format shared by the reference testbench and the Tang Nano 20K."""
from dataclasses import dataclass
from pathlib import Path


def sectors(entry: Path):
    """Yield the directory and the source words. No lexing or parsing in the host."""
    entry = entry.resolve()
    others = sorted(p for p in entry.parent.glob("*.gl")
                    if p != entry and p.is_file() and not p.is_symlink())
    files = [entry, *others]
    if len(files) > 31:
        raise ValueError("At most 31 mounted files")
    yield 0, len(files)
    for bank, file in enumerate(files, 1):
        if file.stat().st_size > 262144:
            raise ValueError(f"Source page is too large: {file.name}")
        text = file.read_text(encoding="utf-8")
        if len(file.name) >= 128 or len(text) >= 65534 or "\0" in text:
            raise ValueError(f"Invalid source page {file.name}")
        for base, content in ((bank * 128, file.name), (bank << 16, text)):
            for offset, char in enumerate(content):
                yield base + offset, min(ord(char), 65535)


@dataclass
class Output:
    words: list[int]
    steps: int
    ram: int
    tokens: int
    data_start: int

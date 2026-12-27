"""Boot the Glimmer compiler on the Python and Verilog G16 with only a disk attached."""
import argparse
from array import array
from dataclasses import dataclass
from pathlib import Path

from genesis.glimmer import compile_file
from genesis.isa import Image, hex_words
from genesis.machine import Machine
from .fpga import BUILD, ROOT, run


def sectors(entry: Path):
    """Yield the directory and the source words. No lexing or parsing in the host."""
    others = sorted(p for p in entry.parent.glob("*.gl") if p != entry and p.is_file())
    files = [entry, *others]
    if len(files) > 31:
        raise ValueError("At most 31 mounted files")
    yield 0, len(files)
    for bank, file in enumerate(files, 1):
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


def simulate(compiler, source):
    """Independent instruction engine and plain word device."""
    cpu = Machine(compiler)
    disk = array("H", [0]) * (1 << 24)
    for addr, value in sectors(source):
        disk[addr] = value
    state = addr = 0
    while not cpu.halted:
        if cpu.steps >= 100_000_000:
            raise TimeoutError(f"Runaway compiler at {cpu.pc:04x}")
        op = cpu.rom[cpu.pc]
        if op == 33:
            if state != 2:
                raise ValueError("Read without an address")
            cpu.input = disk[addr]
            state = 0
        cpu.step()
        if op == 34:
            value = cpu.stream.pop()
            if state == 0:
                if value > 255:
                    raise ValueError("Page overflow")
                addr = value << 16
            elif state == 1:
                addr |= value
            else:
                if addr < 32 << 16:
                    raise ValueError("Source page is read-only")
                disk[addr] = value
            state = (state + 1) % 3
    size, ram, error, file, line, tokens, _, _, start = disk[0xff0000:0xff0009]
    if error:
        raise ValueError(f"Forge error {error} in file {file} line {line}")
    if not 0 < size <= 16384 or state or cpu.sp or cpu.rp:
        raise ValueError("Bad compiler result")
    return Output(list(disk[0xc80000:0xc80000+size]), cpu.steps, ram, tokens, start)


def rtl(compiler, source):
    """Feed only program memory and raw disk words to Icarus."""
    (BUILD / "forge-rtl.hex").write_text(hex_words(Image(compiler).padded()), encoding="ascii")
    with (BUILD / "forge-rtl.in").open("w", encoding="ascii") as dst:
        for addr, value in sectors(source):
            dst.write(f"{addr:06x} {value:04x}\n")
    log = run(["vvp", "build/forge-rtl.vvp"])
    if "RTL produced" not in log:
        raise RuntimeError(log[-500:])
    results = (BUILD / "forge-rtl.out").read_text(encoding="ascii").splitlines()
    fields = [int(n) for n in results[0].split()]
    return Output([int(s, 16) for s in results[1:]], *fields)


def verify(full=False):
    BUILD.mkdir(exist_ok=True)
    run(["iverilog", "-g2012", "-s", "forge_tb", "-o", "build/forge-rtl.vvp",
         "rtl/cpu.v", "tests/forge_tb.v"])
    forge = ROOT / "compiler/forge.gl"
    compiler = compile_file(forge).image.words
    jobs = [("sprite", ROOT / "examples/hello.gl")]
    if full:
        jobs += [("stage1", forge), ("stage2", forge), ("boot", ROOT / "software/boot.gl")]
    for name, path in jobs:
        print(f"Compiling {path.name} on G16 ({name})", flush=True)
        reference = compile_file(path)
        result = simulate(compiler, path)
        hardware = rtl(compiler, path)
        if result != hardware:
            raise AssertionError(f"{name}: Python and RTL execution results differ")
        if (hardware.words, hardware.ram, hardware.data_start) != (
                reference.image.words, reference.used, reference.data_start):
            raise AssertionError(f"{name}: output does not match the seed compiler")
        (BUILD / f"rtl.{name}.hex").write_text(hex_words(hardware.words), encoding="ascii", newline="\n")
        print(f"PASS {name}: {hardware.steps:,} retirements, {len(hardware.words):,} identical ROM words",
              flush=True)
        if path == forge:
            compiler = hardware.words


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--full", action="store_true", help="also self-compile twice, then build Sundiver")
    verify(ap.parse_args().full)

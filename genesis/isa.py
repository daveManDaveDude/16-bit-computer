"""Encoding and two-pass assembler for the G16 word machine."""
from dataclasses import dataclass, field
import re

ROM_SIZE, RAM_SIZE, STACK_SIZE = 16384, 4096, 32
SYS = ("nop halt show push pop tax txa ret neg inv not keys ticks read put sfx "
       "add sub and or xor shl shr eq ne lt le gt ge ult ugt sar "
       "lit input out jmpa incx decx").split()
DIRECT = "ldi ld st ldx stx addi jz".split()
OPS = {name: index for index, name in enumerate(SYS)}
OPS.update({name: i << 12 for i, name in enumerate(DIRECT, 1)})
OPS.update(jmp=0x8000, call=0xc000)
IDENT = r"[a-zA-Z_][a-zA-Z_0-9.]*"


def signed(n):
    return ((n + 32768) & 65535) - 32768


def hex_words(values):
    return "".join(f"{v & 65535:04x}\n" for v in values)


@dataclass
class Image:
    words: list[int]
    labels: dict[str, int] = field(default_factory=dict)
    source: dict[int, int] = field(default_factory=dict)

    def padded(self, size=ROM_SIZE):
        if len(self.words) > size:
            raise ValueError(f"ROM overflow: {len(self.words)} words, limit {size}")
        return self.words + [OPS["halt"]] * (size - len(self.words))


def number(token, labels):
    if token in labels:
        return labels[token]
    if re.fullmatch(r"[+-]?\d+", token):
        return int(token)
    try:
        return int(token, 0)
    except ValueError:
        raise ValueError(f"undefined symbol or invalid integer {token!r}") from None


def assemble(text, limit=ROM_SIZE):
    labels, statements, source = {}, [], {}
    pc = 0
    for lineno, raw in enumerate(text.splitlines(), 1):
        line = raw.partition(";")[0].strip().lower()
        while ":" in line:
            label, _, line = line.partition(":")
            label = label.strip()
            if not re.fullmatch(IDENT, label) or label in labels:
                raise ValueError(f"line {lineno}: invalid or duplicate label {label!r}")
            labels[label] = pc
            line = line.strip()
        if not line:
            continue
        op, *args = line.split()
        if op not in OPS and op != ".word":
            raise ValueError(f"line {lineno}: unknown instruction {op!r}")
        if len(args) != int(op in DIRECT or op in ("jmp", "call", "lit", ".word")):
            raise ValueError(f"line {lineno}: wrong operand count for {op}")
        statements.append((lineno, op, args))
        source[pc] = lineno
        pc += 2 if op == "lit" else 1
    if pc > limit:
        raise ValueError(f"ROM overflow: {pc} words, limit {limit}")
    words = []
    for lineno, op, args in statements:
        try:
            val = number(args[0], labels) if args else 0
            if op in (".word", "lit"):
                if not -32768 <= val <= 65535:
                    raise ValueError("word outside -32768..65535")
                if op == "lit":
                    words.append(OPS["lit"])
                words.append(val & 65535)
                continue
            if op == "jz":
                # Branch operands are always absolute, including numeric ones.
                val = ((val - len(words) - 1 + 8192) & 16383) - 8192
            if op in ("jz", "addi"):
                if not -2048 <= val <= 2047:
                    raise ValueError(f"{op} displacement out of range")
                val &= 4095
            elif not 0 <= val < (16384 if op in ("jmp", "call") else 4096):
                raise ValueError(f"bad operand for {op}")
            words.append(OPS[op] | val)
        except ValueError as e:
            raise ValueError(f"line {lineno}: {e}") from None
    return Image(words, labels, source)


def decode(word, pc=0, following=None):
    """Return a round-trippable assembly statement and its length."""
    group = word >> 12
    arg = word & 4095
    if group == 0:
        if word == OPS["lit"]:
            if following is not None:
                return f"lit 0x{following:04x}", 2
        elif word < len(SYS):
            return SYS[word], 1
        return f".word 0x{word:04x}", 1
    if group >= 8:
        return f"{'call' if group >= 12 else 'jmp'} 0x{word & 16383:04x}", 1
    if group >= 6 and arg >= 2048:
        arg -= 4096
    if group == 7:
        arg = (pc + 1 + arg) & 16383
    return f"{DIRECT[group-1]} {arg}", 1


def disassemble(words):
    pc = 0
    while pc < len(words):
        name, length = decode(words[pc], pc, words[pc+1] if pc+1 < len(words) else None)
        yield f"    {name:<18} ; {pc:04x}  {words[pc]:04x}"
        pc += length

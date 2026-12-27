"""Storage built from two-input NAND gates.

One Python integer is a vector of independent wires. For a register each
lane is one bit. In a memory bit plane each lane is one row. This avoids
creating a Python object for every gate in a 4K by 16-bit lattice.
"""
from functools import lru_cache


def latch(q, d, enable, mask):
    """Transparent D latch. The two feedback nodes settle in two gate delays."""
    # All complements are NANDs with the inputs tied.
    nd = mask ^ (d & d)
    s = mask ^ (enable & d)
    r = mask ^ (enable & nd)
    nq = mask ^ (q & q)
    for _ in range(2):
        q, nq = mask ^ (s & nq), mask ^ (r & q)
    if q ^ nq != mask:
        raise RuntimeError("unsettled latch")
    return q


def clock(q, d, mask=65535, enable=None):
    """Pulse the master, close it, then pulse the slave. The phases never overlap."""
    if enable is None:
        enable = mask
    master = latch(q, d, enable, mask)
    # With both phases low the two cells hold their existing outputs.
    return latch(q, master, enable, mask)


@lru_cache(maxsize=8)
def decoder(bits):
    """Masks of rows with address bit n equal to 0 or 1."""
    mask = (1 << (1 << bits)) - 1
    planes = []
    for i in range(bits):
        run = (1 << (1 << i)) - 1
        even = (mask // ((1 << (2 << i)) - 1)) * run
        planes.append((even, mask ^ even))
    return mask, planes


class CellBank:
    """One-hot word lines, parallel D cells, AND/OR readout. Write on a pulse."""

    def __init__(self, bits, width=16, rom=None):
        self.mask, self.lines = decoder(bits)
        self.planes = [0]*width
        self.readonly = rom is not None
        if self.readonly:
            if len(rom) != 1 << bits:
                raise ValueError("ROM depth does not match address pins")
            # Fixed rails, packed at construction only.
            for i, word in enumerate(rom):
                while word:
                    bit = word & -word
                    self.planes[bit.bit_length()-1] |= 1 << i
                    word ^= bit

    def select(self, address):
        if not 0 <= address < len(self):
            raise IndexError(address)
        mask = self.mask
        active = mask
        for zero_one in self.lines:
            # Each lane feeds the address pin or its inverse into the AND.
            inv = mask ^ (active & zero_one[address & 1])
            active = mask ^ (inv & inv)
            address >>= 1
        return active

    def __getitem__(self, address):
        if isinstance(address, slice):
            return [self[n] for n in range(*address.indices(len(self)))]
        word_line = self.select(address)
        result = 0
        for i, plane in enumerate(self.planes):
            # bool is a reduction OR. Only one word line can be high.
            result |= bool(plane & word_line) << i
        return result

    def __setitem__(self, address, value):
        if self.readonly:
            raise TypeError("cartridge is read only")
        word_line = self.select(address)
        for i, q in enumerate(self.planes):
            data = self.mask if (value >> i) & 1 else 0
            self.planes[i] = clock(q, data, self.mask, word_line)

    def __len__(self):
        return 1 << len(self.lines)

    def __eq__(self, other):
        if isinstance(other, CellBank):
            return self.mask == other.mask and self.planes == other.planes
        return len(self) == len(other) and all(v == other[i] for i, v in enumerate(self))


def ripple_increment(word, width=16):
    """A chain of half-adders. XOR is four NANDs and carry a shared NAND + NOT."""
    carry = 1
    result = 0
    for i in range(width):
        bit = word >> i & 1
        n = 1 ^ (bit & carry)
        left, right = 1 ^ (n & bit), 1 ^ (n & carry)
        result |= (1 ^ (left & right)) << i
        carry = 1 ^ (n & n)
    return result

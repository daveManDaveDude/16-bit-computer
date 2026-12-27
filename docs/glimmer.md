# Programming in Glimmer

Glimmer is the compiled language of Beacon, Orbit BASIC and Sundiver.
A hand-written lexer, precedence parser, name resolver and code generator
produce G16 assembly. A separate two-pass assembler resolves labels and
checks operands. The same compiler records source locations and symbols
for the browser. No host scripting language runs the game rules.

The [Forge compiler](forge.md) implements this language a second time in
Glimmer itself. It runs on G16 and emits machine words directly. To try it,
choose Studio and New program in Genesis.html, paste the example and press
Ctrl + Enter. The source and memory tabs can inspect your new cartridge.

## First program

```vb
const rounds = 4
var sequence[rounds]

proc advance(v)
  return v*3+1
end

proc main()
  var i, n
  n = 1
  for i = 0 to rounds-1
    n = advance(n)
    sequence[i] = n
    out(n)
  end
end
```

Save as demo.gl and run `python -m genesis run demo.gl`. The output words
are 0004, 000D, 0028 and 0079. Execution starts with a CALL to main and
ends with HALT when main returns. For generated assembly pass
`python -m genesis compile demo.gl -S`. The [minimal sprite](../examples/hello.gl)
uses hardware ports directly. [Beacon firmware](../software/bios.gl) has
reusable drawing, number formatting, random number and controller routines.

## Syntax and semantics

* One statement per line. Names are case insensitive. Comments start with #,
  an apostrophe or two slashes. Double-quoted strings are zero-terminated
  words in program ROM and evaluate to their word address.
* Top-level declarations are const, var, proc and include "filename.gl".
  Includes expand once relative to their parent. A constant expression may
  use earlier constants. Put procedure-local var declarations before code.
* Variables are 16-bit words, initially zero. Arrays use a constant size and
  zero-based subscripts. Constant indices are checked at compile time. Code
  must bound dynamic indices. @name returns a RAM word address. peek(a) and
  poke(a,v) access RAM. read(a) reads ROM.
* All assignment uses = with an optional leading let. Parenthesized calls take comma-separated arguments.
  Procedures pass arguments by value and can return a word with return expr.
  Bare return is for procedures whose result is ignored. Procedure variables
  use static locations. The compiler saves recursive activation data on the
  operand stack for calls within recursive paths. Keep nesting and expressions
  within the two 32-entry stacks. There is no runtime stack overflow trap.
* Blocks use if / elseif / else / end, while / end and inclusive
  for i = a to b step k / end. The optional step is a signed nonzero constant.
  The ending bound is evaluated at each iteration. break and continue target
  the innermost loop. Use bounded counters to avoid wrapping forever.
* Decimal, 0x hexadecimal and 0b binary literals fit in one word. Arithmetic
  wraps modulo 65536. Relational comparisons use signed order unless ult or
  ugt is specified. Division and remainder are unsigned. A zero divisor
  gives quotient 65535 and the dividend as remainder. Shift counts use
  their low four bits. Right shift is logical. sar(a,k) sign-extends.
* Operators from low to high precedence are bitwise or, xor, and, comparisons,
  shifts, addition/subtraction, multiplication/division/remainder and unary
  operations. The bitwise aliases are |, ^ and &. Equality uses = or ==,
  inequality uses != or <>. Unary ! or not tests for zero, and ~ complements
  all bits. Both operands always evaluate. Comparisons return 0 or 1.
  Normalize a key mask before combining it with a Boolean, as in
  `if ((pad & 8) != 0) & (charge = 10)`.

## Hardware calls

| Call | Result or action |
| --- | --- |
| keys(), ticks(), input() | Sampled game controls, frame number, auxiliary port |
| read(addr), peek(addr), poke(addr,value) | Program ROM read, work RAM read or write |
| put(word), show() | Append a display word or swap the complete page |
| sfx(id), out(word) | Trigger an effect or write the general output port |
| ult(a,b), ugt(a,b), sar(a,k) | Unsigned comparisons and arithmetic shift |
| halt() | Stop the processor until reset |

See [hardware reference](architecture.md) for the display word format.
The compiler emits inlined G16 instructions for these calls. It includes
original shift/add multiplication and unsigned division helpers only when
a program needs them.

## Build tools

```sh
python -m genesis asm examples/sum.asm -o sum.hex
python -m genesis dis sum.hex -o sum.asm
python -m genesis run sum.asm --gates
python -m genesis compile examples/hello.gl -o hello.hex
python -m genesis run hello.hex --frames 45 --keys 0,2 --png hello.png
```

For the full game, `python -m tools.web` generates the common program and
graphics memory files, source listing, symbols, netlists and single-file
workbench under build/. The [ISA](architecture.md) explains the encoding.

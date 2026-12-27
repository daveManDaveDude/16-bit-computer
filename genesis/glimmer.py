"""Glimmer, a small structured BASIC-family language, compiled directly to G16.

There is no host-language evaluation and no game-specific instruction. The parser
builds syntax trees, resolves names in a separate pass and emits G16 assembly.
"""
from dataclasses import dataclass
from pathlib import Path
import re

from .isa import Image, assemble, signed


class CompileError(ValueError):
    pass


@dataclass(frozen=True)
class Token:
    text: str
    file: str
    line: int
    col: int

    def error(self, msg):
        return CompileError(f"{self.file}:{self.line}:{self.col}: {msg}")


TOKEN = re.compile(r'0[xX][0-9a-fA-F]+|0[bB][01]+|\d+|[a-zA-Z_]\w*|"[^"\n]*"|'
                   r'<<|>>|<=|>=|<>|!=|==|[-+*/%()=,<>&|^~!@\[\]]')


def lex(source, name="main.gl"):
    for line, raw in enumerate(source.splitlines(), 1):
        i = 0
        while i < len(raw):
            if raw[i].isspace():
                i += 1
                continue
            if raw[i] in "#'" or raw.startswith("//", i):
                break
            m = TOKEN.match(raw, i)
            if not m:
                raise CompileError(f"{name}:{line}:{i+1}: unexpected {raw[i]!r}")
            word = m[0]
            yield Token(word if word.startswith('"') else word.lower(), name, line, i+1)
            i = m.end()
        yield Token("\n", name, line, len(raw)+1)


# Keep declarations consistent with Forge's reserved tokens.
RESERVED = frozenset("const var proc if then elseif else end return while for to step "
                     "break continue include let or xor and not".split())
PREC = {symbol: level for level, symbols in enumerate((
    "or |", "xor ^", "and &", "= == <> != < > <= >=", "<< >>", "+ -", "* / %"), 1)
        for symbol in symbols.split()}
OPS = {"+": "add", "-": "sub", "&": "and", "and": "and", "|": "or", "or": "or",
       "xor": "xor", "^": "xor", "<<": "shl", ">>": "shr", "==": "eq", "=": "eq",
       "!=": "ne", "<>": "ne", "<": "lt", ">": "gt", "<=": "le", ">=": "ge",
       "*": "multiply", "/": "divide", "%": "modulo"}
BUILTINS = {"show": 0, "halt": 0, "keys": 0, "ticks": 0, "input": 0, "read": 1,
            "out": 1, "put": 1, "sfx": 1, "ult": 2, "ugt": 2, "sar": 2,
            "peek": 1, "poke": 2}


@dataclass
class Node:
    pos: Token
    kind: str
    args: tuple = ()


@dataclass
class Procedure:
    token: Token
    params: list
    variables: list
    body: list


class Parser:
    def __init__(self, tokens):
        self.tokens = list(tokens)
        self.tokens.append(Token("<eof>", "end of input", 1, 1))
        self.i = 0
        self.consts, self.variables, self.procs = [], [], []

    @property
    def at(self):
        return self.tokens[self.i]

    def take(self, text=None):
        token = self.at
        if text is not None and token.text != text:
            raise token.error(f"expected {text!r}, got {token.text!r}")
        self.i += 1
        return token

    def eat(self, symbol):
        if self.at.text == symbol:
            self.i += 1
            return True
        return False

    def identifier(self):
        if self.at.text in RESERVED or not re.fullmatch(r"[a-z_]\w*", self.at.text):
            raise self.at.error("expected a name")
        return self.take()

    def eol(self):
        self.take("\n")
        while self.eat("\n"):
            pass

    def expr(self, minimum=1):
        t = self.at
        if self.eat("("):
            result = self.expr()
            self.take(")")
        elif t.text in ("-", "!", "not", "~", "+"):
            self.take()
            result = Node(t, "unary", (self.expr(8),))
        elif self.eat("@"):
            result = Node(self.identifier(), "address")
        elif t.text[0].isdigit():
            self.take()
            n = int(t.text, 10 if t.text.isdigit() else 0)
            if n > 65535:
                raise t.error("constant exceeds one word")
            result = Node(t, "number", (n,))
        elif t.text[0] == '"':
            self.take()
            result = Node(t, "string")
        else:
            name = self.identifier()
            if self.eat("("):
                result = self.call(name)
            elif self.eat("["):
                result = Node(name, "index", (self.expr(),))
                self.take("]")
            else:
                result = Node(name, "name")
        while PREC.get(self.at.text, 0) >= minimum:
            op = self.take()
            right = self.expr(PREC[op.text]+1)
            result = Node(op, "binary", (result, right))
        return result

    def call(self, name):
        args = []
        if not self.eat(")"):
            while True:
                args.append(self.expr())
                if not self.eat(","):
                    break
            self.take(")")
        return Node(name, "call", tuple(args))

    def vars(self, target):
        while True:
            t = self.identifier()
            length = None
            if self.eat("["):
                length = self.expr()
                self.take("]")
            target.append((t, length))
            if not self.eat(","):
                break
        self.eol()

    def block(self):
        statements = []
        while self.at.text not in ("end", "else", "elseif", "<eof>"):
            t = self.at
            word = t.text
            if self.eat("if"):
                branches = []
                while True:
                    cond = self.expr()
                    self.eat("then")
                    self.eol()
                    branches.append((cond, self.block()))
                    if not self.eat("elseif"):
                        break
                otherwise = None
                if self.eat("else"):
                    self.eol()
                    otherwise = self.block()
                self.take("end")
                s = Node(t, word, (branches, otherwise))
            elif self.eat("while"):
                cond = self.expr()
                self.eol()
                body = self.block()
                self.take("end")
                s = Node(t, word, (cond, body))
            elif self.eat("for"):
                index = self.identifier()
                self.take("=")
                start = self.expr()
                self.take("to")
                finish = self.expr()
                step = self.expr() if self.eat("step") else None
                self.eol()
                body = self.block()
                self.take("end")
                s = Node(t, word, (index, start, finish, step, body))
            elif self.eat("return"):
                s = Node(t, word, () if self.at.text == "\n" else (self.expr(),))
            elif self.eat("break") or self.eat("continue"):
                s = Node(t, word)
            else:
                self.eat("let")
                name = self.identifier()
                if self.eat("("):
                    s = self.call(name)
                else:
                    index = None
                    if self.eat("["):
                        index = self.expr()
                        self.take("]")
                    self.take("=")
                    s = Node(name, "assign", (index, self.expr()))
            self.eol()
            statements.append(s)
        return statements

    def parse(self):
        while self.at.text != "<eof>":
            if self.eat("\n"):
                continue
            if self.eat("const"):
                name = self.identifier()
                self.take("=")
                self.consts.append((name, self.expr()))
                self.eol()
            elif self.eat("var"):
                self.vars(self.variables)
            elif self.eat("proc"):
                name = self.identifier()
                self.take("(")
                params, variables = [], []
                if not self.eat(")"):
                    params.append(self.identifier())
                    while self.eat(","):
                        params.append(self.identifier())
                    self.take(")")
                self.eol()
                while self.eat("var"):
                    self.vars(variables)
                body = self.block()
                self.take("end")
                self.eol()
                self.procs.append(Procedure(name, params, variables, body))
            else:
                raise self.at.error("expected const, var or proc")
        return self


def fold(op, l, r):
    if op == "add": return l+r
    if op == "sub": return l-r
    if op == "multiply": return l*r
    if op == "divide": return l//r if r else 65535
    if op == "modulo": return l%r if r else l
    if op == "shl": return l << (r & 15)
    if op == "shr": return l >> (r & 15)
    if op == "and": return l & r
    if op == "or": return l | r
    if op == "xor": return l ^ r
    if op == "eq": return int(l == r)
    if op == "ne": return int(l != r)
    if op == "lt": return int(signed(l) < signed(r))
    if op == "le": return int(signed(l) <= signed(r))
    if op == "gt": return int(signed(l) > signed(r))
    if op == "ge": return int(signed(l) >= signed(r))
    raise AssertionError(op)


def calls(tree):
    if isinstance(tree, Node):
        if tree.kind == "call":
            yield tree.pos.text
        yield from calls(tree.args)
    elif isinstance(tree, (list, tuple)):
        for child in tree:
            yield from calls(child)


@dataclass
class Program:
    image: Image
    asm: str
    symbols: dict
    constants: dict
    locations: dict
    data_start: int
    used: int


class Compiler:
    def __init__(self):
        self.lines, self.positions = [], {}
        self.loc = None
        self.constants = {}
        self.strings, self.procs, self.locals = {}, {}, {}
        self.globals = {}
        self.active = ""
        self.serial = 0
        self.next_addr = 0
        self.loops = []
        self.recursive = set()
        self.runtime = set()

    def label(self, prefix="L"):
        self.serial += 1
        return f"_{prefix}{self.serial}"

    def mark(self, name):
        self.lines.append(name + ":")

    def emit(self, text):
        self.lines.append("    " + text)
        if self.loc:
            self.positions[len(self.lines)] = [self.loc.file, self.loc.line]

    def constant(self, node):
        kind, op = node.kind, node.pos.text
        if kind == "number":
            return node.args[0]
        if kind == "name":
            if op in self.locals.get(self.active, {}):
                return None
            return self.constants.get(op)
        if kind == "address":
            return self.lookup(node.pos)[0]
        if kind == "unary":
            val = self.constant(node.args[0])
            if val is not None:
                return {"-": -val, "+": val, "~": ~val, "!": int(not val),
                        "not": int(not val)}[op] & 65535
        if kind == "binary":
            l, r = (self.constant(n) for n in node.args)
            if l is not None and r is not None:
                return fold(OPS[op], l, r) & 65535
        return None

    def require_const(self, node):
        value = self.constant(node)
        if value is None:
            raise node.pos.error("expected a constant expression")
        return value

    def alloc(self, table, token, length):
        name = token.text
        if name in table or name in self.constants:
            raise token.error(f"duplicate name {name}")
        size = self.require_const(length) if length else 1
        if not size or self.next_addr + size > 4096:
            raise token.error(f"invalid allocation of {size} words for {name}")
        table[name] = (self.next_addr, size)
        self.next_addr += size

    def lookup(self, t):
        name = t.text
        if name in self.locals.get(self.active, {}):
            return self.locals[self.active][name]
        if name not in self.globals:
            raise t.error(f"unknown variable {name}")
        return self.globals[name]

    def load(self, n):
        n &= 65535
        self.emit(f"ldi {n}" if n <= 4095 else f"lit {n}")

    def subscript(self, t, index):
        base, size = self.lookup(t)
        if index is None:
            if size != 1:
                raise t.error(f"missing index on {t.text}")
            return base, False
        k = self.constant(index)
        if k is not None:
            if k >= size:
                raise t.error(f"index {k} outside {t.text}[{size}]")
            return base+k, False
        self.expr(index)
        self.emit("tax")
        return base, True

    def expr(self, node):
        t, args = node.pos, node.args
        value = self.constant(node)
        if value is not None:
            self.load(value)
        elif node.kind == "string":
            text = t.text[1:-1]
            if any(ord(ch) > 255 for ch in text):
                raise t.error("strings use one-byte characters")
            if text not in self.strings:
                self.strings[text] = self.label("s")
            self.emit("lit " + self.strings[text])
        elif node.kind in ("name", "index"):
            addr, indexed = self.subscript(t, args[0] if args else None)
            self.emit(f"{'ldx' if indexed else 'ld'} {addr}")
        elif node.kind == "call":
            self.call(node)
        elif node.kind == "unary":
            self.expr(args[0])
            if t.text != "+":
                self.emit({"-": "neg", "~": "inv", "not": "not", "!": "not"}[t.text])
        elif node.kind == "binary":
            op = OPS[t.text]
            self.expr(args[0])
            r = self.constant(args[1])
            if op in ("add", "sub") and r is not None:
                delta = signed(r if op == "add" else -r)
                if -2048 <= delta <= 2047:
                    if delta:
                        self.emit(f"addi {delta}")
                    return
            if op in ("eq", "ne") and r == 0:
                self.emit("not")
                if op == "ne":
                    self.emit("not")
                return
            self.emit("push")
            if op in ("multiply", "divide", "modulo") and r and not r & (r-1):
                self.load(r-1 if op == "modulo" else r.bit_length()-1)
                self.emit({"multiply": "shl", "divide": "shr", "modulo": "and"}[op])
            else:
                self.expr(args[1])
                if op in ("multiply", "divide", "modulo"):
                    self.runtime.add(op)
                    self.emit(f"call _{op}")
                else:
                    self.emit(op)
        else:
            raise t.error(f"bad expression {node.kind}")

    def call(self, node):
        t, args = node.pos, node.args
        name = t.text
        if name in BUILTINS:
            arity = BUILTINS[name]
        elif name in self.procs:
            arity = len(self.procs[name].params)
        else:
            raise t.error(f"unknown procedure {name}")
        if arity != len(args):
            raise t.error(f"{name} expects {arity} arguments, got {len(args)}")
        if name in BUILTINS:
            if name == "poke":
                self.expr(args[1])
                self.emit("push")
                self.expr(args[0])
                self.emit("tax")
                self.emit("pop")
                self.emit("stx 0")
                return
            for i, arg in enumerate(args):
                if i:
                    self.emit("push")
                self.expr(arg)
            if name == "peek":
                self.emit("tax")
                self.emit("ldx 0")
            else:
                self.emit(name)
            return
        save = []
        if name in self.recursive and self.active in self.recursive:
            for base, size in self.locals[name].values():
                save.extend(range(base, base+size))
            if len(save)+len(args) > 32:
                raise t.error("recursive call frame exceeds the 32-word data stack")
            for addr in save:
                self.emit(f"ld {addr}")
                self.emit("push")
        for arg in args:
            self.expr(arg)
            self.emit("push")
        self.emit(f"call proc.{name}")
        if save:
            self.emit("tax")
            for addr in reversed(save):
                self.emit("pop")
                self.emit(f"st {addr}")
            self.emit("txa")

    def block(self, statements):
        for s in statements:
            self.loc = s.pos
            if s.kind == "call":
                self.call(s)
            elif s.kind == "assign":
                idx, value = s.args
                self.expr(value)
                dynamic = idx is not None and self.constant(idx) is None
                if dynamic:
                    self.emit("push")
                addr, indexed = self.subscript(s.pos, idx)
                if indexed:
                    self.emit("pop")
                self.emit(f"{'stx' if indexed else 'st'} {addr}")
            elif s.kind == "return":
                if s.args:
                    self.expr(s.args[0])
                self.emit("ret")
            elif s.kind in ("continue", "break"):
                if not self.loops:
                    raise s.pos.error(f"{s.kind} outside a loop")
                self.emit("jmp " + self.loops[-1][s.kind == "break"])
            elif s.kind == "if":
                branches, otherwise = s.args
                done = self.label()
                for i, (cond, body) in enumerate(branches):
                    skip = self.label()
                    self.loc = cond.pos
                    self.expr(cond)
                    self.emit("jz " + skip)
                    self.block(body)
                    if otherwise is not None or i+1 < len(branches):
                        self.emit("jmp " + done)
                    self.mark(skip)
                self.block(otherwise or [])
                self.mark(done)
            elif s.kind in ("while", "for"):
                loop, update, done = self.label(), self.label(), self.label()
                if s.kind == "for":
                    index, start, last, step, body = s.args
                    addr, _ = self.subscript(index, None)
                    delta = signed(self.require_const(step)) if step else 1
                    if not -2048 <= delta <= 2047 or not delta:
                        raise s.pos.error("invalid for step")
                    self.expr(start)
                    self.emit(f"st {addr}")
                    self.mark(loop)
                    self.emit(f"ld {addr}")
                    self.emit("push")
                    self.expr(last)
                    self.emit("le" if delta > 0 else "ge")
                else:
                    cond, body = s.args
                    self.mark(loop)
                    self.expr(cond)
                self.emit("jz " + done)
                self.loops.append((update, done))
                self.block(body)
                self.loops.pop()
                self.mark(update)
                self.loc = s.pos
                if s.kind == "for":
                    self.emit(f"ld {addr}")
                    self.emit(f"addi {delta}")
                    self.emit(f"st {addr}")
                self.emit("jmp " + loop)
                self.mark(done)

    def compile(self, ast):
        for t, node in ast.consts:
            if t.text in self.constants:
                raise t.error(f"duplicate constant {t.text}")
            self.constants[t.text] = self.require_const(node)
        for t, length in ast.variables:
            self.alloc(self.globals, t, length)
        for proc in ast.procs:
            t = proc.token
            if t.text in self.procs or t.text in BUILTINS:
                raise t.error(f"duplicate or reserved procedure {t.text}")
            self.procs[t.text] = proc
            table = self.locals[t.text] = {}
            for param in proc.params:
                self.alloc(table, param, None)
            for v, length in proc.variables:
                self.alloc(table, v, length)
        if "main" not in self.procs or self.procs["main"].params:
            raise CompileError("expected proc main()")
        graph = {name: set(calls(p.body)) for name, p in self.procs.items()}
        for name in graph:
            seen, pending = set(), list(graph[name])
            while pending:
                target = pending.pop()
                if target == name:
                    self.recursive.add(name)
                    break
                if target not in seen:
                    seen.add(target)
                    pending.extend(graph.get(target, []))
        self.mark("boot")
        self.emit("call proc.main")
        self.emit("halt")
        for name, proc in self.procs.items():
            self.active = name
            self.loc = proc.token
            self.mark("proc."+name)
            for t in reversed(proc.params):
                self.emit("pop")
                self.emit(f"st {self.lookup(t)[0]}")
            self.block(proc.body)
            if self.lines[-1].strip() != "ret":
                self.emit("ret")
        self.loc = None
        self.library()
        self.mark("_strings")
        for text, label in self.strings.items():
            self.mark(label)
            for ch in text:
                self.emit(f".word {ord(ch)}")
            self.emit(".word 0")
        asm = "\n".join(self.lines) + "\n"
        image = assemble(asm)
        symbols = dict(self.globals)
        for name, table in self.locals.items():
            for var, span in table.items():
                symbols[f"{name}.{var}"] = span
        locations = {pc: self.positions[i] for pc, i in image.source.items() if i in self.positions}
        return Program(image, asm, symbols, self.constants, locations, image.labels["_strings"],
                       self.next_addr)

    def library(self):
        if not self.runtime:
            return
        # Scratch space is private to leaf arithmetic helpers.
        u, v, w, mask, mode = range(self.next_addr, self.next_addr+5)
        self.next_addr += 5
        if self.next_addr > 4096:
            raise CompileError("no RAM left for arithmetic helpers")
        def code(source):
            for instruction in source.split():
                self.lines.append(instruction.replace(":", " ") if ":" in instruction and
                                  not instruction.endswith(":") else instruction)
        if "multiply" in self.runtime:
            code(f"""_multiply: st:{v} pop st:{u} ldi:0 st:{w}
                _mul_loop: ld:{v} jz:_mul_done push ldi:1 and jz:_mul_shift
                ld:{w} push ld:{u} add st:{w}
                _mul_shift: ld:{u} push ldi:1 shl st:{u}
                ld:{v} push ldi:1 shr st:{v} jmp:_mul_loop
                _mul_done: ld:{w} ret""")
        if self.runtime & {"divide", "modulo"}:
            # Unsigned binary long division, align divisor without overflowing.
            code(f"""_divide: st:{v} ldi:0 jmp:_div_start
                _modulo: st:{v} ldi:1
                _div_start: st:{mode} pop st:{u} ldi:0 st:{w} ldi:1 st:{mask}
                ld:{v} jz:_div_zero
                _div_align: ld:{v} push lit:32768 and jz:_div_small jmp:_div_loop
                _div_small: ld:{v} push ld:{u} ult jz:_div_loop
                ld:{v} push ldi:1 shl st:{v}
                ld:{mask} push ldi:1 shl st:{mask} jmp:_div_align
                _div_loop: ld:{u} push ld:{v} ult jz:_div_sub jmp:_div_next
                _div_sub: ld:{u} push ld:{v} sub st:{u}
                ld:{w} push ld:{mask} or st:{w}
                _div_next: ld:{v} push ldi:1 shr st:{v}
                ld:{mask} push ldi:1 shr st:{mask} jz:_div_done jmp:_div_loop
                _div_zero: lit:-1 st:{w}
                _div_done: ld:{mode} jz:_div_quotient ld:{u} ret
                _div_quotient: ld:{w} ret""")


def compile_source(source, name="main.gl"):
    return Compiler().compile(Parser(lex(source, name)).parse())


def compile_file(path):
    """Expand relative include directives exactly once per source file."""
    visited = set()
    def expand(file):
        file = file.resolve()
        if file in visited:
            return
        visited.add(file)
        lines = file.read_text(encoding="utf-8").splitlines()
        for n, line in enumerate(lines, 1):
            inc = re.fullmatch(r'\s*include\s+"([^"]+)"\s*(?:(?:[#\x27]|//).*)?', line, re.I)
            if inc:
                yield from expand(file.parent / inc[1])
            else:
                for tok in lex(line + "\n", file.name):
                    yield Token(tok.text, tok.file, n, tok.col)
    return Compiler().compile(Parser(expand(Path(path))).parse())

"""G16 command line assembler, compiler, disassembler and headless runner."""
import argparse
from pathlib import Path
import sys
from .isa import Image, assemble, disassemble, hex_words
from .glimmer import compile_file
from .machine import Machine
from .nand import GateMachine


def load(path):
    if path.suffix.lower()==".gl":
        return compile_file(path).image
    source=path.read_text(encoding="utf-8")
    if path.suffix.lower()==".hex":
        words=[int(token,16) for token in source.split()]
        if any(n<0 or n>65535 for n in words):
            raise ValueError("Expected one 16-bit hexadecimal word per entry")
        return Image(words)
    return assemble(source)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    ops=parser.add_subparsers(dest="action",required=True)
    for cmd,help_text in [("asm","assemble a .asm file"),("compile","compile a .gl file"),
                          ("dis","disassemble a hex image"),("run","run .asm, .gl or .hex")]:
        sub=ops.add_parser(cmd,help=help_text)
        sub.add_argument("file",type=Path)
        if cmd!="run":
            sub.add_argument("-o","--output",type=Path,help="default is standard output")
        if cmd=="compile":
            sub.add_argument("-S","--assembly",action="store_true")
        if cmd=="run":
            sub.add_argument("--frames",type=int,default=1)
            sub.add_argument("--keys",default="0",help="comma-separated frame masks, last one repeats")
            sub.add_argument("--gates",action="store_true",help="use NAND circuits for the CPU and PNG render")
            sub.add_argument("--png",type=Path,help="write last displayed frame as a PNG")
            sub.add_argument("--limit",type=int,default=150000,help="instruction limit per frame")
    args=parser.parse_args()
    try:
        target=args.png if args.action=="run" else args.output
        if target and (target.resolve()==args.file.resolve() or target.exists() and target.samefile(args.file)):
            parser.error("Choose an output distinct from the input")
        if args.action=="compile":
            p=compile_file(args.file)
            text=p.asm if args.assembly else hex_words(p.image.words)
        elif args.action=="asm":
            text=hex_words(assemble(args.file.read_text(encoding="utf-8")).words)
        elif args.action=="dis":
            text="\n".join(disassemble(load(args.file).words))+"\n"
        else:
            if args.frames<1 or args.limit<1:
                parser.error("Frame and instruction limits must be positive")
            machine=(GateMachine if args.gates else Machine)(load(args.file))
            masks=[int(val,0)&65535 for val in args.keys.split(",")]
            for frame in range(args.frames):
                machine.keys=masks[min(frame,len(masks)-1)]
                tick,begin=machine.ticks,machine.steps
                while not machine.halted and machine.ticks==tick:
                    if machine.steps-begin>=args.limit:
                        raise ValueError(f"Instruction limit at PC {machine.pc:04x}")
                    machine.step()
                if machine.halted:
                    break
            print(f"PC={machine.pc:04X} A={machine.a:04X} X={machine.x:04X} "
                  f"frames={machine.ticks} steps={machine.steps} halted={machine.halted}")
            if machine.stream:
                print("OUT"," ".join(f"{x:04X}" for x in machine.stream))
            if args.png:
                from .art import assets
                from .video import png
                if args.gates:
                    from .gatevideo import render
                else:
                    from .video import render
                png(args.png,render(assets(),machine.front,machine.mode),zoom=4)
            return
        if args.output:
            args.output.write_text(text,encoding="utf-8")
        else:
            sys.stdout.write(text)
    except (OSError,ValueError) as exc:
        parser.error(str(exc))


if __name__=="__main__":
    main()

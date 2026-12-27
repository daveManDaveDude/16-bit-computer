"""Compare a known, already configured G16 with its cartridge and recordings."""
import argparse
import json

from genesis.machine import Machine
from .board import connect
from .fpga import BUILD
from .replay import compare, replay


def check_steps(board, cart, count=1000):
    cpu = Machine(cart["rom"])
    writes=0
    try:
        board.reset()
        for i in range(count):
            op = cpu.rom[cpu.pc]
            if op in (1,2):
                break
            address = (op + (cpu.x if op>>12==5 else 0)) & 4095
            cpu.step()
            status = board.step()
            expected = {key:getattr(cpu,key) for key in ("pc","a","x","sp","rp","ticks")}
            expected.update(ir=cpu.rom[cpu.pc],steps=cpu.steps&65535,phase=2,errors=0,hold=1)
            compare(i,expected,status)
            if op>>12 in (3,5):
                compare(i,{"RAM":cpu.ram[address]},{"RAM":board.read(address)})
                writes+=1
    finally:
        board.reset(False)
    print(f"Matched {cpu.steps} single retirements and {writes} RAM writes",flush=True)


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--serial")
    ap.add_argument("--load",action="store_true",help="replace the current SRAM image")
    args=ap.parse_args()
    def get(file):
        return json.loads((BUILD/(file+".json")).read_text(encoding="utf-8"))
    cart,desktop,flight=get("game"),get("desktop"),get("flight")
    with connect(args.serial,BUILD/"genesis.fs" if args.load else None) as board:
        if not args.load and board.read(cart["symbols"]["task"][0])!=0:
            raise RuntimeError("Return to the title before a device test. It resets the machine.")
        check_steps(board,cart)
        replay(board,desktop)
        replay(board,flight)


if __name__=="__main__":
    main()

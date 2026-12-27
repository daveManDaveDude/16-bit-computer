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


def check_sound(board):
    """Check real pixel-clock activity and a non-silent mix after launch."""
    samples=set()
    level=events=0
    try:
        board.reset()
        for i in range(24):
            board.frame(4)
            ports=board.ports()
            if not ports["hdmi_audio"] or ports["errors"] or not ports["locked"]:
                raise AssertionError(f"Unexpected audio board status {ports}")
            samples.add(ports["samples"])
            level=max(level,ports["level"])
            events=max(events,ports["event"])
    finally:
        board.reset(False)
    if not (level and events and len(samples)>=4):
        raise AssertionError(f"Missing audio activity: {level=} {events=} {samples=}")
    print(f"FPGA mix active, {events} SFX events, level {level}/7, {len(samples)} distinct sample counts")


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--serial")
    loader=ap.add_mutually_exclusive_group()
    loader.add_argument("--load",action="store_true",help="load the video-only SRAM image")
    loader.add_argument("--load-audio",action="store_true",help="load the HDMI sound SRAM image")
    args=ap.parse_args()
    def get(file):
        return json.loads((BUILD/(file+".json")).read_text(encoding="utf-8"))
    cart,desktop,flight=get("game"),get("desktop"),get("flight")
    image="genesis-audio.fs" if args.load_audio else "genesis.fs"
    loading=args.load or args.load_audio
    with connect(args.serial,BUILD/image if loading else None) as board:
        if args.load_audio:
            from .hdmi import enable_game_audio
            enable_game_audio(board)
        if not loading and board.read(cart["symbols"]["task"][0])!=0:
            raise RuntimeError("Return to the title before a device test. It resets the machine.")
        check_steps(board,cart)
        if args.load_audio or board.ports()["hdmi_audio"]:
            check_sound(board)
        replay(board,desktop)
        replay(board,flight)


if __name__=="__main__":
    main()

"""Switch video modes on the running Tang and compare serializer inputs with a silent reference."""
import argparse
from functools import lru_cache
import time

from .fpga import BUILD
from .pack import check_board

# Bit 7 holds this mode until another request or loss of power. Bit 6
# substitutes a short repeated audition for reliance on human key presses.
PROFILES = {"dvi":0, "video":0x2d, "null":0x1d, "avi":0x0d, "compact":0x0e,
            "paired":0x0f, "late":0x06, "original":0x03, "early":0x0a, "bare":0x1e}
GAME_MODE = 0x80 | PROFILES["compact"]
CONTROL = (0x354,0xab,0x154,0x2ab)
TERC = (668,611,740,738,369,286,398,316,716,313,412,710,654,625,355,707)


def protect(data):
    """Run the HDMI BCH shift register from its high end, then serialize the residue."""
    bits = [byte>>i & 1 for byte in data for i in range(8)]
    state = 0
    for bit in bits:
        state = (state << 1 & 255) ^ (193 if state >> 7 != bit else 0)
    return bits + [state>>i & 1 for i in reversed(range(8))]


def pcm_sample(n):
    # Silent title. Return stereo parity and channel status.
    def flags(ch):
        status = bytes((4,0,ch*16,2,2)) + bytes(19)
        return 12 if status[n//8] & (1 << (n%8)) else 0
    return bytes(6)+bytes([flags(1)+16*flags(2)])


def frame_info(kind, data):
    length, version = (13,2) if kind==130 else (10,1)
    header = bytes([kind,version,length])
    return header, bytes([(-sum(header)-sum(data)) & 255])+data


@lru_cache(maxsize=256)
def packet(header, payload, vertical, first):
    head = protect(header)
    body = payload.ljust(28,b"\0")
    cells = [protect(body[i:i+7]) for i in range(0,28,7)]
    def lane(index):
        return TERC[sum(cell[index]<<i for i,cell in enumerate(cells))]
    return [TERC[8*int(k!=0 or not first) + 4*head[k] + 2*vertical] |
            lane(2*k)<<10 | lane(2*k+1)<<20 for k in range(32)]


def line(mode, i):
    """Thirty parallel bits per character, from end of RGB to the next line."""
    y=(720+i)%750
    before=int(725<=y<730)
    after=int(724<=y<729) if mode&4 else before
    def ctrl(vs,hs=0,g=0,r=0):
        return CONTROL[r]<<20 | CONTROL[g]<<10 | CONTROL[2*vs+hs]
    words=[ctrl(before)]*110+[ctrl(after,1)]*40+[ctrl(after)]*220
    if not mode&3:
        return words
    if y<719 or y==749:
        words[-10:]=[ctrl(after,g=1)]*8+[716<<20|307<<10|716]*2
    if mode&32 or (not mode&2 and y!=720):
        return words
    early=bool(mode&8)
    v=before if early else after
    empty=(bytes(3),b"")
    avi=frame_info(130,bytes([18,40,8,4]))
    records=[]
    if mode&2:
        n=(i+(i+14)//15)%192
        count=1+int(i%15==0)
        block=sum(16<<k for k in range(count) if not (n+k)%192)
        records.append((bytes([2,(1<<count)-1,block]),
                        b"".join(pcm_sample((n+k)%192) for k in range(count))))
        if i%45==2:
            stamp=b"\0"+(74250).to_bytes(3,"big")+(6144).to_bytes(3,"big")
            records.append((bytes([1,0,0]),stamp*4))
        elif y==720 and not mode&16:
            records.append(avi)
        elif y==721 and not mode&16:
            records.append(frame_info(132,b"\x01"))
        elif mode&1:
            records.append(empty)
    else:
        records.append(empty if mode&16 else avi)
    guard=[307<<20|307<<10|TERC[12+2*v]]*2
    island=[ctrl(v,g=1,r=1)]*8+guard
    for j,(header,data) in enumerate(records):
        island+=packet(header,data,v,j==0)
    island+=guard
    start=22 if early else 150
    words[start:start+len(island)]=island
    return words


def signatures(mode):
    # 800 samples per field, 192 per block, 750 lines per field, 45 per ACR.
    # Six complete fields cover both rolling schedules.
    for frame in range(6 if mode&2 and not mode&32 else 1):
        result=0
        for n in range(750):
            for word in line(mode,750*frame+n):
                result=((result<<1)&0xffffffff) ^ (0x04c11db7 if result>>31 else 0) ^ word
        yield result


def read_byte(board, page):
    board.scan(0xae00 | page)
    return board.ports()["samples"]


def snapshot(board):
    try:
        mode=read_byte(board,1)
        value=sum(read_byte(board,j+2)<<(j*8) for j in range(4))
        return mode,value
    finally:
        board.scan(0xae00)


def select_profile(board, request=None):
    """Identify the link peripheral before sending any mode command."""
    try:
        if (read_byte(board,6),read_byte(board,7))!=(0xd6,0x29):
            raise OSError("This image lacks the switchable link. Run Load HDMI Sound.cmd first.")
    finally:
        board.scan(0xae00)
    if request is None:
        return snapshot(board)
    board.scan(0xad00 | request)
    try:
        # Cross a frame boundary for the mode latch and another to retire
        # its first complete signature. Do not reset the CPU between modes.
        time.sleep(.06)
        mode,initial=snapshot(board)
        if mode!=request:
            raise OSError(f"Requested mode {request:02x}, received {mode:02x}")
        status=board.ports()
        if (not status["locked"] or status["errors"] or
                status["hdmi_audio"]!=bool(mode&2 and not mode&32)):
            raise OSError(f"Unexpected link status {status}")
        return mode,initial
    except (OSError,KeyboardInterrupt):
        board.scan(0xad00)
        raise


def enable_game_audio(board):
    """Verify the self-starting link. Older TV images need a mode command."""
    if select_profile(board)[0]!=GAME_MODE:
        select_profile(board,GAME_MODE)
    else:
        status=board.ports()
        if not status["locked"] or status["errors"] or not status["hdmi_audio"]:
            raise OSError(f"Unexpected startup link status {status}")
    print("HDMI game sound enabled (720p60, stereo 48 kHz). Press either button to launch.")


def check(board, request=None, seconds=0.22, silent=False):
    mode,initial=select_profile(board,request)
    print(f"Link mode {mode:02X}, {'45-second test' if mode and not mode&128 else 'steady'}",flush=True)
    expected=set(signatures(mode)) if silent or not mode&2 else None
    if expected:
        print("Expected silent blanking",*(f"{x:08x}" for x in sorted(expected)),flush=True)
    seen={initial}
    counts=set()
    levels=set()
    start=time.monotonic()
    while time.monotonic()-start<seconds:
        status=board.ports()
        if not status["locked"] or status["errors"]:
            raise RuntimeError(f"Bad FPGA status {status}")
        counts.add(status["samples"])
        levels.add(status["level"])
        active,digest=snapshot(board)
        if active!=mode:
            raise RuntimeError(f"Link changed mode {mode:02x} -> {active:02x}")
        seen.add(digest)
        time.sleep(.002)
    print("FPGA blanking",len(seen),"distinct",*(f"{x:08x}" for x in sorted(seen)[:8]))
    print(f"{len(counts)} different sample readings, peak meter {max(levels,default=0)}/7. "
          f"Picture {board.video()}",flush=True)
    if expected and (seen-expected or (seconds>=.2 and seen!=expected)):
        raise AssertionError("Encoded blanking differs from the silent reference, or the game is making sound.")
    if expected:
        print("PASS serializer input signatures")


def main():
    from .board import connect
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--load",action="store_true",help="load the TV image into SRAM before testing")
    parser.add_argument("--mode",choices=PROFILES,help="try a profile for 45 seconds, then return to DVI")
    parser.add_argument("--keep",action="store_true",help="hold a profile until reconfigured or powered off")
    parser.add_argument("--demo",action="store_true",help="test with launch and two shots every 2.5 seconds")
    parser.add_argument("--silent",action="store_true",help="compare the exact encoded blanking at an idle title screen")
    parser.add_argument("--seconds",type=float,default=.3)
    args=parser.parse_args()
    if args.demo and (args.silent or args.keep or not (PROFILES.get(args.mode,0)&2)):
        parser.error("Use --demo with a timed sound profile, without --silent or --keep")
    if args.keep and not args.mode:
        parser.error("Choose a profile to keep.")
    if not 0 < args.seconds <= 3600:
        parser.error("Choose a sampling duration greater than 0 and at most 3600 seconds.")
    request=PROFILES.get(args.mode)
    if request:
        request |= 128*args.keep | 64*args.demo
    if args.load:
        print(f"Checked temporary image {check_board('-audio'):04X}")
    with connect(program=BUILD/"genesis-audio.fs" if args.load else None) as board:
        check(board,request,args.seconds,args.silent)


if __name__=="__main__":
    main()

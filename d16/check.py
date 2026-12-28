"""Run the physical bus and 720p scanout tests using the local IWAD."""
import argparse
import struct
import subprocess
from tools.scanout import compile_model
from .assets import WORK, ROOT
from .board import AUDIO_PROFILES, DEFAULT_PROFILE
from .build import ROM_AT, build
from .rtl import DEVICE, tables


def vectors():
    with (WORK/"chip.hex").open("w",encoding="ascii",newline="\n") as f:
        for name,base in (("media",0),("program",ROM_AT)):
            data=(WORK/(name+".bin")).read_bytes()
            f.write(f"@{base//4:x}\n")
            data+=bytes(-len(data)%4)
            f.writelines(f"{value:08x}\n" for value, in struct.iter_unpack("<I",data))


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--wsl")
    parser.add_argument("--frames",type=int,default=0)
    parser.add_argument("--reuse",action="store_true")
    parser.add_argument("--audio",action="store_true")
    parser.add_argument("--mode",choices=[*AUDIO_PROFILES,"all"],default=DEFAULT_PROFILE,
                        help="Check one or all four 720p60 audio packet schedules")
    parser.add_argument("--recording",choices=("hangar","episode"),
                        help="Start with a neutral frame, then play the recording through the UART")
    parser.add_argument("--wad")
    args=parser.parse_args()
    if args.frames<0:
        parser.error("Choose a non-negative frame limit")
    tables()
    build(args.wad)
    vectors()
    if args.recording:
        subprocess.run(["node","d16/playtest.js"]+(["--episode"] if args.recording=="episode" else []),
                       check=True,cwd=ROOT)
    length={None:26,"hangar":604,"episode":11089}[args.recording]
    length=min(length,args.frames or length)
    folder="build/d16-box"
    if args.reuse:
        cmd=(["wsl.exe","-d",args.wsl,"--"] if args.wsl else [])+[folder+"/Vscanout"]
    else:
        cmd=compile_model(args.wsl,"tb_d16",folder,"../d16/test_system.cpp",
            ["-DGENESIS_AUDIO","rtl/video.v","rtl/cpu.v","rtl/serial.v","rtl/phy.v",
             "rtl/av.v",*DEVICE,"tests/sdr_chip.v","d16/tb_system.v"])
    source=["node","d16/cases.js",args.recording or "cases",str(length)]
    for name in (AUDIO_PROFILES if args.mode=="all" else [args.mode]):
        mode=AUDIO_PROFILES[name]
        print(f"Checking {name} profile {mode|128:02X} for {length} game frames",flush=True)
        with subprocess.Popen(source,stdout=subprocess.PIPE,cwd=ROOT) as vectors_in:
            try:
                subprocess.run(cmd+[str(length),str(mode)]+(["audio"] if args.audio else []),
                               stdin=vectors_in.stdout,cwd=ROOT,check=True)
            finally:
                vectors_in.stdout.close()
            if vectors_in.wait():
                raise RuntimeError("ISA frame generator failed")


if __name__=="__main__":
    main()

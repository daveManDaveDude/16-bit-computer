"""Check full game recordings on the NAND network and Verilated G16 core."""
import argparse
import subprocess
from pathlib import Path

from genesis.nand import processor
from tools.scanout import compile_model
from .assets import ROOT, WORK
from .build import build


OUTPUTS="address code_address stack_index return_index seq next_pc next_a next_x next_sp next_rp " \
        "store halt show put sfx out push call"


def netlist():
    """Name the pins of the actual circuit, preserving every NAND pair in order."""
    circuit=processor()
    names=list(circuit.inputs)+OUTPUTS.split()
    header=["enum Bus { "+", ".join("B_"+k for k in names)+", B_COUNT };",
            f"constexpr unsigned base={circuit.start}, nInputs={len(circuit.inputs)};",
            "struct BusInfo {const char* name; unsigned width; unsigned short pin[16];};",
            "constexpr BusInfo buses[B_COUNT]={"]
    for k in names:
        wires=circuit.names[k]
        header.append('{"%s",%d,{%s}},'%(k,len(wires),",".join(map(str,wires))))
    header.extend(["};","constexpr unsigned short gates[][2]={"])
    for i,(a,b) in enumerate(circuit.gates,circuit.start):
        if not (0<=a<i and 0<=b<i):
            raise ValueError("Invalid NAND predecessor")
        header.append("{%d,%d},"%(a,b))
    header.extend(["};","constexpr unsigned count=sizeof(gates)/sizeof(gates[0]);"])
    (WORK/"processor.hpp").write_text("\n".join(header)+"\n",encoding="ascii")


def compare(wsl,episode,limit=0):
    netlist()
    flags=["--episode"] if episode else []
    subprocess.run(["node","d16/cpu_trace.js",*flags],check=True,cwd=ROOT)
    cmd=compile_model(wsl,"g16","build/d16-logic","../d16/test_cpu.cpp",["rtl/cpu.v"])
    subprocess.run([*cmd,str(11088 if episode else 603),str(limit)],check=True,cwd=ROOT)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--wsl")
    p.add_argument("--episode",action="store_true")
    p.add_argument("--limit",type=int,default=0,help="Only check the first N frames")
    p.add_argument("--wad",type=Path)
    a=p.parse_args()
    build(a.wad)
    subprocess.run(["node","d16/playtest.js"]+(["--episode"] if a.episode else []),check=True,cwd=ROOT)
    compare(a.wsl,a.episode,a.limit)

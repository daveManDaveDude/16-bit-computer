"""Check the G16 against its NAND graph and prove Beacon's flash write bounds."""
from .fpga import ROOT, BUILD, run
from genesis.nand import processor


def gates(names):
    g = processor()
    stream = [f"wire [{g.start + len(g.gates)-1}:0] w; assign w[1:0]=2'b10;"]
    for n, bus in g.inputs.items():
        stream.append(f"assign w[{bus[-1]}:{bus[0]}]={names.get(n,n)};")
    for i, (p, q) in enumerate(g.gates, g.start):
        stream.append(f"assign w[{i}]=~(w[{p}] & w[{q}]);")
    for name in ("next_pc","next_a","next_x","next_sp","next_rp","halt","address","code_address",
                 "store","show","put","sfx","out","push","call","seq","stack_index","return_index"):
        bus = g.names[name]
        value = "{" + ",".join(f"w[{i}]" for i in reversed(bus)) + "}"
        stream.append(f"wire [{len(bus)-1}:0] ng_{name} = {value};")
    return "\n".join(stream)


def generate():
    stream = ["""module proof(input clk, input [15:0] rom_q, ram_q, keys, ticks, aux,
             output ok, output [1:0] phase, output halted);
    wire [13:0] pc, link, rom_addr;
    wire [15:0] a, x, ir, left;
    wire [4:0] sp,rp;
    wire [11:0] ram_addr;
    wire store, present, put, sfx, send, retire;
    g16 dut(clk, 1'b0, 1'b1, rom_addr, rom_q, ram_addr, ram_q, store,
            keys, ticks, aux, 1'b1, present, put, sfx, send,
            pc,a,x,sp,rp,halted,ir,phase,retire,left,link);
    """]
    stream.append(gates(dict(rom="rom_q", ram="ram_q")))

    prior = ["next_pc", "next_a", "next_x", "next_sp", "next_rp", "halt"]
    checks = dict(address="ram_addr", code_address="rom_addr", store="store",
                  show="present", put="put", sfx="sfx", out="send")
    stream.append("reg [56:0] expected; reg buses; always @(posedge clk) begin")
    stream.append("expected <= {" + ",".join("ng_"+name for name in prior) + "};")
    stream.append("buses <= retire && " + " && ".join(
        f"(ng_{n} == {wire})" for n, wire in checks.items()) + ";")
    stream.append("end assign ok = buses && expected == {pc,a,x,sp,rp,halted}; endmodule")
    return "\n".join(stream) + "\n"


def phase_target(source):
    # Place the monitor in the module so it can observe the private stack
    # arrays. Preserve the complete production body and every port.
    body, end, tail = source.rpartition("endmodule")
    if not end or tail.strip():
        raise ValueError("Expected a complete g16 module")
    circuit = gates(dict(rom="rom_q", ram="ram_q", ir="(phase==1 ? rom_q : ir)"))
    check = (ROOT / "tests/phase_check.vh").read_text(encoding="ascii")
    return body + "\n" + circuit + "\n" + check + "\nendmodule\n"


def phase_check(source, label, fault=False):
    (BUILD / (label+".v")).write_text(phase_target(source), encoding="ascii")
    goal = "-falsify" if fault else "-verify"
    result = run(["yosys", "-p",
        f"read_verilog -sv -formal build/{label}.v; prep -top g16; "
        "memory_map; setattr -unset init w:*; opt; "
        f"sat -seq 2 -prove-skip 1 -prove phase_ok 1 {goal} -show-ports -timeout 120"],
        label+".log")
    outcome = "model found: FAIL!" if fault else "no model found: SUCCESS!"
    if outcome not in result or "Import set-constraint from init" in result:
        raise RuntimeError("Phase proof failed or relied on initial memory values")


def phases():
    source = (ROOT / "rtl/cpu.v").read_text(encoding="ascii")
    phase_check(source, "phases")
    print("PASS: all G16 phases, reset, stalls and arbitrary operand and return stack contents")
    # Negative controls in build/ only. In particular a broken stack read
    # would pass a one-edge check that assumed all slots started at zero.
    faults = [
        ("stack", "left <= stack[sp - 5'd1];", "left <= 16'd0;"),
        ("return", "returns[rp] <= seq;", "returns[rp] <= pc;"),
        ("stall", "assign retire = commit && (!present || accepted);", "assign retire = commit;"),
    ]
    for name, good, bad in faults:
        if source.count(good) != 1:
            raise ValueError(f"Update the {name} fault injection after changing the CPU")
        phase_check(source.replace(good,bad), "fault_"+name, True)
    print("PASS: counterexamples for zero stack reads, wrong return addresses and premature SHOW")


def station_target():
    """Observe both sides of the SPI handshake without changing the board RTL."""
    source=(ROOT/"rtl/station.v").read_text(encoding="ascii")
    for old,new in (
        ("output mosi, input miso","output mosi, input miso, output transfer,spi_ok"),
        ("station_spi spi(","wire transfer,spi_ok;\n    station_spi spi("),
        ("flash_mosi,flash_miso);","flash_mosi,flash_miso,transfer,spi_ok);")):
        if source.count(old)!=1:
            raise ValueError("Update the station SPI monitor for the new interface")
        source=source.replace(old,new)
    spi,controller,tail=source.split("endmodule")
    if tail.strip():
        raise ValueError("Unexpected code following local_disc")
    monitor=(ROOT/"tests/station_check.vh").read_text(encoding="ascii")
    return (spi+"`define MONITOR_SPI\n"+monitor+"\n`undef MONITOR_SPI\nendmodule\n"+
            controller+monitor+"\nendmodule\n")


def station():
    source=station_target()
    def prove(text,label,negative=False):
        (BUILD/(label+".v")).write_text(text,encoding="ascii")
        if negative:
            # Exercise an erase at a legal command boundary. We want a
            # concrete failing command, not just failure to find a proof.
            test=("setattr -unset init w:*; opt; sat -seq 2 -set-at 1 station_ok 1 "
                  "-set-at 1 erase_here 1 -prove-skip 1 -prove command_ok 1 -falsify")
            expect="model found: FAIL!"
        else:
            test="opt; sat -seq 2 -tempinduct -maxsteps 3 -prove station_ok 1 -verify"
            expect="Induction step proven: SUCCESS!"
        result=run(["yosys","-p",
            f"read_verilog -sv -formal rtl/host.v build/{label}.v; "
            "prep -top local_disc -flatten; memory_map; "+test+
            " -show state,start,flash_cs,slot,side,active,value,command_ok -timeout 60"],
            label+".log")
        if expect not in result:
            raise RuntimeError(f"Unexpected flash proof result for {label}")
    prove(source,"station_safety")
    print("PASS: standalone flash commands stay within inactive document and preference banks")
    bank="{4'h2,slot,side}"
    if source.count(bank)!=1:
        raise ValueError("Update the flash fault injections for the new address format")
    for name,bad in (("boot","{4'h0,slot,side}"),("system","{4'h1,slot,side}"),
                     ("active","{4'h2,slot,!side}")):
        prove(source.replace(bank,bad),"fault_flash_"+name,True)
    print("PASS: detected writes to boot, system disc and live save copy")


def main():
    BUILD.mkdir(exist_ok=True)
    (BUILD / "proof.v").write_text(generate(), encoding="ascii")
    result = run(["yosys", "-p",
        "read_verilog -sv rtl/cpu.v build/proof.v; "
        "prep -top proof -flatten; memory_map; opt; "
        "sat -seq 2 -set-at 1 phase 2 -set-at 1 halted 0 "
        "-prove-skip 1 -prove ok 1 -verify -show-ports -timeout 120"], "proof.log")
    if "SUCCESS" not in result:
        raise RuntimeError("No successful proof result")
    print("PASS: G16 retirement and bus effects for arbitrary two-state inputs")
    phases()
    station()


if __name__ == "__main__":
    main()

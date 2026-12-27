"""Generate a one-retirement SAT miter from the NAND graph and actual G16 RTL."""
from .fpga import BUILD, run
from genesis.nand import processor


def generate():
    g = processor()
    names = dict(rom="rom_q", ram="ram_q")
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
    stream.append(f"wire [{g.start + len(g.gates)-1}:0] w; assign w[1:0]=2'b10;")
    for n, bus in g.inputs.items():
        stream.append(f"assign w[{bus[-1]}:{bus[0]}]={names.get(n,n)};")
    for i, (p, q) in enumerate(g.gates, g.start):
        stream.append(f"assign w[{i}]=~(w[{p}] & w[{q}]);")

    def value(name):
        return "{" + ",".join(f"w[{i}]" for i in reversed(g.names[name])) + "}"

    prior = ["next_pc", "next_a", "next_x", "next_sp", "next_rp", "halt"]
    checks = dict(address="ram_addr", code_address="rom_addr", store="store",
                  show="present", put="put", sfx="sfx", out="send")
    stream.append("reg [56:0] expected; reg buses; always @(posedge clk) begin")
    stream.append("expected <= {" + ",".join(map(value, prior)) + "};")
    stream.append("buses <= retire && " + " && ".join(
        f"({value(n)} == {wire})" for n, wire in checks.items()) + ";")
    stream.append("end assign ok = buses && expected == {pc,a,x,sp,rp,halted}; endmodule")
    return "\n".join(stream) + "\n"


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


if __name__ == "__main__":
    main()

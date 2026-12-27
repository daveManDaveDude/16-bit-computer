// G16. Three clocks per instruction, one externally visible retirement.
// Fetch and operand fetch use synchronous one-cycle memories. SHOW may stretch
// the commit phase until the display has accepted the entire back page.
module g16(
    input clk, input reset, input enable,
    output [13:0] rom_addr, input [15:0] rom_q,
    output [11:0] ram_addr, input [15:0] ram_q, output store,
    input [15:0] keys, input [15:0] ticks, input [15:0] aux,
    input accepted, output present, output put, output sfx, output send,
    output reg [13:0] pc, output reg [15:0] a, output reg [15:0] x,
    output reg [4:0] sp, output reg [4:0] rp, output reg halted,
    output reg [15:0] ir, output reg [1:0] phase, output retire,
    output reg [15:0] left, output reg [13:0] link
);
    reg [15:0] stack [0:31];
    reg [13:0] returns [0:31];
    integer i;
    initial for (i=0;i<32;i=i+1) begin
        stack[i]=0;
        returns[i]=0;
    end
    wire [13:0] seq = pc + 1'b1;
    wire [15:0] offset = {{4{ir[11]}},ir[11:0]};
    wire [15:0] insn = phase == 1 ? rom_q : ir;
    assign rom_addr = phase == 0 ? pc : (insn == 13 ? a[13:0] : seq);
    assign ram_addr = insn[11:0] + (insn[15:13] == 3'b010 ? x[11:0] : 12'd0);
    wire commit = !reset && enable && !halted && phase == 2;
    assign present = commit && ir == 2;
    assign retire = commit && (!present || accepted);
    assign store = retire && (ir[15:12] == 3 || ir[15:12] == 5);
    assign put = retire && ir == 14;
    assign sfx = retire && ir == 15;
    assign send = retire && ir == 34;

    wire less = $signed(left) < $signed(a);
    wire equal = left == a;
    reg [15:0] alu;
    always @* begin
        case (ir[3:0])
            0:  alu = left + a;
            1:  alu = left - a;
            2:  alu = left & a;
            3:  alu = left | a;
            4:  alu = left ^ a;
            5:  alu = left << a[3:0];
            6:  alu = left >> a[3:0];
            7:  alu = {15'd0, equal};
            8:  alu = {15'd0, !equal};
            9:  alu = {15'd0, less};
            10: alu = {15'd0, less || equal};
            11: alu = {15'd0, !less && !equal};
            12: alu = {15'd0, !less};
            13: alu = {15'd0, left < a};
            14: alu = {15'd0, left > a};
            15: alu = $signed(left) >>> a[3:0];
        endcase
    end

    always @(posedge clk) begin
        if (reset) begin
            pc <= 0;
            a <= 0;
            x <= 0;
            sp <= 0;
            rp <= 0;
            phase <= 0;
            halted <= 0;
            ir <= 0;
            left <= 0;
            link <= 0;
        end else if (!halted) begin
            case (phase)
                0: phase <= 1;
                1: begin
                    ir <= rom_q;
                    left <= stack[sp - 5'd1];
                    link <= returns[rp - 5'd1];
                    phase <= 2;
                end
                2: if (retire) begin
                    phase <= 0;
                    pc <= seq;
                    case (ir[15:12])
                        0: case (ir[11:0])
                            1: halted <= 1;
                            3: begin
                                stack[sp] <= a;
                                sp <= sp + 1'b1;
                            end
                            4: begin
                                a <= left;
                                sp <= sp - 1'b1;
                            end
                            5: x <= a;
                            6: a <= x;
                            7: begin
                                pc <= link;
                                rp <= rp - 1'b1;
                            end
                            8: a <= -a;
                            9: a <= ~a;
                            10: a <= {15'd0, a==0};
                            11: a <= keys;
                            12: a <= ticks;
                            13: a <= rom_q;
                            16,17,18,19,20,21,22,23,24,25,26,27,28,29,30,31: begin
                                a <= alu;
                                sp <= sp - 1'b1;
                            end
                            32: begin
                                a <= rom_q;
                                pc <= pc + 2'd2;
                            end
                            33: a <= aux;
                            35: pc <= a[13:0];
                            36: x <= x + 1'b1;
                            37: x <= x - 1'b1;
                        endcase
                        1: a <= {4'b0,ir[11:0]};
                        2,4: a <= ram_q;
                        6: a <= a + offset;
                        7: if (a == 0) pc <= seq + offset[13:0];
                        8,9,10,11: pc <= ir[13:0];
                        12,13,14,15: begin
                            returns[rp] <= seq;
                            rp <= rp + 1'b1;
                            pc <= ir[13:0];
                        end
                    endcase
                end
            endcase
        end
    end
endmodule

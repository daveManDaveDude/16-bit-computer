// The 64-Mbit x32 SDR in the GW2AR package. One oscillator domain.
// Outputs change on the posedge. The inverted SDR clock samples at mid-cycle.
// CAS 2, one column per command, auto precharge. No open row to track on
// changes of client. Byte mask bits are active low on the DRAM pins.
module sdram #(parameter POWERUP=8192, parameter REFRESH=320)(
    input clk, input reset,
    input go, output ready, input [20:0] address,
    input [3:0] write_lanes, input [31:0] data,
    output reg done=0, output reg [31:0] result,
    output O_sdram_clk, O_sdram_cke, O_sdram_cs_n,
    output O_sdram_ras_n, O_sdram_cas_n, O_sdram_wen_n,
    output reg [10:0] O_sdram_addr, output reg [1:0] O_sdram_ba,
    output reg [3:0] O_sdram_dqm, inout [31:0] IO_sdram_dq
);
    localparam NOP=3'b111, PRE=3'b010, ACT=3'b011, RD=3'b101, WR=3'b100,
               MRS=3'b000, REF=3'b001;
    localparam BOOT=0, INIT_REF=1, SET_MODE=2, IDLE=3, COLUMN=4,
               LATENCY=5, CAPTURE=6, GAP=7;
    reg [2:0] state=BOOT, command=NOP;
    reg [13:0] delay=POWERUP;
    reg [8:0] age=0;
    reg [3:0] priming=0;
    reg [7:0] col;
    reg [3:0] lanes;
    reg [31:0] word;
    reg driving=0;
`ifdef SYNTHESIS
    ODDR forward_clock(.CLK(clk),.D0(1'b0),.D1(1'b1),.TX(1'b0),.Q0(O_sdram_clk));
`else
    assign O_sdram_clk=~clk;
`endif
    assign O_sdram_cke=1;
    assign O_sdram_cs_n=0;
    assign {O_sdram_ras_n,O_sdram_cas_n,O_sdram_wen_n}=command;
    assign IO_sdram_dq=driving ? word : 32'bz;
    assign ready=state==IDLE && age<REFRESH && !reset && !done;

    // Keep the input capture registers at the bus, with no select logic.
    reg [31:0] sample;
    always @(posedge clk) sample<=IO_sdram_dq;
    always @(posedge clk) begin
        command<=NOP;
        O_sdram_dqm<=0;
        driving<=0;
        done<=0;
        if (age<REFRESH) age<=age+1'b1;
        if (reset) begin
            state<=BOOT;
            delay<=POWERUP;
            age<=0;
            priming<=0;
        end else case(state)
            BOOT: if(delay!=0) delay<=delay-1'b1;
                else begin
                    command<=PRE;
                    O_sdram_addr<=11'h400;
                    O_sdram_ba<=0;
                    delay<=3;
                    state<=INIT_REF;
                end
            INIT_REF: if(delay!=0) delay<=delay-1'b1;
                else begin
                    command<=REF;
                    priming<=priming+1'b1;
                    if(priming==7) state<=SET_MODE;
                    delay<=3;
                end
            SET_MODE: if(delay!=0) delay<=delay-1'b1;
                else begin
                    command<=MRS;
                    O_sdram_addr<=11'h020;
                    delay<=2;
                    age<=0;
                    state<=GAP;
                end
            IDLE: if(age>=REFRESH) begin
                    command<=REF;
                    delay<=2;
                    age<=0;
                    state<=GAP;
                end else if(go && !done) begin
                    command<=ACT;
                    O_sdram_ba<=address[20:19];
                    O_sdram_addr<=address[18:8];
                    col<=address[7:0];
                    word<=data;
                    lanes<=write_lanes;
                    state<=COLUMN;
                end
            COLUMN: begin
                command<=|lanes ? WR : RD;
                O_sdram_addr<={3'b100,col};
                O_sdram_dqm<=|lanes ? ~lanes : 4'd0;
                driving<=|lanes;
                state<=LATENCY;
                delay<=2;
            end
            LATENCY: if(delay!=0) delay<=delay-1'b1;
                     else state<=CAPTURE;
            CAPTURE: begin
                result<=sample;
                done<=1;
                state<=IDLE;
            end
            GAP: if(delay!=0) delay<=delay-1'b1;
                 else state<=IDLE;
        endcase
    end
endmodule

// Cartridge SDR controller for the on-package x32 SDRAM. As in Beacon, use
// single columns, CAS 2, auto precharge and a half-cycle forwarded clock.
// For a read, issue ACT at cycle 0, RD at 1, capture DQ at 4 and let the
// selected client consume the registered value at 5. Writes need no read
// pipeline. Keep a complete turnaround interval before the next ACT.
module d16_memory(
    input clk, reset, go, output ready, input [20:0] address,
    input [3:0] write_lanes, input [31:0] data,
    output done, output reg [31:0] result,
    output O_sdram_clk, O_sdram_cke, O_sdram_cs_n,
    output O_sdram_ras_n, O_sdram_cas_n, O_sdram_wen_n,
    output reg [10:0] O_sdram_addr, output reg [1:0] O_sdram_ba,
    output reg [3:0] O_sdram_dqm, inout [31:0] IO_sdram_dq
);
    localparam NOP=7, PRE=2, ACT=3, RD=5, WR=4, MRS=0, REF=1;
    localparam BOOT=0, PRIME=1, MODE=2, GAP=3, IDLE=4, COLUMN=5,
        CAS1=6, CAS2=7, SAMPLE=8, COMPLETE=9;
    reg [3:0] state=BOOT;
    reg [2:0] command=NOP,priming;
    reg [13:0] pause_count=8192;
    reg [8:0] age;
    reg [7:0] col;
    reg [3:0] lanes;
    reg [31:0] word;
    reg drive=0;
`ifdef SYNTHESIS
    ODDR forward_clock(.CLK(clk),.D0(1'b0),.D1(1'b1),.TX(1'b0),.Q0(O_sdram_clk));
`else
    assign O_sdram_clk=~clk;
`endif
    assign O_sdram_cke=1;
    assign O_sdram_cs_n=0;
    assign {O_sdram_ras_n,O_sdram_cas_n,O_sdram_wen_n}=command;
    assign IO_sdram_dq=drive ? word : 32'bz;
    assign ready=state==IDLE && age<320 && !reset;
    assign done=state==COMPLETE;
    always @(posedge clk)result<=IO_sdram_dq;
    always @(posedge clk)begin
        command<=NOP;
        drive<=0;
        O_sdram_dqm<=0;
        if(pause_count!=0)pause_count<=pause_count-1'b1;
        if(age<320)age<=age+1'b1;
        if(reset)begin
            state<=BOOT;
            pause_count<=8192;
            priming<=0;
            age<=0;
        end else case(state)
            BOOT:if(!pause_count)begin
                command<=PRE;
                O_sdram_addr<=11'h400;
                O_sdram_ba<=0;
                state<=PRIME;
                pause_count<=3;
            end
            PRIME:if(!pause_count)begin
                command<=REF;
                priming<=priming+1'b1;
                if(priming==7)state<=MODE;
                pause_count<=3;
            end
            MODE:if(!pause_count)begin
                command<=MRS;
                O_sdram_addr<=11'h020;
                state<=GAP;
                pause_count<=2;
                age<=0;
            end
            GAP:if(!pause_count)state<=IDLE;
            IDLE:if(age>=320)begin
                command<=REF;
                age<=0;
                pause_count<=2;
                state<=GAP;
            end else if(go)begin
                command<=ACT;
                O_sdram_ba<=address[20:19];
                O_sdram_addr<=address[18:8];
                col<=address[7:0];
                lanes<=write_lanes;
                word<=data;
                state<=COLUMN;
            end
            COLUMN:begin
                command<=|lanes ? WR : RD;
                O_sdram_addr<={3'b100,col};
                O_sdram_dqm<=|lanes ? ~lanes : 0;
                drive<=|lanes;
                state<=CAS1;
            end
            CAS1:state<=|lanes ? COMPLETE : CAS2;
            CAS2:state<=SAMPLE;
            SAMPLE:state<=COMPLETE;
            COMPLETE:state<=IDLE;
        endcase
    end
endmodule

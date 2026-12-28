// Keep the complete board top. Terminate only at the hard TAP, clock
// source, and OSER10 inputs. Host transfers still cross the toggle CDC.
module beacon_scanout(
`ifdef STATION
    output nor_cs,nor_clk,nor_out,input nor_in,
`endif
    input sys,clk,lock,rx,change,
    input [559:0] packet,
    output [639:0] reply,
    output [29:0] symbols, output [10:0] col, output [9:0] row,
    output [31:0] digest,reads,writes,refreshes,
    output [15:0] good,bad,a, output [1:0] pass,mode,
    output reset,failed,fire,ready,mounted,video_fault,swap,game
);
    wire sc,cke,cs,ras,cas,we;
    wire [10:0] addr;
    wire [1:0] bank;
    wire [3:0] mask;
    wire [31:0] dq;
    top dut(.osc(sys),.key(2'd0),.rx(rx),.tx(),.led(),.video_p(),.video_n(),
`ifdef STATION
        .flash_cs(nor_cs),.flash_clk(nor_clk),.flash_mosi(nor_out),.flash_miso(nor_in),
`endif
        .O_sdram_clk(sc),.O_sdram_cke(cke),.O_sdram_cs_n(cs),
        .O_sdram_ras_n(ras),.O_sdram_cas_n(cas),.O_sdram_wen_n(we),
        .O_sdram_addr(addr),.O_sdram_ba(bank),.O_sdram_dqm(mask),.IO_sdram_dq(dq));
    sdr_chip dram(sc,cke,cs,ras,cas,we,addr,bank,mask,dq);
    assign reads=dram.reads;
    assign writes=dram.writes;
    assign refreshes=dram.refreshes;
    assign reply=dut.scope.view[767:128];
    assign digest=dut.field;
    assign col=dut.col;
    assign row=dut.row;
    assign pass=dut.pass;
    assign mode=dut.mode;
    assign ready=dut.ready;
    assign mounted=dut.mounted;
    assign reset=dut.reset;
    assign good=dut.good;
    assign bad=dut.bad;
    assign failed=dut.failed;
    assign fire=dut.fire && !dut.options[3];
    assign a=dut.a;
    assign video_fault=dut.overflow || dut.overrun || dut.late || dut.excess;
    assign swap=dut.swap;
    assign game=dut.game;
    wire [39:0] inputs;
    wire [3:0] held;
    genvar i;
    generate for(i=0;i<4;i=i+1)begin: lanes
        assign inputs[i*10 +: 10]=dut.hdmi.lane[i].ser.parallel;
        assign held[i]=dut.hdmi.lane[i].ser.RESET;
    end endgenerate
    assign symbols=(|held || inputs[39:30]!=10'b1111100000) ? 30'd0 : inputs[29:0];
endmodule

module probe #(parameter WIDTH=768,COMMAND=560)(input [WIDTH-1:0] view,
    output [COMMAND-1:0] command,output change);
    assign command=beacon_scanout.packet;
    assign change=beacon_scanout.change;
endmodule

// The test drives the derived 74.25 MHz clock. It does not assert
// anything about the 371.25 MHz serializer clock or the analogue link.
module rPLL #(parameter FCLKIN="",IDIV_SEL=0,FBDIV_SEL=0,ODIV_SEL=0)(
    input CLKIN, RESET, RESET_P, CLKFB, input [5:0] FBDSEL, IDSEL, ODSEL,
    input [3:0] PSDA, DUTYDA, FDLY, output CLKOUT,LOCK);
    assign LOCK=beacon_scanout.lock;
    assign CLKOUT=beacon_scanout.clk;
endmodule
module CLKDIV #(parameter DIV_MODE="5")(input HCLKIN,RESETN,CALIB,output CLKOUT);
    assign CLKOUT=HCLKIN;
endmodule
`include "tests/serializer.vh"

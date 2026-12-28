// Terminate only at real pins. Input is a UART wire. The NOR is driven
// by the C++ fixture. The reference SDRAM chip enforces command timings.
module tb_dock(input osc,boot,clk,reset, input [1:0] buttons, input rx, output tx,
    input [15:0] command, input strobe, output [111:0] view,
    output flash_cs,flash_clk,flash_mosi,input flash_miso,
    output [10:0] col, output [9:0] row, output [23:0] rgb, output active,ho,vo,
    output quiet,sample_valid, output [15:0] pcm, output [29:0] symbols,
    output [31:0] writes,reads,signature,field, output reg [31:0] reused=0, fetched=0, output [1:0] pass,mode,
    output mounted,playing,slot,reading,damaged,trouble,ready,artwork,
    output [15:0] ticks,good,bad, output [13:0] pc, output [3:0] state,game_state,
    input [11:0] peek, output [15:0] local_word, input [20:0] address, output [31:0] memory,
    output [15:0] meter_value, output [7:0] heartbeat, output [31:0] front);
    wire O_sdram_clk,O_sdram_cke,O_sdram_cs_n,O_sdram_ras_n,O_sdram_cas_n,O_sdram_wen_n;
    wire [10:0] O_sdram_addr;
    wire [1:0] O_sdram_ba;
    wire [3:0] O_sdram_dqm;
    wire [31:0] IO_sdram_dq;
    wire [11:0] meter;
    wire [5:0] led;
    wire [3:0] positive,negative;
    dock_system box(.*);
    video_link hdmi(clk,clk,reset,rgb,active,ho,vo,col,row,osc,quiet,sample_valid,pcm,
        strobe && command[15:12]==4'h5,{4'ha,command[11:0]},meter,positive,negative);
    wire [39:0] lanes;
    wire [3:0] held;
    genvar i;
    generate for(i=0;i<4;i=i+1)begin: pins
        assign lanes[i*10+:10]=hdmi.lane[i].ser.parallel;
        assign held[i]=hdmi.lane[i].ser.RESET;
    end endgenerate
    assign symbols=(|held || lanes[39:30]!=10'b1111100000) ? 30'd0 : lanes[29:0];
    sdr_chip #(.POWERUP(8180)) chip(O_sdram_clk,O_sdram_cke,O_sdram_cs_n,
        O_sdram_ras_n,O_sdram_cas_n,O_sdram_wen_n,O_sdram_addr,O_sdram_ba,O_sdram_dqm,IO_sdram_dq);
    always @(posedge osc)begin
        if(!box.playing)begin reused<=0;fetched<=0;end
        else begin
            if(box.cartridge.gpu.painter.state==5 && box.cartridge.gpu.painter.cache_hit)
                reused<=reused+1'b1;
            if(box.cartridge.gpu.painter.state==5 && box.cartridge.gpu.painter.ack)
                fetched<=fetched+1'b1;
        end
    end
    assign local_word=box.bus.ram[peek];
    assign memory=chip.words[address];
    assign writes=chip.writes;
    assign reads=chip.reads;
    assign signature=box.signature;
    assign field=box.field;
    assign pass=box.pass;
    assign mode=box.mode;
    assign pc=box.pc;
    assign state=box.state;
    assign game_state=box.game_state;
    assign mounted=box.mounted;
    assign artwork=box.artwork;
    assign playing=box.playing;
    assign slot=box.slot;
    assign reading=box.reading;
    assign damaged=box.damaged;
    assign trouble=box.trouble;
    assign ready=box.ready;
    assign good=playing ? box.pad_good : box.good;
    assign bad=playing ? box.pad_bad : box.bad;
    assign ticks=box.count;
    assign meter_value={4'd0,meter};
    assign heartbeat=box.kind;
    assign front={box.desk.late,box.beam_late,box.late,box.overflow,box.overrun,box.excess,
                  box.failed,box.page,box.request,box.loader.state,box.progress,box.amount,2'b00};
endmodule
`include "tests/serializer.vh"

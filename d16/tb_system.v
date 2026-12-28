// Pin-level SDR chip and both clocks. The harness transfers a real compiled
// G16 program, observes the CPU memory and checks every scaled video pixel.
module tb_d16(input osc,boot,clk,reset, input [1:0] buttons,
    input [15:0] command, input [255:0] payload, input strobe,
    output [319:0] view, input rx, output tx, output [5:0] led,
    output [10:0] col, output [9:0] row, output [23:0] rgb,
    output active,ho,vo,running,sample_valid,output [15:0] pcm,
    input [11:0] inspect_ram, output [15:0] observed,
    output [15:0] a,ir, output retire, output [15:0] keys,
    output [29:0] symbols,output fire,output [15:0] sound,
    output audio_req,audio_ack,output [20:0] audio_address,
    output [31:0] writes,reads);
    wire O_sdram_clk,O_sdram_cke,O_sdram_cs_n,O_sdram_ras_n,O_sdram_cas_n,O_sdram_wen_n;
    wire [10:0] O_sdram_addr;
    wire [1:0] O_sdram_ba;
    wire [3:0] O_sdram_dqm;
    wire [31:0] IO_sdram_dq;
    wire [11:0] meter;
    wire [3:0] positive,negative;
    d16_system box(.*);
    assign fire=box.fire;
    assign sound=box.sound;
    // Observe only the mixer's external memory interface. The reference
    // backs its independent voices with the IWAD data on the host.
    assign audio_req=box.pcm_req;
    assign audio_address=box.pcm_addr;
    assign audio_ack=box.done && box.owner==1;
    // The clock generator and differential pins are outside this digital
    // test. Everything up to the four serializer inputs is the board design.
    video_link hdmi(clk,clk,reset,rgb,active,ho,vo,
        col,row,osc,!running,sample_valid,pcm,strobe,command,meter,positive,negative);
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
    initial $readmemh("build/d16/chip.hex",chip.words);
    assign observed=box.machine.ram[inspect_ram];
    assign a=box.machine.a;
    assign ir=box.machine.ir;
    assign retire=box.machine.cpu.retire;
    assign keys=box.keys;
    assign writes=chip.writes;
    assign reads=chip.reads;
endmodule
`include "tests/serializer.vh"

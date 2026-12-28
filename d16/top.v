// Tang Nano 20K. No SPI flash interface. Loading this image into SRAM leaves
// the startup image and the Beacon document store unchanged.
module top(input osc, input [1:0] key, input rx, output tx, output [5:0] led,
    output [3:0] video_p,output [3:0] video_n,
    output O_sdram_clk, O_sdram_cke, O_sdram_cs_n,
    output O_sdram_ras_n, O_sdram_cas_n, O_sdram_wen_n,
    output [10:0] O_sdram_addr, output [1:0] O_sdram_ba,
    output [3:0] O_sdram_dqm, inout [31:0] IO_sdram_dq);
    (* keep *) wire clk,fast;
    wire locked,reset;
    video_clocks clocks(osc,clk,fast,locked,reset);
    reg [3:0] power=0;
    reg [1:0] k1,k2,buttons=0;
    reg [15:0] steady=0;
    always @(posedge osc)begin
        power<={power[2:0],locked};
        k1<=key;
        k2<=k1;
        if(k1!=k2)steady<=0;
        else if(!(&steady))steady<=steady+1'b1;
        else buttons<=k2;
    end
    wire boot=!power[3];
    wire [15:0] command,pcm;
    wire [255:0] payload;
    wire [319:0] view;
    wire change;
    probe #(.WIDTH(320),.COMMAND(272)) scope(view,{command,payload},change);
    reg [2:0] toggle=0;
    always @(posedge osc)toggle<={toggle[1:0],change};
    wire strobe=toggle[1]!=toggle[2];

    wire [10:0] col;
    wire [9:0] row;
    wire [23:0] rgb;
    wire active,ho,vo,running,sample_valid;
    wire [11:0] meter;
    d16_system system_bus(.*);
    // Keep the same live mode control and serializer-input monitor as
    // Beacon. Commands ADxx and AExx never access the cartridge loader.
    video_link hdmi(clk,fast,reset,rgb,active,ho,vo,
        col,row,osc,!running,sample_valid,pcm,strobe,command,meter,video_p,video_n);
endmodule

// One configuration, one G16, one continuous 720p60 link.
module top(input osc, input [1:0] key, input rx, output tx, output [5:0] led,
    output flash_cs,flash_clk,flash_mosi,input flash_miso,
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
    wire [111:0] view;
    wire change;
    probe #(.WIDTH(128),.COMMAND(16)) scope({16'h4716,view},command,change);
    reg [2:0] toggle=0;
    always @(posedge osc)toggle<={toggle[1:0],change};
    wire strobe=toggle[1]!=toggle[2];

    wire [10:0] col;
    wire [9:0] row;
    wire [23:0] rgb;
    wire active,ho,vo,quiet,sample_valid;
    wire [11:0] meter;
    dock_system system_bus(.*);
    video_link hdmi(clk,fast,reset,rgb,active,ho,vo,col,row,osc,quiet,
        sample_valid,pcm,strobe && command[15:12]==4'h5,{4'ha,command[11:0]},meter,video_p,video_n);
endmodule

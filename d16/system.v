module d16_system(input osc,boot,clk,reset, input [1:0] buttons,
    input [15:0] command, input [255:0] payload, input strobe,
    output [319:0] view, input rx,output tx, output [5:0] led,
    output [10:0] col,output [9:0] row,output [23:0] rgb,
    output active,ho,vo, output running,output sample_valid, output [15:0] pcm,
    input [11:0] meter,
    output O_sdram_clk, O_sdram_cke, O_sdram_cs_n,
    output O_sdram_ras_n, O_sdram_cas_n, O_sdram_wen_n,
    output [10:0] O_sdram_addr, output [1:0] O_sdram_ba,
    output [3:0] O_sdram_dqm, inout [31:0] IO_sdram_dq);
    wire de,hs,vs,blank;
    raster timing(clk,reset,col,row,de,hs,vs,);
    wire [20:0] host_addr,core_addr,beam_addr,pcm_addr;
    wire [31:0] host_data,core_data,q,checksum,signature;
    wire [3:0] core_lanes,state;
    wire [7:0] received,warp,action,flash,pal_index;
    wire [15:0] keys,mouse,ticks,sound,inspected,good,bad;
    wire [11:0] inspect;
    wire [13:0] pc;
    wire [23:0] cost;
    wire done,ready,busy,valid,online,late,page,swap,pal_write,halted,fire;
    wire host_req,host_wr,beam_req,core_req,pcm_req;
    wire clear=boot || !running;
    reg [1:0] owner;
    d16_loader host(osc,boot,strobe,command,payload,running,busy,host_addr,checksum,inspect,
        host_req,host_wr,host_data,done && owner==0,q);
    uart serial(osc,rx,tx,received,valid,ticks[7:0],swap,);
    d16_pad pad(osc,clear,valid,received,swap,keys,mouse,warp,action,good,bad);
    wire [15:0] controls=keys|{8'b0,buttons,6'b0};
    d16_core machine(osc,clear,blank,controls,mouse,warp,action,
        page,swap,ticks,online,flash,pal_write,pal_index,fire,sound,core_req,core_addr,
        core_lanes,core_data,done && owner==3,q,inspect,inspected,pc,state,halted,
        signature,cost);
    d16_beam beam(osc,clear,clk,reset,col,row,de,hs,vs,online,page,swap,flash,
        pal_write,pal_index,beam_req,beam_addr,done && owner==2,q,
        rgb,active,ho,vo,blank,late);
    d16_pcm mixer(osc,clear,fire,sound,pcm_req,pcm_addr,done && owner==1,q,sample_valid,pcm);

    // A mixer request lasts at most twelve SDRAM transactions. At a new
    // strip, the beam needs 320 in 9,600 clocks. Render in all remaining slots.
    wire [1:0] client=!running ? 0 : pcm_req ? 1 : beam_req ? 2 : 3;
    wire pending=running ? pcm_req || beam_req || core_req : host_req;
    wire [20:0] addr=client==0 ? host_addr : client==1 ? pcm_addr :
                     client==2 ? beam_addr : core_addr;
    wire [3:0] mask=client==0 ? {4{host_wr}} : client==3 ? core_lanes : 0;
    always @(posedge osc)if(ready && pending)owner<=client;
    d16_memory main_ram(osc,boot,pending,ready,addr,mask,running ? core_data : host_data,done,q,
        O_sdram_clk,O_sdram_cke,O_sdram_cs_n,O_sdram_ras_n,O_sdram_cas_n,O_sdram_wen_n,
        O_sdram_addr,O_sdram_ba,O_sdram_dqm,IO_sdram_dq);

    reg [15:0] last_sound;
    reg [7:0] events;
    reg [11:0] meter_sync,meter_value;
    always @(posedge osc)begin
        meter_sync<=meter;
        meter_value<=meter_sync;
        if(clear)begin last_sound<=0;events<=0;end
        else if(fire)begin last_sound<=sound;events<=events+1'b1;end
    end
    assign led=~{halted||late,running,online,keys[6],ticks[3],busy};
    assign view={
        8'h16,events, 4'd0,meter_value, last_sound, 4'd0,inspect, inspected,
        controls, bad, good, 4'd0,state,cost, signature,
        16'h4716,16'hd016,ticks,2'b0,pc,checksum,
        5'd0,!boot,halted,late,online,running,busy,host_addr};
endmodule

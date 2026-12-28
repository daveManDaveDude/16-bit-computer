// Beacon 2 board image. Keep the proven 720p audio link and one physical
// clock domain for all CPU, SDRAM and USB operations.
module top(input osc, input [1:0] key, input rx, output tx, output [5:0] led,
`ifdef STATION
    output flash_cs,flash_clk,flash_mosi,input flash_miso,
`endif
    output [3:0] video_p, output [3:0] video_n,
    output O_sdram_clk, O_sdram_cke, O_sdram_cs_n,
    output O_sdram_ras_n, O_sdram_cas_n, O_sdram_wen_n,
    output [10:0] O_sdram_addr, output [1:0] O_sdram_ba,
    output [3:0] O_sdram_dqm, inout [31:0] IO_sdram_dq);
    wire clk,fast,locked,reset,de,hs,vs,blank;
    wire [10:0] col;
    wire [9:0] row;
    video_clocks clocks(osc,clk,fast,locked,reset);
    raster timing(clk,reset,col,row,de,hs,vs,blank);
    reg [3:0] power=0;
    reg [1:0] k1,k2,buttons=0;
    reg [15:0] steady=0;
    always @(posedge osc) begin
        power<={power[2:0],locked};
        k1<=key;
        k2<=k1;
        if(k1!=k2) steady<=0;
        else if(!(&steady)) steady<=steady+1'b1;
        else buttons<=k2;
    end
    wire boot=!power[3];
    wire [13:0] pc;
    wire [15:0] a,x,ir,keys,ticks,port_out,cost;
    wire [4:0] sp,rp;
    wire [5:0] options,defaults;
    wire [1:0] phase,mode,pass;
    wire [3:0] state,save_status;
    wire retire,present,swap,fire,restart,ready,terminal,excess,failed;
    reg [11:0] inspect=0;
    wire [15:0] inspected;
    wire [15:0] command,arg,tag;
    wire [511:0] payload;
    wire [639:0] view;
    wire change;
    reg [111:0] snapshot=0;
    probe #(.WIDTH(768),.COMMAND(560)) scope({view,16'h4716,snapshot},
        {command,arg,tag,payload},change);
    reg [2:0] toggle=0;
    always @(posedge osc) toggle<={toggle[1:0],change};
    wire strobe=toggle[1]!=toggle[2];

    wire [7:0] received,character,high;
    wire valid,cancel;
    wire [10:0] mx;
    wire [9:0] my;
    wire [15:0] serial_keys,good,bad;
    wire [6:0] depth;
    uart serial(osc,rx,tx,received,valid,ticks[7:0],swap,);
    beacon_io input_port(osc,boot,valid,received,swap,restart,mode,terminal,
         mx,my,serial_keys,character,high,cancel,good,bad,depth);
    wire [15:0] controls=serial_keys | (mode[1] ? {9'd0,|buttons,4'd0,buttons} : 16'd0);

    // Fixed priority at transaction boundaries. One background line takes
    // 40 of at most 2,400 oscillator-clock intervals, each seven clocks.
    wire [20:0] test_addr,first,host_addr,sky_addr;
    wire [21:0] cpu_addr;
    wire [31:0] expected,observed,test_data,host_data,readback;
    wire [15:0] cpu_data,calendar;
    wire [3:0] mask,sea;
    wire clear_scratch,clear_heap,mounted,save,late,host_req,host_wr,sky_req,cpu_req,cpu_wr;
    wire connected;
    wire [5:0] progress;
    wire ram_ready,done;
    reg [1:0] owner;
    reg online=0;
    wire [1:0] client=sky_req ? 0 : pass!=3 ? 1 : host_req ? 2 : 3;
    wire pending=client!=3 || cpu_req;
    always @(posedge osc)begin
        if(boot)online<=0;
        else if(pass==3)online<=1;
        if(pending && ram_ready)owner<=client;
    end
    memcheck check(osc,boot,clear_scratch,clear_heap,pass,test_addr,mask,test_data,done && owner==1,
                   readback,failed,first,observed,expected);
`ifdef STATION
    local_disc volume(flash_cs,flash_clk,flash_mosi,flash_miso,
        osc,boot,ready,strobe,command,arg,tag,payload,pass,failed,
`else
    beacon_host volume(osc,boot,ready,strobe,command,arg,tag,payload,pass,failed,
`endif
        mode,options,save,a[3:0],view,mounted,defaults,calendar,save_status,connected,progress,
        host_req,host_addr,host_wr,host_data,done && owner==2,readback);
    wire [20:0] addr=client==0 ? sky_addr : client==1 ? test_addr :
                     client==2 ? host_addr : cpu_addr[21:1];
    wire [3:0] lanes=client==0 ? 0 : client==1 ? mask :
                     client==2 ? {4{host_wr}} : (!cpu_wr ? 0 : cpu_addr[0] ? 12 : 3);
    wire [31:0] wr_data=client==1 ? test_data : client==2 ? host_data : {2{cpu_data}};
    sdram main_ram(osc,boot,pending,ram_ready,addr,lanes,wr_data,done,readback,
        O_sdram_clk,O_sdram_cke,O_sdram_cs_n,O_sdram_ras_n,O_sdram_cas_n,O_sdram_wen_n,
        O_sdram_addr,O_sdram_ba,O_sdram_dqm,IO_sdram_dq);

    wire page,request,list_write,guest_frame,overrun,cfg,emit,blitting,overflow;
    wire [8:0] list_addr;
    wire [31:0] list_data;
    wire [7:0] objects;
    wire [1:0] style;
    wire [15:0] picture,refresh;
    wire [23:0] game_rgb,desk_rgb;
    wire active,ho,vo;
    beacon_system system_bus(osc,boot,pass,failed,clear_scratch,clear_heap,
        cpu_req,cpu_addr,cpu_wr,cpu_data,done && owner==3,cpu_addr[0] ? readback[31:16] : readback[15:0],
        controls,character,high,mx,my,cancel,terminal,mode,ready,restart,
        mounted,defaults,save_status,save,calendar,connected,progress,cfg,emit,blitting,
        list_write,list_addr,list_data,page,request,guest_frame,objects,style,
        inspect,inspected,pc,a,x,ir,sp,rp,phase,retire,present,swap,fire,
        keys,ticks,port_out,cost,excess,state);

    // Vesper owns the acknowledgement for both display modes. Switch only
    // when it accepts a complete page, including the first after an app exits.
    reg [1:0] req=0;
    reg game=0,visible=0;
    always @(posedge clk) begin
        req<={req[0],request};
        if(reset)begin
            game<=0;
            visible<=0;
        end else if(blank && req[1]!=page)begin
            game<=guest_frame;
            visible<=1;
        end
    end
    underlay scene(clk,reset,col,row,game,osc,online,sky_req,sky_addr,
                   done && owner==0,readback,sea,late);
    desktop desk(osc,boot,!request,cfg,emit,a,blitting,overflow,options,
                 clk,reset,blank,page,col,row,sea,mounted,mx,my,desk_rgb);
    display vdp(osc,list_write,list_addr,list_data,request,objects,style,
        clk,reset,col,row,de,hs,vs,blank,page,overrun,game_rgb,active,ho,vo,picture,refresh,sea);
    wire [23:0] rgb=!visible ? 24'h19223b : game ? game_rgb : desk_rgb;
    wire [11:0] meter;
    video_link hdmi(clk,fast,reset,rgb,active,ho,vo,col,row,osc,restart,
                    fire && !options[3],a,strobe,command,meter,video_p,video_n);

    // Fold all active pixels after the final cursor and guest mux.
    reg [31:0] digest=0,field=0,d1,d2;
    always @(posedge clk)begin
        if(blank)begin field<=digest;digest<=0;end
        // A rotation alone cancels every group of four identical 4x
        // scanlines. Feed back the high bit so guest frames count too.
        else if(active)digest<={digest[30:0],1'b0}^
            (digest[31] ? 32'h04c11db7 : 32'd0)^{8'd0,rgb};
    end
    reg [4:0] delay=0;
    reg [2:0] select=0;
    reg [15:0] f1,f2,executed=0;
    reg [11:0] audio1,audio2;
    reg [7:0] effect=0,events=0;
    wire [15:0] flags={failed,excess || overflow,overrun || late,1'b0,phase,rp,sp};
    assign led=~{failed || excess || overflow || overrun || late,mounted,ticks[5],mode,ready};
    always @(posedge osc)begin
        d1<=field;d2<=d1;f1<=refresh;f2<=f1;
        audio1<=meter;audio2<=audio1;
        if(restart)executed<=0;
        else if(retire)executed<=executed+1'b1;
        if(fire)begin effect<=a[7:0];events<=events+1'b1;end
        if(strobe)begin
            if(command[15:12]==4)begin inspect<=command[11:0];select<=2;end
            if(command[15:12]==5)select<=command[2:0];
        end
        // Worst case after setting inspect is one fetch, one store,
        // a synchronous RAM read and one register before capture.
        delay<={delay[3:0],strobe};
        if(delay[4])case(select)
            0:snapshot<={ticks,flags,executed,ir,x,a,2'd0,pc};
            1:snapshot<={ticks,cost,d2,f2,objects,keys[7:0],flags};
            2:snapshot<={ticks,flags,keys,port_out,8'd0,effect,4'd0,inspect,inspected};
            3:snapshot<={ticks,flags,port_out,events,effect,keys,controls,
                         audio2,restart,locked,present,request};
`ifdef STATION
            4:snapshot<={16'h534c,16'h4703,good,bad,5'd0,mx,6'd0,my,9'd0,depth};
`else
            4:snapshot<={16'h534c,16'h4702,good,bad,5'd0,mx,6'd0,my,9'd0,depth};
`endif
            5:snapshot<={16'h4243,flags,2'd0,options,state,mode,pass,expected,observed};
            6:snapshot<={16'h4243,pass,failed,first,test_addr,3'd0,16'd0,d2};
            7:snapshot<={16'h4243,calendar,good,bad,save_status,mode,ready,mounted,8'd0,
                         6'd0,my,5'd0,mx};
        endcase
    end
endmodule

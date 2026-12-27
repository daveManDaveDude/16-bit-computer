module top(input osc, input [1:0] key, input rx, output tx, output [5:0] led,
           output [3:0] video_p, output [3:0] video_n);
    wire clk,fast,locked,reset,de,hs,vs,tick,active,ho,vo;
    wire [10:0] col;
    wire [9:0] row;
    wire [23:0] rgb;
    video_clocks clocks(osc,clk,fast,locked,reset);
    raster timing(clk,reset,col,row,de,hs,vs,tick);

    wire page, request, list_write, overrun;
    wire [8:0] list_addr;
    wire [31:0] list_data;
    wire [7:0] objects;
    wire [1:0] style;
    wire [15:0] picture, refresh;
    display vdp(osc,list_write,list_addr,list_data,request,objects,style,
        clk,reset,col,row,de,hs,vs,tick,page,overrun,rgb,active,ho,vo,picture,refresh);

    // Independent control paths. A user scan shifts in a command and returns
    // the previous coherent 7-word snapshot. Button changes must persist 2.4ms.
    wire [15:0] command;
    wire change;
    reg [111:0] snapshot=0;
`ifdef GENESIS_AUDIO
    // The TV build keeps the short debug port and fixes the cartridge in ROM.
    probe #(.WIDTH(128),.COMMAND(16)) scope({16'h4716,snapshot},command,change);
`else
    // A short 128-bit scan still reads the legacy low words and writes
    // the top 16 command bits. Extended scans carry a 32-word sector.
    wire [639:0] wide_view;
    wire [15:0] response_id, response_check;
    wire [511:0] response;
    probe #(.WIDTH(768),.COMMAND(560)) scope({wide_view,16'h4716,snapshot},
        {command,response_id,response_check,response}, change);
`endif
    reg [2:0] toggle=0;
    reg [3:0] power=0;
    reg [1:0] k1=0, k2=0, buttons=0;
    reg [15:0] stable=0;
    wire event_ready = toggle[2] != toggle[1];
    wire [3:0] op = command[15:12];
    wire soft_reset = event_ready && op == 2 && command[2];
    wire boot = !power[3] || soft_reset;
    always @(posedge osc) begin
        toggle <= {toggle[1:0],change};
        power <= {power[2:0],locked};
        k1 <= key;
        k2 <= k1;
        if (k1 != k2) stable <= 0;
        else if (!(&stable)) stable <= stable + 1'b1;
        else buttons <= k2;
    end

    wire [13:0] pc;
    wire [15:0] a,x,ir,ticks,keys,sound,frame_hash,frame_cost,port_out;
    wire [4:0] sp,rp;
    wire [1:0] phase;
    wire halted,retire,present,swap,audio_write,excess,clearing;
    reg [11:0] inspect=0;
    wire [15:0] inspected;
    reg [7:0] external_keys=0, ascii=0;
    reg [23:0] ttl=0;
    reg [1:0] run_mode=0;
    reg [1:0] view=0;
    reg view_input=0;
    wire running = run_mode != 1;
    wire loading, upload, send, disk_mode, waiting;
`ifdef GENESIS_AUDIO
    wire [11:0] meter;
    reg [11:0] audio1, audio2;
    video_link hdmi(clk,fast,reset,rgb,active,ho,vo,col,row,osc,boot || loading,
                    audio_write,a,event_ready,command,meter,video_p,video_n);
    always @(posedge osc) begin
        audio1 <= meter;
        audio2 <= audio1;
    end
`else
    wire [11:0] audio2=0;
    video_link hdmi(clk,fast,reset,rgb,active,ho,vo,video_p,video_n);
`endif
    wire [7:0] received;
    wire valid,busy;
    uart keyboard(osc,rx,tx,received,valid,ticks[7:0],swap,busy);
    wire [15:0] serial_keys, reports, dropped;
    wire [7:0] point_hi;
    wire [6:0] code;
    wire character;
    wire [4:0] queued;
    desk_input input_port(osc,boot || loading || disk_mode,valid,received,port_out[8],swap,
                          serial_keys,point_hi,character,code,reports,dropped,queued);
    always @(posedge osc) begin
        if (ttl != 0) ttl <= ttl - 1'b1;
        else external_keys <= 0;
        if (character) ascii <= {~ascii[7],code};
        if ((run_mode == 2 && retire) || (run_mode == 3 && swap)) run_mode <= 1;
        if (event_ready) begin
            case (op)
                1: begin external_keys <= command[7:0]; ttl <= 24'd8100000; end
                2: run_mode <= command[2] ? {1'b0,!command[0]} : command[1:0];
                3: ascii <= {~ascii[7],command[6:0]};
                4: begin inspect <= command[11:0]; view <= 2; end
                5: view <= command[1:0];
            endcase
            if(op==4 || op==5) view_input <= command==16'h5004;
        end
        if (loading) run_mode <= 0;
        if (boot || loading) begin
            external_keys <= 0;
            ascii <= 0;
            ttl <= 0;
        end
    end
    wire [15:0] controls = serial_keys | {8'd0,external_keys | {1'b0, |buttons,4'd0,buttons}};
    wire [13:0] upload_addr;
    wire [15:0] upload_data, readback, disk_input;
`ifdef GENESIS_AUDIO
    assign loading=0;
    assign upload=0;
    assign upload_addr=0;
    assign upload_data=0;
    assign disk_mode=0;
    assign waiting=0;
    assign disk_input=0;
`else
    workshop station(osc,boot,event_ready,command,response_id,response_check,response,
        wide_view,loading,upload,upload_addr,upload_data,readback,
        retire,send,ir,a,halted,disk_mode,waiting,disk_input);
`endif
    computer system_bus(osc,boot || loading,running && !waiting,controls,
        disk_mode ? disk_input : {point_hi,ascii},
        page,request,list_write,list_addr,list_data,objects,style,inspect,inspected,
        pc,a,x,ir,sp,rp,phase,halted,retire,present,swap,audio_write,sound,ticks,keys,
        frame_hash,frame_cost,port_out,excess,clearing,
        loading,upload,upload_addr,upload_data,readback,send);
    assign led = ~{halted | overrun | excess,locked,ticks[5],keys[2:0]};
    reg [15:0] f1,f2,d1,d2;
    reg [3:0] delay=0;
    reg [15:0] executed=0;
    reg [7:0] audio_event=0;
    wire [15:0] flags = {halted,excess,overrun,!running,phase,rp,sp};
    always @(posedge osc) begin
        f1 <= refresh;
        f2 <= f1;
        d1 <= picture;
        d2 <= d1;
        if (boot || loading) begin
            executed <= 0;
            audio_event <= 0;
        end else begin
            if (retire) executed <= executed + 1'b1;
            if (audio_write) audio_event <= audio_event + 1'b1;
        end
        delay <= {delay[2:0],event_ready};
        if (delay[3] && view_input)
            snapshot <= {16'h534c,16'h4701,reports,dropped,keys,point_hi,ascii,11'd0,queued};
        else if (delay[3]) case (view)
            0: snapshot <= {ticks,flags,executed,ir,x,a,2'b0,pc};
            1: snapshot <= {ticks,frame_cost,frame_hash,d2,f2,objects,keys[7:0],flags};
            2: snapshot <= {ticks,flags,keys,port_out,sound,4'b0,inspect,inspected};
            3: snapshot <= {ticks,flags,port_out,audio_event,sound[7:0],keys,controls,
                            audio2,clearing,locked,present,request};
        endcase
    end
endmodule

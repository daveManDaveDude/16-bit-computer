module dock_system(
    input osc,boot,clk,reset, input [1:0] buttons, input rx, output tx, output [5:0] led,
    input [15:0] command, input strobe, output reg [111:0] view,
    output flash_cs,flash_clk,flash_mosi,input flash_miso,
    output [10:0] col, output [9:0] row, output [23:0] rgb, output active,ho,vo,
    output quiet,sample_valid, output [15:0] pcm, input [11:0] meter,
    output O_sdram_clk, O_sdram_cke, O_sdram_cs_n,
    output O_sdram_ras_n, O_sdram_cas_n, O_sdram_wen_n,
    output [10:0] O_sdram_addr, output [1:0] O_sdram_ba,
    output [3:0] O_sdram_dqm, inout [31:0] IO_sdram_dq
);
    wire de,hs,vs,blank,frame;
    raster timing(clk,reset,col,row,de,hs,vs,blank);
    wire [13:0] pc;
    wire [15:0] a,x,ir,keys,ticks,port_out,cost;
    wire [4:0] sp,rp;
    wire [5:0] options,defaults;
    wire [1:0] phase,mode,pass;
    wire [3:0] state,save_status;
    wire retire,present,swap,fire,restart,ready,terminal,excess,failed;
    reg [11:0] inspect=0;
    wire [15:0] inspected;

    wire slot,reading,playing,leaving,damaged,artwork,exit_game;
    wire [7:0] received,character,high;
    wire valid,cancel;
    wire [10:0] mx;
    wire [9:0] my;
    wire [15:0] serial_keys,good,bad;
    wire [6:0] depth;
    wire [15:0] pad_keys,mouse,pad_good,pad_bad;
    wire [7:0] warp,action;
    wire game_swap;
    // Repeat the current input protocol identifier at 60 Hz. The other
    // end can attach at any time and never has to request a mode switch.
    wire [7:0] kind=playing ? 8'hd6 : slot ? 8'hc4 : 8'hbe;
    uart serial(osc,rx,tx,received,valid,kind,frame,);
    beacon_io input_port(osc,boot || slot,valid,received,swap,restart,mode,terminal,
         mx,my,serial_keys,character,high,cancel,good,bad,depth);
    wire [15:0] controls=serial_keys | (mode[1] ? {9'd0,|buttons,4'd0,buttons} : 16'd0);
    d16_pad pad(osc,!playing,valid,received,game_swap,pad_keys,mouse,warp,action,pad_good,pad_bad);
    wire [15:0] game_keys=pad_keys|{8'd0,buttons,6'd0};
    // A full second on both keys also requests the normal G16 HALT.
    // This route needs no USB and cannot discard the suspended editor.
    reg [5:0] chord=0;
    always @(posedge osc)begin
        if(!playing || !(&buttons))chord<=0;
        else if(frame && !(&chord))chord<=chord+1'b1;
    end
    wire [7:0] game_command=(&chord) ? 8'd5 : action;

    // Fixed priorities at transaction boundaries. A new owner can issue
    // only after the previous owner's completion edge. The display does
    // not have to wait for a file save or for the cartridge to load.
    localparam SCAN=0, SOUND=1, ROW=2, CHECK=3, DISC=4, CPU=5, PUT=6, LOAD=7, PEEK=8;
    wire [20:0] test_addr,first,host_addr,sky_addr,core_addr,beam_addr,voice_addr,
                image_addr,put_addr,row_addr;
    wire [21:0] cpu_addr;
    wire [31:0] expected,observed,test_data,host_data,q,core_data,image_data;
    wire [15:0] cpu_data,calendar,brush;
    wire [3:0] mask,sea,core_lanes,put_lanes;
    wire clear_scratch,clear_heap,mounted,save,late,host_req,host_wr,sky_req,cpu_req,cpu_wr;
    wire core_req,beam_req,voice_req,image_req,image_wr,row_req,blitting;
    wire connected,disc_idle;
    wire [5:0] progress;
    wire ram_ready,done;
    reg [3:0] owner;
    reg online=0;
    reg peek=0;
    reg [15:0] probe_cmd;
    reg [31:0] peek_data;
    wire [20:0] peek_addr=probe_cmd[15] ? {6'd2,probe_cmd[14:0]} : {8'h0c,probe_cmd[12:0]};
    wire [3:0] client=voice_req ? SOUND : (playing ? beam_req : sky_req) ? SCAN :
                      playing ? CPU : row_req ? ROW : pass!=3 ? CHECK :
                      host_req ? DISC : image_req ? LOAD : blitting ? PUT : peek ? PEEK : CPU;
    wire pending=client!=CPU || (playing ? core_req : cpu_req);
    always @(posedge osc)begin
        if(boot)online<=0;
        else if(pass==3)online<=1;
        if(pending && ram_ready)owner<=client;
        if(strobe && command!=0)begin
            probe_cmd<=command;
            if((command[15] || command[15:13]==1) && !slot && ready)peek<=1;
        end
        if(boot || (done && owner==PEEK))begin
            peek<=0;
            peek_data<=q;
        end
    end
    // During D16, redirect its first MiB and its sprite pages. Preserve
    // the entire editor, undo / redo journal, files and built program.
    function [20:0] translate;
        input [20:0] ptr;
        begin
            if(ptr[20:18]==0)translate={3'd6,ptr[17:0]};
            else if(ptr[20:16]==5'h14)translate={5'h1d,ptr[15:0]};
            else translate=ptr;
        end
    endfunction
    wire [20:0] addr=client==SOUND ? translate(voice_addr) :
                     client==SCAN ? (playing ? beam_addr : sky_addr) :
                     client==CHECK ? test_addr : client==DISC ? host_addr :
                     client==LOAD ? (image_wr ? translate(image_addr) : image_addr) :
                     client==PUT ? put_addr : client==ROW ? row_addr :
                     client==PEEK ? peek_addr : playing ? translate(core_addr) : cpu_addr[21:1];
    // D16 can write its dynamic banks and its two frame stores only.
    wire writable=core_addr[20:16]==5'h05 || core_addr[20:15]==6'h3e;
    wire [3:0] lanes=client==CHECK ? mask : client==DISC ? {4{host_wr}} :
                     client==LOAD ? {4{image_wr}} : client==PUT ? put_lanes :
                     client!=CPU ? 0 : playing ? (writable ? core_lanes : 0) :
                     !cpu_wr ? 0 : cpu_addr[0] ? 12 : 3;
    wire [31:0] write_data=client==CHECK ? test_data : client==DISC ? host_data :
                   client==LOAD ? image_data : client==PUT ? {2{brush}} : playing ? core_data : {2{cpu_data}};
    d16_memory main_ram(osc,boot,pending,ram_ready,addr,lanes,write_data,done,q,
        O_sdram_clk,O_sdram_cke,O_sdram_cs_n,O_sdram_ras_n,O_sdram_cas_n,O_sdram_wen_n,
        O_sdram_addr,O_sdram_ba,O_sdram_dqm,IO_sdram_dq);
    memcheck check(osc,boot,clear_scratch,clear_heap,pass,test_addr,mask,test_data,done && owner==CHECK,
                   q,failed,first,observed,expected);

    wire disc_cs,disc_clk,disc_mosi,cart_cs,cart_clk,cart_mosi;
    wire [639:0] volume_view;
    local_disc volume(disc_cs,disc_clk,disc_mosi,flash_miso,
        osc,boot,ready,1'b0,16'd0,16'd0,16'd0,512'd0,pass,failed,
        mode,options,save,a[3:0],volume_view,mounted,defaults,calendar,save_status,connected,progress,
        host_req,host_addr,host_wr,host_data,done && owner==DISC,q,slot,disc_idle);
    wire refill;
    wire [12:0] refill_at;
    wire [10:0] amount;
    wire invalidate=clear_scratch || clear_heap || (cpu_req && cpu_wr && |cpu_addr[21:19]);
    dock_loader loader(osc,boot,mounted,disc_idle,slot,exit_game,invalidate,cart_cs,cart_clk,cart_mosi,
        flash_miso,reading,image_req,image_addr,image_wr,image_data,done && owner==LOAD,
        playing,leaving,damaged,artwork,refill,refill_at,amount);
    // Both SPI engines park CS high and SCK low. Combine the registered
    // pins directly so no multi-bit state decode can glitch the serial clock.
    assign flash_cs=cart_cs && disc_cs;
    assign flash_clk=cart_clk || disc_clk;
    assign flash_mosi=cart_cs ? disc_mosi : cart_mosi;

    wire page,request,list_write,guest_frame,overrun,cfg,emit,overflow;
    wire [8:0] list_addr;
    wire [31:0] list_data;
    wire [7:0] objects;
    wire [1:0] style;
    wire [15:0] picture,refresh;
    wire [23:0] game_rgb,desk_rgb,cart_rgb;
    wire game_reset,game_enable,game_present,game_put,game_send,game_fire,load_rom,clear_local;
    wire [15:0] game_ticks,game_aux,code_word;
    wire [13:0] rom_at;
    wire [11:0] clear_at;
    dock_bus bus(osc,boot,pass,failed,clear_scratch,clear_heap,
        cpu_req,cpu_addr,cpu_wr,cpu_data,done && owner==CPU && !playing,cpu_addr[0] ? q[31:16] : q[15:0],
        controls,character,high,mx,my,cancel,terminal,mode,ready,restart,
        mounted && artwork,defaults,save_status,save,calendar,connected,progress,cfg,emit,blitting,
        list_write,list_addr,list_data,page,request,guest_frame,objects,style,
        inspect,inspected,pc,a,x,ir,sp,rp,phase,retire,present,swap,fire,
        keys,ticks,port_out,cost,excess,state,slot,playing,leaving,damaged,exit_game,
        game_reset,game_enable,game_swap,game_keys,game_ticks,game_aux,
        game_present,game_put,game_send,game_fire,load_rom,rom_at,code_word,clear_local,clear_at);

    wire [7:0] flash,pal_index;
    wire game_page,showing,pal_write,beam_late,row_late;
    wire [14:0] art_addr,icon_addr;
    wire [3:0] texel,icon,game_state;
    wire [31:0] signature;
    wire [23:0] elapsed;
    dock_ports cartridge(osc,!playing,frame,mouse,warp,game_command,game_page,game_swap,game_ticks,showing,
        flash,pal_write,pal_index,core_req,core_addr,core_lanes,core_data,done && owner==CPU && playing,q,
        a,ir,phase,game_present,game_put,game_send,game_reset,game_enable,game_aux,
        load_rom,rom_at,code_word,clear_local,clear_at,
        clk,refill,refill_at,art_addr,icon_addr,texel,icon,signature,game_state,elapsed);

    wire [6:0] sky_col,store_col;
    wire [7:0] read_col;
    wire [15:0] descriptor;
    reg [1:0] req=0,cart_sync=0,loading=0;
    reg game=0,visible=0,pixels=0;
    reg [10:0] amount_a,amount_b,bar;
    always @(posedge clk) begin
        req<={req[0],request};
        cart_sync<={cart_sync[0],playing};
        loading<={loading[0],reading};
        amount_a<=amount;
        amount_b<=amount_a;
        if(reset)begin
            game<=0;
            visible<=0;
            pixels<=0;
            bar<=0;
        end else if(blank)begin
            pixels<=cart_sync[1];
            bar<=loading[1] ? amount_b : 0;
            if(cart_sync[1])visible<=0;
            else if(req[1]!=page)begin
                game<=guest_frame;
                visible<=1;
            end
        end
    end
    wire beam_ack=done && owner==SCAN && playing;
    wire sea_ack=done && owner==SCAN && !playing;
    wire row_ack=done && owner==ROW;
    dock_scan scan(osc,!playing,clk,reset,col,row,de,hs,vs,showing,game_page,game_swap,flash,
        pal_write,pal_index,beam_req,beam_addr,beam_ack,q,cart_rgb,frame,beam_late,
        playing,pixels,sea_ack,sky_col,sea,row_ack,store_col,read_col,descriptor);
    // The Vesper sprite line builder and Beacon text pipeline share the
    // palette and tile ports with D16. Park them on a blank coordinate
    // while the cartridge owns those memories. Sync still runs continuously.
    wire [10:0] bg_x=pixels ? 11'd1280 : col;
    wire [9:0] bg_y=pixels ? 10'd720 : row;
    wire [3:0] bg_sea=pixels ? 4'd0 : sea;
    dock_sea scene(clk,reset,bg_x,bg_y,game,osc,online && !playing,sky_req,sky_addr,sea_ack,sky_col,late);
    dock_desktop desk(osc,boot,!request,cfg,emit,a,blitting,overflow,options,
        clk,reset,blank,page,bg_x,bg_y,bg_sea,mounted,mx,my,desk_rgb,icon_addr,pixels ? 4'd0 : icon,
        put_addr,put_lanes,brush,done && owner==PUT,row_req,row_addr,row_ack,store_col,read_col,
        pixels ? 16'd0 : descriptor,playing || !online,row_late);
    display vdp(osc,list_write,list_addr,list_data,request,objects,style,
        clk,reset,bg_x,bg_y,de,hs,vs,blank,page,overrun,game_rgb,active,ho,vo,picture,refresh,bg_sea,art_addr,texel);
    // Keep the loading bar comparisons off the TMDS colour path.
    // Its coordinates refer to pixels one clock before the output mux.
    reg progress_bar=0,filled=0;
    always @(posedge clk)begin
        progress_bar<=bar!=0 && row>=390 && row<398 && col>=451 && col<835;
        filled<=col<451+bar[10:2];
    end
    // For link diagnosis only, 5C01 temporarily substitutes a steady blue
    // field. All G16, raster, memory and audio activity continues undisturbed.
    reg test_field=0;
    reg [1:0] test_sync=0;
    reg test_image=0;
    always @(posedge osc) begin
        if(!playing)test_field<=0;
        else if(strobe && command[15:1]==15'h2e00)test_field<=command[0];
    end
    always @(posedge clk)begin
        test_sync<={test_sync[0],test_field};
        if(blank)test_image<=test_sync[1];
    end
    assign rgb=pixels ? (test_image ? 24'h275cc4 : cart_rgb) : !visible ? 24'h19223b : game ? game_rgb :
        progress_bar ? (filled ? 24'h275cc4 : 24'h96caff) : desk_rgb;

    // Keep Vesper's eight-voice stereo synth in the pixel domain. Send
    // D16 PCM across its existing event bridge, tagged in unused bit 0.
    assign quiet=playing ? game_reset : restart;
    wire sound_trigger=playing ? game_fire : fire && !options[3] && a>=1 && a<=8;
    wire mix_valid;
    wire [15:0] sample_word;
    d16_pcm mixer(osc,!playing,game_fire,a,voice_req,voice_addr,done && owner==SOUND,q,mix_valid,sample_word);
    assign sample_valid=playing ? mix_valid : sound_trigger || leaving;
    assign pcm=playing ? {sample_word[15:1],1'b1} : leaving ? 16'd0 : {11'd0,a[3:0],1'b0};

    reg [31:0] digest=0,field=0,d1,d2;
    always @(posedge clk)begin
        if(blank)begin field<=digest;digest<=0;end
        else if(active)digest<={digest[30:0],1'b0}^
            (digest[31] ? 32'h04c11db7 : 32'd0)^{8'd0,rgb};
    end
    wire trouble=failed || excess || overflow || overrun || late || beam_late || row_late;
    wire [15:0] flags={failed,excess || overflow,overrun || late || row_late || beam_late,1'b0,phase,rp,sp};
    wire [15:0] count=playing ? game_ticks : ticks;
    assign led=~{trouble || damaged,mounted,count[5],playing,slot,ready};
    reg [4:0] delay=0;
    reg [11:0] m1,m2;
    reg [15:0] events;
    always @(posedge osc)begin
        d1<=field;d2<=d1;
        m1<=meter;m2<=m1;
        if(quiet)events<=0;
        else if(sound_trigger)events<=events+1'b1;
        if(strobe && command[15:12]==4)inspect<=command[11:0];
        delay<={delay[3:0],strobe && command!=0};
        if(delay[4])casez(probe_cmd)
            16'h4???:view<={count,flags,48'd0,4'd0,inspect,inspected};
            16'h5000:view<={count,flags,16'd0,ir,x,a,2'd0,pc};
            16'h5001:view<={count,signature,d2,events,flags};
            16'h5004:view<={16'h534c,16'h4704,playing ? pad_good : good,playing ? pad_bad : bad,
                            5'd0,mx,6'd0,my,kind,1'b0,depth};
            16'h5005:view<={16'h4243,flags,volume_view[607:592],progress,artwork,disc_idle,reading,damaged,slot,playing,showing,mounted,ready,failed,
                            options,mode,pass,save_status,game_state,state,amount,3'd0,m2};
            16'h5006:view<={16'h4243,volume_view[623:592],volume_view[591:576],events,elapsed,kind};
            default:view<=0;
        endcase
        if(done && owner==PEEK)view<={16'h44a1,48'd0,probe_cmd,q};
    end
endmodule

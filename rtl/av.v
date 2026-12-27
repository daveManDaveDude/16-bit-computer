// Optional unencrypted HDMI transport for Genesis at 720p60. All logic
// runs on the pixel clock. See docs/audio.md for the timing and references.

// Two 32-character packets per line. Shift the header LSB first, then
// emit the residue. Body lanes take two consecutive bits per clock.
module av_packets(input clk, input [10:0] h, input [9:0] v, input [5:0] line_id,
                  input pcm, info,
                  input ready, input signed [15:0] left, right, input reset,
                  output header_bit, output [3:0] even_bits, odd_bits);
    reg [7:0] channel_index;
    reg [55:0] s0,s1;
    reg full,second,b0,b1;
    // Consumer PCM, no copyright assertion, channels one and two,
    // 48 kHz and 16 significant bits. User and validity bits stay low.
    wire common_c = channel_index==2 || channel_index==25 || channel_index==33;
    wire cl = common_c || channel_index==20;
    wire cr = common_c || channel_index==21;
    wire [55:0] audio = {(^right)^cr,cr,2'd0,(^left)^cl,cl,2'd0,
                         right,8'd0,left,8'd0};
    always @(posedge clk) begin
        if(reset) begin
            channel_index <= 0;
            full <= 0;
            second <= 0;
            b0 <= 0;
            b1 <= 0;
            s0 <= 0;
            s1 <= 0;
        end else if(ready) begin
            if(!full) begin
                s0 <= audio;
                b0 <= channel_index==0;
                full <= 1;
            end else begin
                s1 <= audio;
                b1 <= channel_index==0;
                second <= 1;
            end
            channel_index <= channel_index==191 ? 0 : channel_index+1'b1;
        end else if(h==1439) begin
            full <= 0;
            second <= 0;
            b1 <= 0;
            s1 <= 0;
        end
    end

    // ACR N=6144, CTS=74250 every 45 lines. Each video frame starts
    // 30 lines farther around the counter. Slot 2 never collides with
    // either InfoFrame on scan lines 720 and 721 (reset begins at 720).
    localparam [55:0] ACR=56'h00_18_00_0a_22_01_00;
    localparam [55:0] AVI=56'h00_00_04_08_28_12_29; // full RGB, 16:9, VIC 4
    localparam [55:0] AIF=56'h00_00_00_00_00_01_70; // two channels
    reg [23:0] hdr;
    reg [55:0] body0,body1,body2,body3;
    reg [7:0] check_h,check0,check1,check2,check3;
    function [7:0] parity;
        input [7:0] state;
        input d;
        begin
            parity=(state>>1) ^ ((state[0]^d) ? 8'h83 : 8'h00);
        end
    endfunction
    function [7:0] pair;
        input [7:0] state;
        input [1:0] data;
        begin
            pair=parity(parity(state,data[0]),data[1]);
        end
    endfunction
    wire header_ecc = h[4:0]>=24;
    wire data_ecc = h[4:0]>=28;
    assign header_bit = header_ecc ? check_h[0] : hdr[0];
    assign even_bits = data_ecc ? {check3[0],check2[0],check1[0],check0[0]} :
                                 {body3[0],body2[0],body1[0],body0[0]};
    assign odd_bits = data_ecc ? {check3[1],check2[1],check1[1],check0[1]} :
                                {body3[1],body2[1],body1[1],body0[1]};
    always @(posedge clk) begin
        if(h==1439 || h==1471) begin
            check_h<=0;check0<=0;check1<=0;check2<=0;check3<=0;
            // The unused second packet is explicitly a Null packet.
            hdr<=0;
            body0<=0;body1<=0;body2<=0;body3<=0;
            if(h==1439 && !pcm && info && v==720) begin
                hdr<=24'h0d0282;
                body0<=AVI;
            end else if(h==1439 && full && pcm) begin
                hdr <= {2'b00,b1,b0,4'b0000,6'b000000,second,1'b1,8'h02};
                body0 <= s0;
                body1 <= s1;
            end else if(h==1471 && pcm) begin
                if(line_id==2) begin
                    hdr<=24'h000001;
                    body0<=ACR;body1<=ACR;body2<=ACR;body3<=ACR;
                end else if(info && v==720) begin
                    hdr<=24'h0d0282;
                    body0<=AVI;
                end else if(info && v==721) begin
                    hdr<=24'h0a0184;
                    body0<=AIF;
                end
            end
        end else if(h>=1440 && h<1504) begin
            hdr<=hdr>>1;
            body0<=body0>>2;body1<=body1>>2;body2<=body2>>2;body3<=body3>>2;
            check_h<=header_ecc ? check_h>>1 : parity(check_h,hdr[0]);
            check0<=data_ecc ? check0>>2 : pair(check0,body0[1:0]);
            check1<=data_ecc ? check1>>2 : pair(check1,body1[1:0]);
            check2<=data_ecc ? check2>>2 : pair(check2,body2[1:0]);
            check3<=data_ecc ? check3>>2 : pair(check3,body3[1:0]);
        end
    end
endmodule

// Inputs h, v and sync here have the same phase as the 24-bit pixel.
module av_stream(input clk, input reset, input [10:0] h, input [9:0] v,
                 input [23:0] rgb, input de, input hs, input raster_vs,
                 input [7:0] mode, input [7:0] elapsed,
                 input quiet, input trigger, input [15:0] command,
                 output reg [29:0] symbols, output [11:0] meter);
    reg [5:0] line_id;
    wire extra = line_id==0 || line_id==15 || line_id==30;
    // 45,000 lines/s * 16 samples per 15 lines = 48,000 Hz. Each line
    // carries one or two samples. Synthesis precedes the blank interval.
    wire sample = h==320 || (extra && h==920);
    wire ready;
    wire signed [15:0] left,right;
    // Brief launch and blaster effects on request during a display test.
    // They exercise the normal mixer without pressing keys or changing the ROM.
    wire demo = mode[6] && h==16 && v==720 &&
                (elapsed==0 || elapsed==28 || elapsed==40);
    effects sound(clk,reset,(trigger || demo) && !quiet,
                  demo ? (elapsed==0 ? 16'd5 : 16'd1) : command,sample,ready,left,right);
    wire signed [15:0] out_l = quiet ? 16'sd0 : left;
    wire signed [15:0] out_r = quiet ? 16'sd0 : right;
    wire bit_h;
    wire [3:0] even_bits,odd_bits;
    // The early slot ends before the positive edge of HSYNC. Both
    // locations start on a 32-character boundary.
    wire [10:0] slot = mode[3] ? h+11'd128 : h;
    wire hdmi = |mode[1:0];
    wire pcm = mode[1] && !mode[5];
    wire info = !mode[4];
    wire vs = mode[2] ? (h>=1390 ? v>=724 && v<729 : raster_vs) : raster_vs;
    av_packets packets(clk,slot,v,line_id,pcm,info,ready,out_l,out_r,reset,bit_h,even_bits,odd_bits);
    reg [7:0] samples;
    reg [2:0] level;
    wire [15:0] magnitude = out_l[15] ? ~out_l : out_l;
    assign meter = {pcm,level,samples};
    always @(posedge clk) begin
        if(reset) begin
            line_id <= 0;
            level <= 0;
            samples <= 0;
        end else begin
            if(h==1649) line_id <= line_id==44 ? 0 : line_id+1'b1;
            if(ready) begin
                samples <= samples+1'b1;
                if(|magnitude[14:9]) level <= 7;
                else if(samples==0 && level!=0) level <= level-1'b1;
            end
        end
    end

    function [9:0] terc;
        input [3:0] d;
        begin
            case(d)
                0: terc=10'h29c; 1: terc=10'h263; 2: terc=10'h2e4; 3: terc=10'h2e2;
                4: terc=10'h171; 5: terc=10'h11e; 6: terc=10'h18e; 7: terc=10'h13c;
                8: terc=10'h2cc; 9: terc=10'h139;10: terc=10'h19c;11: terc=10'h2c6;
               12: terc=10'h28e;13: terc=10'h271;14: terc=10'h163;15: terc=10'h2c3;
            endcase
        end
    endfunction
    wire next_video = hdmi && (v<719 || v==749);
    wire video_pre = h>=1640 && h<1648 && next_video;
    wire video_guard = h>=1648 && next_video;
    wire island = hdmi && !mode[5] && (pcm || v==720);
    wire two = pcm && (mode[0] || line_id==2 || (info && (v==720 || v==721)));
    wire [10:0] tail = two ? 11'd1504 : 11'd1472;
    wire data_pre = island && slot>=1430 && slot<1438;
    wire data_guard = island && ((slot>=1438 && slot<1440) || (slot>=tail && slot<tail+2));
    wire data_body = island && slot>=1440 && slot<tail;
    // D3 on channel 0 delimits the whole island. Only the first
    // character after the leading guard is zero, including across
    // the packet boundary at 1472 (HDMI Figure 5-3).
    wire continuation = slot!=1440;
    wire [29:0] main;
    tmds blue(clk,rgb[7:0],de,{vs,hs},main[9:0]);
    tmds green(clk,rgb[15:8],de,{1'b0,video_pre||data_pre},main[19:10]);
    tmds red(clk,rgb[23:16],de,{1'b0,data_pre},main[29:20]);

    // Match the three existing TMDS encoder stages, then register the
    // final selection before the high-speed serializers.
    reg [29:0] aux0,aux1,aux2;
    reg [2:0] use_aux;
    always @(posedge clk) begin
        if(video_guard) aux0 <= {10'h2cc,10'h133,10'h2cc};
        else if(data_guard) aux0 <= {10'h133,10'h133,terc({2'b11,vs,hs})};
        else aux0 <= {terc(odd_bits),terc(even_bits),terc({continuation,bit_h,vs,hs})};
        aux1 <= aux0;
        aux2 <= aux1;
        use_aux <= {use_aux[1:0],video_guard || data_guard || data_body};
        symbols <= use_aux[2] ? aux2 : main;
    end
endmodule

// Vesper delays picture and sync by four clocks. Delay the independent
// raster coordinates by the same amount for the HDMI blanking scheduler.
module av_link #(parameter [7:0] START_MODE=0)(
               input clk, input reset, input [10:0] x, input [9:0] y,
               input [23:0] rgb, input de, input hs, input vs,
               input osc, input clear, input fire, input [15:0] data,
               input strobe, input [15:0] control,
               output [29:0] symbols, output [11:0] meter);
    wire trigger,quiet;
    wire [15:0] command;
    effects_bridge bridge(osc,clear,fire,data,clk,reset,trigger,command,quiet);
    reg [20:0] pos0,pos1,pos2,pos3;
    reg [3:0] delayed_reset=15;
    always @(posedge clk) begin
        pos0 <= {y,x};
        pos1 <= pos0;
        pos2 <= pos1;
        pos3 <= pos2;
        delayed_reset <= {delayed_reset[2:0],reset};
    end
    wire [7:0] mode,elapsed;
    wire [11:0] activity;
    wire restart = reset || delayed_reset[3];
    av_control #(.START_MODE(START_MODE)) settings(clk,restart,pos3[10:0],pos3[20:11],osc,strobe,control,
                        symbols,activity,mode,elapsed,meter);
    av_stream encoder(clk,restart,pos3[10:0],pos3[20:11],
                      rgb,de,hs,vs,mode,elapsed,quiet,trigger,command,symbols,activity);
endmodule

// Switch at the start of vertical blank. Short requests expire after
// 45 seconds even if the PC disconnects. JTAG writes are milliseconds
// apart. Cross a held word and a toggle between the two clock domains.
module av_control #(parameter [7:0] START_MODE=0, parameter [11:0] TRIAL=2700)(
    input clk, input reset, input [10:0] h, input [9:0] v,
    input osc, input strobe, input [15:0] control,
    input [29:0] symbols, input [11:0] activity,
    output reg [7:0] mode, output reg [7:0] elapsed, output [11:0] meter);
    reg [7:0] request=0,first,second,desired;
    reg epoch=0, pending;
    reg [3:0] sync=0;
    reg [11:0] remaining;
    reg [2:0] page=0;
    always @(posedge osc) begin
        if(strobe && control[15:8]==8'had) begin
            request <= control[7:0];
            epoch <= !epoch;
        end
        if(strobe && control[15:8]==8'hae) page <= control[2:0];
    end
    wire start = h==0 && v==720;
    always @(posedge clk) begin
        first <= request;
        second <= first;
        sync <= {sync[2:0],epoch};
        if(reset) begin
            mode <= START_MODE;
            elapsed <= 0;
            pending <= 0;
            remaining <= 0;
        end else begin
            if(start) begin
                elapsed <= elapsed==149 ? 0 : elapsed+1'b1;
                if(pending) begin
                    mode <= desired;
                    remaining <= desired[7] || desired==0 ? 0 : TRIAL;
                    pending <= 0;
                    elapsed <= 0;
                end else if(remaining!=0) begin
                    remaining <= remaining-1'b1;
                    if(remaining==1) mode <= 0;
                end
            end
            if(sync[3]!=sync[2]) begin
                desired <= second;
                pending <= 1;
            end
        end
    end

    // Fold all 277,500 encoded horizontal blanking characters per
    // frame at the input pins of the serializers. Keep this independent
    // of RGB and of the frame hash generated upstream by Vesper.
    reg [3:0] blank,begin_line,end_frame;
    reg [31:0] hash,complete;
    wire [31:0] feedback = {hash[30:0],1'b0} ^ (hash[31] ? 32'h04c11db7 : 0);
    wire [31:0] fold = (begin_line[3] ? 32'd0 : feedback) ^ {2'b0,symbols};
    always @(posedge clk) begin
        blank <= {blank[2:0],h>=1280};
        begin_line <= {begin_line[2:0],h==1280 && v==720};
        end_frame <= {end_frame[2:0],h==1649 && v==719};
        if(blank[3]) hash <= fold;
        if(end_frame[3]) complete <= fold;
    end
    reg [31:0] final1,final2,stored;
    reg [7:0] mode1,mode2;
    always @(posedge osc) begin
        final1 <= complete;
        final2 <= final1;
        mode1 <= mode;
        mode2 <= mode1;
        if(strobe && control==16'hae01) stored <= final2;
    end
    // AE01 snapshots the digest before reading the four bytes on
    // AE02..05. AE00 restores the normal rolling audio count.
    wire [7:0] diagnostics = page==1 ? mode2 : page==2 ? stored[7:0] :
                             page==3 ? stored[15:8] : page==4 ? stored[23:16] :
                             page==5 ? stored[31:24] : page==6 ? 8'hd6 : 8'h29;
    assign meter = {activity[11:8],page==0 ? activity[7:0] : diagnostics};
endmodule

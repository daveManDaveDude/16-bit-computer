// Optional unencrypted HDMI transport for Genesis at 720p60. All logic
// runs on the pixel clock. See docs/audio.md for the timing and references.

// Two 32-character packets per line. Shift the header LSB first, then
// emit the residue. Body lanes take two consecutive bits per clock.
module av_packets(input clk, input [10:0] h, input [9:0] v, input [5:0] line_id,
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
            if(h==1439 && full) begin
                hdr <= {2'b00,b1,b0,4'b0000,6'b000000,second,1'b1,8'h02};
                body0 <= s0;
                body1 <= s1;
            end else if(h==1471) begin
                if(line_id==2) begin
                    hdr<=24'h000001;
                    body0<=ACR;body1<=ACR;body2<=ACR;body3<=ACR;
                end else if(v==720) begin
                    hdr<=24'h0d0282;
                    body0<=AVI;
                end else if(v==721) begin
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
                 input [23:0] rgb, input de, input hs, input vs,
                 input quiet, input trigger, input [15:0] command,
                 output reg [29:0] symbols, output [11:0] meter);
    reg [5:0] line_id;
    wire extra = line_id==0 || line_id==15 || line_id==30;
    // 45,000 lines/s * 16 samples per 15 lines = 48,000 Hz. Each line
    // carries one or two samples. Synthesis precedes the blank interval.
    wire sample = h==320 || (extra && h==920);
    wire ready;
    wire signed [15:0] left,right;
    effects sound(clk,reset,trigger && !quiet,command,sample,ready,left,right);
    wire signed [15:0] out_l = quiet ? 16'sd0 : left;
    wire signed [15:0] out_r = quiet ? 16'sd0 : right;
    wire bit_h;
    wire [3:0] even_bits,odd_bits;
    av_packets packets(clk,h,v,line_id,ready,out_l,out_r,reset,bit_h,even_bits,odd_bits);
    reg [7:0] samples;
    reg [2:0] level;
    wire [15:0] magnitude = out_l[15] ? ~out_l : out_l;
    assign meter = {1'b1,level,samples};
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
    wire next_video = v<719 || v==749;
    wire video_pre = h>=1640 && h<1648 && next_video;
    wire video_guard = h>=1648 && next_video;
    wire data_pre = h>=1430 && h<1438;
    wire data_guard = (h>=1438 && h<1440) || (h>=1504 && h<1506);
    wire data_body = h>=1440 && h<1504;
    // D3 on channel 0 delimits the whole island. Only the first
    // character after the leading guard is zero, including across
    // the packet boundary at 1472 (HDMI Figure 5-3).
    wire continuation = h!=1440;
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
module av_link(input clk, input reset, input [10:0] x, input [9:0] y,
               input [23:0] rgb, input de, input hs, input vs,
               input osc, input clear, input fire, input [15:0] data,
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
    av_stream encoder(clk,reset || delayed_reset[3],pos3[10:0],pos3[20:11],
                      rgb,de,hs,vs,quiet,trigger,command,symbols,meter);
endmodule

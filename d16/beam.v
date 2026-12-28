// HDMI fetcher. Each SDRAM word stores four successive Y values at one X.
// During sixteen 720p scanlines, fill the other 320-word buffer. The reader
// in the pixel domain only accesses a completed buffer.
module d16_beam(
    input osc, clear, input clk, reset, input [10:0] x, input [9:0] y,
    input de,hs,vs, input online,page,swap, input [7:0] flash,
    input pal_write, input [7:0] pal_index,
    output req, output [20:0] address, input ack, input [31:0] q,
    output reg [23:0] rgb, output active,ho,vo,blank, output reg late
);
    reg [5:0] next_row;
    reg event_row=0,event_blank=0;
    always @(posedge clk)begin
        if(!reset && x==0)begin
            if(y==720)event_blank<=!event_blank;
            if((y<704 && y[3:0]==0) || y==730)begin
                event_row<=!event_row;
                next_row<=y==730 ? 0 : y[9:4]+1'b1;
            end
        end
    end
    reg [3:0] fetch=0,sync=0;
    reg [5:0] band;
    reg [8:0] col;
    reg filling;
    always @(posedge osc)begin
        fetch<={fetch[2:0],event_row};
        sync<={sync[2:0],event_blank};
        if(clear)begin
            filling<=0;
            late<=0;
        end else if(online && fetch[3]!=fetch[2])begin
            band<=next_row;
            col<=0;
            filling<=1;
            if(filling)late<=1;
        end else if(ack)begin
            col<=col+1'b1;
            if(col==319)filling<=0;
        end
    end
    assign blank=sync[3]!=sync[2];
    assign req=filling;
    wire [13:0] offset=(band<<8)+(band<<6)+col;
    assign address={6'h3e,page,offset};

    reg [31:0] strip[0:1023];
    reg [23:0] colors[0:255],pens[0:255];
    reg [7:0] fade;
    reg [8:0] entry;
    reg [23:0] src;
    reg [7:0] ea,eb;
    reg write_a,write_b;
    reg [23:0] shaded;
    wire [3:0] amount=|fade[3:0] ? fade[3:0] : fade[7:4];
    function [7:0] mix;
        input [7:0] base;
        input [7:0] target;
        input [3:0] amount;
        reg signed [13:0] delta;
        begin
            delta=($signed({1'b0,target})-$signed({1'b0,base}))*$signed({1'b0,amount});
            mix=base+(delta>>>4);
        end
    endfunction
    always @(posedge osc)begin
        if(ack)strip[{band[0],col}]<=q;
        if(pal_write)colors[pal_index]<=q[23:0];
        if(clear)entry<=256;
        else if(swap)begin
            entry<=0;
            fade<=flash;
        end else if(!entry[8])entry<=entry+1'b1;
        src<=colors[entry[7:0]];
        ea<=entry[7:0];eb<=ea;
        write_a<=!entry[8];
        write_b<=write_a;
        shaded[23:16]<=mix(src[23:16],255,amount);
        shaded[15:8]<=mix(src[15:8],|fade[3:0] ? 0 : 192,amount);
        shaded[7:0]<=mix(src[7:0],0,amount);
        if(write_b)pens[eb]<=shaded;
    end

    reg [1:0] live=0,pair;
    reg [31:0] group;
    reg [7:0] pen;
    reg [23:0] color;
    reg [3:0] de_pipe=0,h_pipe=0,v_pipe=0;
    always @(posedge clk)begin
        live<={live[0],online};
        de_pipe<={de_pipe[2:0],de};
        h_pipe<={h_pipe[2:0],hs};
        v_pipe<={v_pipe[2:0],vs};
        group<=strip[{y[4],x[10:2]}];
        pair<=y[3:2];
        pen<=group[pair*8+:8];
        color<=pens[pen];
        rgb<=live[1] ? color : 24'h10141c;
    end
    assign active=de_pipe[3];
    assign ho=h_pipe[3];
    assign vo=v_pipe[3];
endmodule

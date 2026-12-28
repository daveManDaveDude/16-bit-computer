// D16 scanout, Beacon wallpaper and desktop cell prefetch. Each has
// exclusive ownership of the line store in its display mode. The raster
// and the HDMI transmitter run continuously through application switches.
module dock_scan(
    input osc, clear, input clk, reset, input [10:0] x, input [9:0] y,
    input de,hs,vs, input online,page,swap, input [7:0] flash,
    input pal_write, input [7:0] pal_index,
    output req, output [20:0] address, input ack, input [31:0] q,
    output reg [23:0] rgb, output blank, output reg late,
    input playing, pixels, input sky_write, input [6:0] sky_col, output reg [3:0] sea,
    input cells_write, input [6:0] dest, input [7:0] column, output [15:0] descriptor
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
    reg [23:0] colors[0:255];
    reg [31:0] pens[0:255];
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
        if(ack || sky_write)strip[sky_write ? {3'd0,sky_col} : {band[0],col}]<=q;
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
        if(cells_write || (write_b && playing))
            pens[cells_write ? {1'b0,dest} : eb]<=cells_write ? q : {8'd0,shaded};
    end

    reg [1:0] live=0,pair;
    reg [31:0] group;
    reg [7:0] pen;
    reg [31:0] colour;
    reg [2:0] sub;
    reg upper;
    assign descriptor=upper ? colour[31:16] : colour[15:0];
    always @(posedge clk)begin
        live<={live[0],online};
        group<=strip[pixels ? {y[4],x[10:2]} : {3'd0,y[2],x[10:5]}];
        pair<=y[3:2];
        sub<=x[4:2];
        sea<=group[sub*4+:4];
        pen<=group[pair*8+:8];
        colour<=pens[pixels ? pen : {1'b0,column[7:1]}];
        upper<=column[0];
        rgb<=live[1] ? colour[23:0] : 24'h10141c;
    end
endmodule

// Trigger the same 40 background reads as Beacon, using dock_scan for storage.
module dock_sea(
    input pixel, reset, input [10:0] x, input [9:0] y, input game,
    input sys, online, output reg fetch=0, output [20:0] addr,
    input ack, output [6:0] column, output reg late=0
);
    reg epoch=0;
    reg [7:0] row;
    reg source;
    always @(posedge pixel)
        if(!reset && x==0 && ((y[1:0]==0 && y<716) || y==746)) begin
            row <= y==746 ? 0 : y[9:2]+1'b1;
            source <= game;
            epoch <= ~epoch;
        end
    reg [2:0] sync=0;
    reg [20:0] base;
    reg parity;
    reg [5:0] col;
    assign addr=base+col;
    assign column={parity,col};
    always @(posedge sys) begin
        sync<={sync[1:0],epoch};
        if(!online) begin
            fetch<=0;
            late<=0;
        end else if(sync[2]!=sync[1]) begin
            if(fetch) late<=1;
            fetch<=1;
            base<=(source ? 21'h06000 : 21'h08000)+{row,5'd0}+{row,3'd0};
            parity<=row[0];
            col<=0;
        end else if(ack) begin
            if(col==39) fetch<=0;
            col<=col+1'b1;
        end
    end
endmodule

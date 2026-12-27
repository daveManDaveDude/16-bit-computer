// Beam-driven SDRAM fetch. One logical row costs 40 x32 reads during
// the 2,400 oscillator cycles available before the first repeat scan.
// The other half of this line store remains entirely in the pixel domain.
module underlay(
    input pixel, reset, input [10:0] x, input [9:0] y, input game,
    input sys, online, output reg fetch=0, output [20:0] addr,
    input ack, input [31:0] data, output reg [3:0] pen,
    output reg late=0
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
    reg [31:0] stripes[0:127];
    assign addr=base+col;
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
        if(ack) stripes[{parity,col}]<=data;
    end
    reg [31:0] group;
    reg [2:0] sub;
    always @(posedge pixel) begin
        sub<=x[4:2];
        group<=stripes[{y[2],x[10:5]}];
        pen<=group[{sub,2'b0}+:4];
    end
endmodule

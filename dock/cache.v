// Nine true dual-port 2K x 9 blocks. The system port owns line segments
// and the visible list during D16. In Beacon the pixel port reads icons
// and Vesper artwork instead. No clocks are switched in the fabric.
module dock_cache(
    input sys, pixel, advance, desktop,
    input we, input [10:0] wr, vertex, input [63:0] line, output [63:0] seg,
    input append, input [10:0] tail, item, head, output [10:0] from_list,
    input refill, input [12:0] refill_at, input [26:0] restore,
    input [14:0] art_addr, icon_addr, output [3:0] texel, icon
);
    wire [80:0] geometry = {7'b0,item,2'b0,line[62:48],line[46:32],line[30:16],line[15:0]};
    wire [80:0] work, patterns;
    assign seg = {1'b0,work[60:46],1'b0,work[45:31],1'b0,work[30:16],work[15:0]};
    assign from_list = work[73:63];
    // While D16 owns the cache, leave all nine artwork read ports
    // idle. The pixel clock keeps running on the same clock tree.
    reg [1:0] showing=0;
    always @(posedge pixel) showing<={showing[0],desktop};
    genvar n;
    generate for(n=0; n<9; n=n+1)begin : bank
        (* ram_style="block" *) reg [8:0] store[0:2047];
        wire put = n<7 ? we : append;
        wire [10:0] index = refill ? refill_at[10:0] :
                           n<7 ? (we ? wr : vertex) : (append ? tail : head);
        wire [8:0] value = refill ? restore[(n%3)*9+:9] : geometry[n*9+:9];
        wire [10:0] position = n<4 ? art_addr[11:1] : icon_addr[11:1];
        reg [8:0] a,b;
        always @(posedge sys)begin
            if(put || (refill && refill_at[12:11]==n/3)) store[index]<=value;
            else if(advance) a<=store[index];
        end
        always @(posedge pixel) if(showing[1]) b<=store[position];
        assign work[n*9+:9]=a;
        assign patterns[n*9+:9]=b;
    end endgenerate
    reg [3:0] sprite,badge;
    always @(posedge pixel) begin
        sprite<={art_addr[14:12],art_addr[0]};
        badge<={icon_addr[14:12],icon_addr[0]};
    end
    wire [31:0] atlas={patterns[34:27],patterns[25:18],patterns[16:9],patterns[7:0]};
    wire [39:0] icons={patterns[79:72],patterns[70:63],patterns[61:54],patterns[52:45],patterns[43:36]};
    assign texel=sprite[3] ? {3'd0,sprite[0] ? patterns[17] : patterns[8]} : atlas[sprite[2:0]*4+:4];
    assign icon=badge[3] ? icons[32+badge[0]*4+:4] : icons[badge[2:0]*4+:4];
endmodule

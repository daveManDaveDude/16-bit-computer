// Vesper display processor. The CPU writes packed pairs into the back page.
// The pixel clock owns the front page and only flips it at vertical blank.
module display(input sys, input list_write, input [8:0] write_addr, input [31:0] write_data,
               input request, input [7:0] count, input [1:0] mode,
               input clk, input reset, input [10:0] x, input [9:0] y,
               input de, input hs, input vs, input blank_start,
               output reg page=0, output reg overrun=0,
               output [23:0] rgb, output active, output hsync, output vsync,
               output reg [15:0] picture=0, output reg [15:0] refresh=0
`ifdef BEACON
               ,input [3:0] sea
`endif
               );
    reg [31:0] commands[0:511];
    always @(posedge sys)
        if (list_write) commands[write_addr] <= write_data;

    reg request1, request2;
    reg [7:0] items=0;
    reg [1:0] style=0;
    reg [15:0] digest=0;
    always @(posedge clk) begin
        request1 <= request;
        request2 <= request1;
        if (reset) begin
            page <= 0;
            items <= 0;
            refresh <= 0;
            style <= 0;
        end else if (blank_start) begin
            refresh <= refresh + 1'b1;
            picture <= digest;
            if (page != request2) begin
                // count and mode are kept steady on the producer side
                // from the request until the acknowledgement returns.
                page <= request2;
                items <= count;
                style <= mode;
            end
        end
    end

    // Build row n+1 throughout the four physical scans of row n.
    localparam IDLE=0, CLEAR=1, FETCH=2, CHECK=3, DRAW=4;
    reg [2:0] state=IDLE;
    reg [7:0] row;
    reg [8:0] clear_x;
    reg [7:0] slot;
    reg [31:0] cmd;
    wire [7:0] offset = row - cmd[23:16];
    wire rect = cmd[31];
    wire big_pixel = !rect && cmd[30];
    wire glyph = cmd[15];
    wire [6:0] tile = cmd[15:9];
    wire [5:0] side = glyph ? 8 : 16;
    wire [5:0] size = big_pixel ? side << 1 : side;
    wire [5:0] height = rect ? {3'd0,cmd[30:28]} + 1'b1 : size;
    wire [3:0] v0 = big_pixel ? offset[4:1] : offset[3:0];
    wire [3:0] v = cmd[29] ? ~v0 : v0;

    reg [6:0] tex, length;
    reg [3:0] ink, tile_y;
    reg [8:0] xpos;
    reg [6:0] column;
    reg hflip, scale, solid;
    wire [3:0] u0 = scale ? column[4:1] : column[3:0];
    wire [3:0] u = hflip ? ~u0 : u0;
    wire [14:0] tex_addr = tex[6] ? {3'b100,tex[5:0],tile_y[2:0],u[2:0]}
                                    : {1'b0,tex[5:0],tile_y,u};
    wire start = x == 0 && ((y[1:0] == 0 && y < 716) || y == 746);

    always @(posedge clk) begin
        cmd <= commands[{page,slot}];
        if (reset) begin
            state <= IDLE;
            overrun <= 0;
        end else if (start) begin
            row <= y == 746 ? 0 : y[9:2]+1'b1;
            state <= CLEAR;
            clear_x <= 0;
            slot <= 0;
            if (state != IDLE) overrun <= 1;
        end else case (state)
            CLEAR: begin
                clear_x <= clear_x + 1'b1;
                if (clear_x == 319) state <= FETCH;
            end
            FETCH: state <= slot == items ? IDLE : CHECK;
            CHECK: begin
                slot <= slot + 1'b1;
                if (offset < height) begin
                    state <= DRAW;
                    tex <= tile;
                    tile_y <= v;
                    xpos <= cmd[8:0];
                    ink <= cmd[27:24];
                    hflip <= cmd[28];
                    solid <= rect;
                    scale <= big_pixel;
                    length <= rect ? tile : size - 1'b1;
                    column <= 0;
                end else state <= FETCH;
            end
            DRAW: begin
                xpos <= xpos + 1'b1;
                column <= column + 1'b1;
                if (column == length) state <= FETCH;
            end
            default: state <= IDLE;
        endcase
    end

    // A synchronous pattern ROM and one-cycle writeback pipeline. A transparent
    // texel leaves earlier objects intact, so order is also the Z order.
    reg [3:0] atlas[0:20479];
    reg [3:0] texel;
    reg [7:0] line[0:1023];
    initial $readmemh("build/tiles.hex",atlas);
    reg [9:0] target;
    reg [3:0] pen;
    reg box, letter, valid, clear;
    always @(posedge clk) begin
        texel <= atlas[tex_addr];
        target <= {row[0],state == CLEAR ? clear_x : xpos};
        pen <= ink;
        box <= solid;
        letter <= tex[6];
        clear <= state == CLEAR;
        valid <= state == DRAW && xpos < 320;
    end
    wire [7:0] pixel = box || letter ? {4'b0,pen} : {pen,texel};
    wire opaque = (box || texel != 0) && pixel != 0;
    always @(posedge clk) begin
        if (clear || (valid && opaque))
            line[target] <= clear ? 8'd0 : pixel;
    end

    // Scanout. Four parallel stages for sky and sprite layers. RGB565 stored
    // colours expand by bit replication. Track sync and one checksum sample
    // per logical pixel with the same latency as the memories.
    reg [3:0] sky[0:61439];
    reg [15:0] raster_pen[0:1023], sprite_pen[0:255];
    initial begin
        $readmemh("build/sky.hex",sky);
        $readmemh("build/raster.hex",raster_pen);
        $readmemh("build/pens.hex",sprite_pen);
    end
    reg [15:0] sky_addr;
    reg [9:0] line_addr;
    reg [5:0] band1, band2;
    reg [3:0] sky_index;
    reg [7:0] front_index;
    reg [15:0] bg, fg;
    reg foreground;
    reg [15:0] colour;
    reg [3:0] active_d, hs_d, vs_d, sample_d;
    always @(posedge clk) begin
        sky_addr <= {y[9:2],8'b0} + {2'b0,y[9:2],6'b0} + x[10:2];
        line_addr <= {y[2],x[10:2]};
        band1 <= y[9:4];
`ifndef BEACON
        sky_index <= sky[sky_addr];
`endif
        front_index <= line[line_addr];
        band2 <= band1;
`ifdef BEACON
        bg <= raster_pen[{band2,sea}];
`else
        bg <= raster_pen[{band2,sky_index}];
`endif
        fg <= sprite_pen[front_index];
        foreground <= front_index != 0;
        active_d <= {active_d[2:0],de};
        hs_d <= {hs_d[2:0],hs};
        vs_d <= {vs_d[2:0],vs};
        sample_d <= {sample_d[2:0], de && y[1:0]==0 && x[1:0]==0};
    end
    wire [15:0] sky_colour = style[1] ? {bg[4:0],bg[10:5],bg[15:11]} : bg;
    always @(posedge clk) begin
        colour <= foreground ? fg : (style[0] ? (sky_colour>>1)&16'h7bef : sky_colour);
        if (blank_start || reset) digest <= 0;
        else if (sample_d[3]) digest <= {digest[14:0],digest[15]} ^ colour;
    end
    assign active = active_d[3];
    assign hsync = hs_d[3];
    assign vsync = vs_d[3];
    assign rgb = {colour[15:11],colour[15:13],colour[10:5],colour[10:9],
                  colour[4:0],colour[4:2]};
endmodule

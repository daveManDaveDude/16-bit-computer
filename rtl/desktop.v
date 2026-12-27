// Beacon 2. Stream text or fill a rectangle into the unpublished page.
// The last PUT holds the CPU off while the blitter finishes a fill.
module desktop(
    input sys, boot, target_page, command, emit, input [15:0] value,
    output reg busy=0, output reg overflow=0, output reg [5:0] options=0,
    input pixel, reset, blank, page, input [10:0] x, input [9:0] y,
    input [3:0] sea, input mounted, input [10:0] mx, input [9:0] my,
    output reg [23:0] rgb
);
    reg [15:0] cells[0:10239];
    reg [12:0] cursor;
    reg rectangle;
    reg [6:0] width, start_x, remaining;
    reg [5:0] height;
    reg [15:0] brush;
    wire [13:0] dest=cursor+(target_page ? 14'd5120 : 14'd0);
    always @(posedge sys) begin
        if ((busy || (emit && !rectangle)) && cursor<5120)
            cells[dest] <= busy ? brush : value;
        if(boot) begin
            overflow<=0;
            busy<=0;
            rectangle<=0;
            cursor<=0;
            options<=0;
        end else if(busy) begin
            if(cursor>=5120) overflow<=1;
            if(remaining!=0) begin
                remaining<=remaining-1'b1;
                cursor<=cursor+1'b1;
            end else begin
                remaining<=width;
                cursor<={cursor[12:7]+1'b1,start_x};
                height<=height-1'b1;
                if(!height) busy<=0;
            end
        end else if(command) begin
            case(value[15:13])
                4: cursor<=value[12:0];
                5: begin
                    rectangle<=1;
                    width<=value[6:0];
                    height<=value[12:7];
                end
                6: options<=value[5:0];
            endcase
        end else if(emit) begin
            if(rectangle) begin
                start_x<=cursor[6:0];
                remaining<=width;
                brush<=value;
                busy<=1;
                rectangle<=0;
                if(cursor[6:0]+{1'b0,width}>=128) overflow<=1;
            end else begin
                if(cursor>=5120) overflow<=1;
                cursor<=cursor+1'b1;
            end
        end
    end

    // Fetch one descriptor ahead. The right-hand blanking interval primes
    // column zero. No divide or remainder is needed for a 10 x 18 cell.
    reg [6:0] col;
    reg [3:0] u;
    reg [4:0] v;
    reg [5:0] row;
    reg [13:0] line_base;
    reg [15:0] next_cell, tile;
    reg [14:0] icon_addr;
    reg [7:0] v10;
    always @(posedge pixel) begin
        if(reset || x==1280) begin
            col<=0;
            u<=0;
            if(reset || y>=719) begin
                row<=0;
                v<=0;
            end else if(v==17) begin
                row<=row+1'b1;
                v<=0;
            end else v<=v+1'b1;
        end else if(x<1280) begin
            u<=u==9 ? 0 : u+1'b1;
            if(!u) col<=col+1'b1;
        end
        line_base<=(page ? 14'd5120 : 14'd0)+{row,7'd0};
        next_cell<=cells[line_base+col];
        v10<={v,3'b0}+{v,1'b0};
        if(x==1649 || u==9) begin
            tile<=next_cell;
            icon_addr<=next_cell[6:0]*15'd180+v10;
        end
    end

    reg [7:0] font[0:2047];
    reg [3:0] icons[0:18431];
    reg [1:0] arrow[0:511];
    reg [23:0] pens[0:63],coast[0:63];
    initial begin
        $readmemh("build/face.hex",font);
        $readmemh("build/icons.hex",icons);
        $readmemh("build/pointer.hex",arrow);
        $readmemh("build/pens-hd.hex",pens);
        $readmemh("build/coast.hex",coast);
    end

    reg [10:0] mx1,mx2,px;
    reg [9:0] my1,my2,py;
    reg [4:0] set1,set2,style;
    reg [1:0] mounted_d;
    reg paper;
    always @(posedge pixel) begin
        mx1<=mx;mx2<=mx1;my1<=my;my2<=my1;
        set1<=options[4:0];set2<=set1;
        mounted_d<={mounted_d[0],mounted};
        if(blank) begin
            px<=mx2;
            py<=my2;
            style<=set2;
            paper<=mounted_d[1] && !set2[2];
        end
    end
    wire [10:0] sx=style[4] ? (x-px)>>1 : x-px;
    wire [9:0] sy=style[4] ? (y-py)>>1 : y-py;
    // A large letter consists of four independently clipped cells.
    // The spare backgrounds 0,4,8,C select their quadrant. Sharing the
    // glyph ROM keeps the full 128 x 40 window system in both sizes.
    wire large_type=!tile[7] && |tile[6:5] && tile[13:12]==0;
    wire [3:0] gx=large_type ? (tile[14] ? 4'd5 : 4'd0)+u[3:1] : u;
    wire [4:0] gy=large_type ? (tile[15] ? 5'd9 : 5'd0)+v[4:1] : v;
    wire [3:0] sv=gy==0 ? 0 : gy==17 ? 15 : gy-1'b1;
    wire [2:0] su=gx==0 ? 7 : gx==9 ? 0 : 8-gx;
    wire [7:0] enlarged=tile[11:8]==15 ? 8'h3f :
                        tile[11:8]==14 ? 8'h51 : {4'hb,tile[11:8]};
    reg [7:0] bits;
    reg [2:0] bit_index;
    reg [3:0] tex,ink;
    reg inside_arrow,visible,scene,scene2;
    reg [1:0] point,point2,point3;
    reg [15:0] desc;
    reg [5:0] colour;
    reg [23:0] foreground,background;
    always @(posedge pixel) begin
        // A. Parallel ROM lookups
        desc<=large_type ? {enlarged,tile[7:0]} : tile;
        bits<=font[{tile[6:0],sv}];
        tex<=icons[icon_addr+u];
        bit_index<=su;
        visible<=tile[7:5]==0 || (gx>0 && gx<9);
        point<=arrow[{sy[4:0],sx[3:0]}];
        inside_arrow<=px<1280 && py<720 && sx<16 && sy<22;
        // B. Both font and icon transparency resolve to the cell face
        colour[5:4]<=desc[7] && tex!=0 ? 2'd0 : style[1:0];
        colour[3:0]<=desc[7] ? (tex!=0 ? tex : desc[15:12]) :
                      (visible && bits[bit_index] ? desc[11:8] : desc[15:12]);
        scene<=desc[7:0]==0;
        point2<=inside_arrow ? point : 0;
        // C. Two independent banks of true-colour pens
        foreground<=pens[colour];
        background<=coast[{style[1:0],paper ? sea : 4'd3}];
        scene2<=scene;
        point3<=point2;
        // D. Cursor never dirties the window contents
        case(point3)
            1: rgb<=24'h101326;
            2: rgb<=24'hffffff;
            3: rgb<=24'hff853d;
            default: rgb<=scene2 ? background : foreground;
        endcase
    end
endmodule

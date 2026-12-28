// Vertical span painter. First non-transparent writer owns a pixel. A column
// stays on chip until every visible wall, sprite and overlay has visited it.
module d16_draw(
    input clk, reset,
    input init, start, drain,
    input [8:0] x, input page,
    input signed [15:0] px, py, eye, rx, ry,
    input [9:0] angle, input odd,
    input [14:0] distance_q, input signed [5:0] ambient,
    input signed [31:0] first_z, step_z,
    input overlay, sprite, shadow, bright,
    input [22:0] patch_base, input [7:0] y0, y1, height,
    input signed [15:0] patch_top,
    input signed [15:0] f1, c1, f2, c2,
    input [7:0] flat, roof,
    input portal, joint, missing, noupper, nolower,
    input [13:0] mid, upper, lower,
    input signed [15:0] mid_z, upper_z, lower_z,
    input [7:0] mid_height,
    input color_we, input [9:0] color_idx,
    output reg done, output full,
    output req, we, output [20:0] address, output reg [31:0] data,
    input ack, input [31:0] q
);
    localparam IDLE=0, CLEAR=1, RUN=2, PLANE=3, FLAT=4, FETCH=5, PACK=6, WRITE=7;
    reg [2:0] state;
    reg [7:0] y,filled;
    reg signed [31:0] z;
    wire signed [15:0] world=z[31:16];
    wire high=world>=c1;
    wire in_plane=high || world<f1;
    wire up=portal && world>=c2 && !joint;
    wire down=portal && world<f2 && !up;
    wire [7:0] surface=high ? roof : flat;
    wire signed [15:0] patch_v=patch_top-world-1;
    wire signed [15:0] mid_v=mid_z-world-1;
    wire signed [15:0] d=eye-(high ? c1 : f1);
    wire [13:0] wall=up ? upper : down ? lower : mid;
    wire empty=up ? noupper : down ? nolower : missing;
    wire [6:0] wall_v=up ? upper_z-world-1 : down ? lower_z-world-1 : mid_v;
    reg [8:0] old;
    wire skip=old[8] || (!overlay && (sprite ?
        (patch_v<0 || patch_v>=height || (shadow && (odd^x[0]^y[0]))) :
        (!in_plane && portal && !up && !down && (missing || mid_v<0 || mid_v>=mid_height))));
    wire advance=(state==RUN && skip) || (state==FETCH && ack);
    wire [7:0] next_y=start ? (overlay ? y0 : 8'b0) : drain ? 8'b0 :
        (advance || state==PACK) ? y+1'b1 : y;
    wire [7:0] end_y=overlay ? y1 : 8'd148;
    assign full=filled==148;

    // The projection constants are mathematical tables generated with the
    // bitstream. All textures, flats and patch data come from SDRAM.
    reg [16:0] reciprocal[0:255];
    reg [8:0] horizon[0:511];
    initial begin
        $readmemh("build/d16/reciprocal.hex",reciprocal);
        $readmemh("build/d16/horizon.hex",horizon);
    end
    reg [16:0] factor;
    reg [7:0] sky_u;
    wire [6:0] sky_v=y<=10 ? 0 : y>=137 ? 127 : y-10;
    reg [15:0] dh;
    reg [7:0] plane;
    wire [32:0] raw_t=dh*factor;
    wire [14:0] clipped_t=|raw_t[32:22] ? 15'd32767 : raw_t[21:7];
    reg signed [15:0] t;
    wire signed [31:0] wx=($signed(px)<<<13)+rx*t;
    wire signed [31:0] wy=($signed(py)<<<13)+ry*t;
    always @(posedge clk)begin
        factor<=reciprocal[next_y];
        sky_u<=angle-horizon[x];
    end

    function [3:0] shade;
        input signed [5:0] light;
        input [14:0] depth;
        reg signed [8:0] sum;
        begin
            sum=light+$signed({1'b0,depth[14:8]});
            shade=sum<0 ? 0 : sum>15 ? 15 : sum[3:0];
        end
    endfunction

    reg [22:0] ptr;
    reg [3:0] intensity;
    reg masked,black,raw;
    wire [7:0] byte_in=q[ptr[1:0]*8+:8];
    wire [7:0] pen=black || (!masked && &byte_in) ? 0 : byte_in;
    wire hit=state==FETCH && ack && !(masked && &byte_in);
    reg [31:0] colors[0:1023];
    reg [31:0] four;
    reg [7:0] tint,target;
    reg store,bypass;
    wire [7:0] result=bypass ? tint : four[tint[1:0]*8+:8];
    reg [8:0] pixels[0:255];
    always @(posedge clk)begin
        if(color_we) colors[color_idx]<=q;
        four<=colors[{intensity,pen[7:2]}];
        store<=hit;
        tint<=pen;
        target<=y;
        bypass<=raw;
        old<=pixels[next_y];
        if(store || state==CLEAR)
            pixels[store ? target : y]<=store ? {1'b1,result} : 9'b0;
    end
    reg [13:0] location;
    assign req=state==FETCH || state==WRITE;
    assign we=state==WRITE;
    assign address=we ? {6'h3e,page,location} : ptr[22:2];

    always @(posedge clk)begin
        done<=0;
        if(reset)state<=IDLE;
        else case(state)
            IDLE: if(init)begin
                y<=0;
                filled<=0;
                state<=CLEAR;
            end else if(drain)begin
                y<=0;
                location<=x;
                state<=PACK;
            end else if(start)begin
                y<=overlay ? y0 : 0;
                z<=first_z;
                state<=RUN;
            end
            CLEAR:begin
                y<=y+1'b1;
                if(y==179)begin
                    state<=IDLE;
                    done<=1;
                end
            end
            RUN: if(!skip) begin
                state<=FETCH;
                black<=0;
                raw<=overlay;
                masked<=0;
                intensity<=shade(ambient,distance_q);
                if(overlay)begin
                    ptr<=patch_base+y;
                    masked<=1;
                end else if(sprite)begin
                    ptr<=patch_base+patch_v;
                    masked<=1;
                    if(bright)intensity<=0;
                end else if(in_plane)begin
                    if(!surface)begin
                        ptr<={8'h40,sky_u,sky_v};
                        intensity<=0;
                    end else begin
                        dh<=d[15] ? -d : d;
                        plane<=surface;
                        state<=PLANE;
                    end
                end else begin
                    ptr<={2'b01,wall,wall_v};
                    black<=empty;
                    masked<=portal && !up && !down;
                end
            end
            PLANE:begin
                t<={1'b0,clipped_t};
                intensity<=shade(ambient,clipped_t);
                state<=FLAT;
            end
            FLAT:begin
                ptr<={5'b00110,plane[5:0],~wy[19:14],wx[19:14]};
                state<=FETCH;
            end
            FETCH: if(hit && y<148)filled<=filled+1'b1;
            PACK:begin
                data<={old[7:0],data[31:8]};
                if(y[1:0]==3)state<=WRITE;
                y<=y+1'b1;
            end
            WRITE: if(ack)begin
                location<=location+14'd320;
                if(y==180)begin
                    state<=IDLE;
                    done<=1;
                end else state<=PACK;
            end
        endcase
        if(!reset && advance)begin
            y<=y+1'b1;
            z<=z-step_z;
            if(y+1'b1==end_y)begin
                state<=IDLE;
                done<=1;
            end else state<=RUN;
        end
    end
endmodule

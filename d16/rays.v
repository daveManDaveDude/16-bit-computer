// G16 line coprocessor. One segment per clock between intersections.
// Coordinates use half map units. Rays use Q13, texture coordinates Q14.
// A query uses the displacement itself as the ray and clips to t <= 8192.
module d16_rays(
    input clk, input reset,
    input we, input [10:0] wr, input [63:0] line,
    input launch, input cull, input query, input [11:0] count,
    input signed [15:0] ox, oy, rx, ry,
    output reg done, output reg [6:0] hits,
    input [5:0] index, output [15:0] id, output [14:0] depth, output [13:0] u
);
    localparam IDLE=0, SCAN=1, DIVIDE=2, INSERT=3, RESUME=4;
    reg [2:0] state;
    reg [63:0] points[0:2047];
    reg [10:0] list[0:2047];
    reg [40:0] sorted[0:63];
    reg [40:0] h;
    assign id={h[40],4'b0,h[39:29]};
    assign depth=h[28:14];
    assign u=h[13:0];

    reg [11:0] visible,cur,stop;
    reg [4:0] live;
    reg [10:0] from_list,p1,p2,p3,p4,p5;
    reg [63:0] seg;
    reg solid3,solid4,solid5;
    reg signed [15:0] ax,ay,bx,by;
    reg signed [31:0] a0,a1,b0,b1,t0,t1,f0,f1,g0,g1;
    reg signed [31:0] a,b,t,f,g;
    wire signed [31:0] diff=a-b;
    wire [31:0] mag_t=t[31] ? -t : t;
    wire [31:0] mag_d=diff[31] ? -diff : diff;
    wire [31:0] mag_a=a[31] ? -a : a;
    wire crossing=(a[31]^b[31]) && (a[31]==t[31]) && |t;
    wire candidate=live[4] && !cull && crossing &&
        (query ? mag_t<=mag_d : mag_t<{mag_d,2'b0});
    wire advance=(state==SCAN && !candidate) || state==RESUME;
    wire [10:0] vertex=cull||query ? p1 : from_list;

    always @(posedge clk) begin
        if(we) points[wr]<=line;
        if(advance) begin
            from_list<=list[cur[10:0]];
            p1<=cur[10:0];
            seg<=points[vertex];
            p2<=vertex;
            ax<=$signed(seg[14:0])-ox;
            ay<=$signed(seg[30:16])-oy;
            bx<=$signed(seg[46:32])-ox;
            by<=$signed(seg[62:48])-oy;
            solid3<=seg[15];
            p3<=p2;
            a0<=ax*ry; a1<=ay*rx;
            b0<=bx*ry; b1<=by*rx;
            t0<=ax*by; t1<=ay*bx;
            f0<=ax*rx; f1<=ay*ry;
            g0<=bx*rx; g1<=by*ry;
            solid4<=solid3;
            p4<=p3;
            a<=a0-a1;
            b<=b0-b1;
            t<=t0-t1;
            f<=f0+f1;
            g<=g0+g1;
            solid5<=solid4;
            p5<=p4;
        end
    end

    wire outside_left = (f+a < -65536) && (g+b < -65536);
    wire outside_right = (f-a < -65536) && (g-b < -65536);
    wire add_visible=state==SCAN && cull && live[4] && !(outside_left||outside_right);
    always @(posedge clk) if(add_visible) list[visible[10:0]]<=p5;

    // Restoring division. Two quotients share a divisor. Saturate U at
    // the right endpoint to keep the final texel inside its patch.
    reg [33:0] rt,ru,den;
    reg [14:0] qt,qu,limit;
    reg [3:0] left;
    wire [34:0] delta_t={1'b0,rt}-{1'b0,den};
    wire [34:0] delta_u={1'b0,ru}-{1'b0,den};
    wire [14:0] next_t={qt[13:0],!delta_t[34]};
    wire [14:0] next_u={qu[13:0],!delta_u[34]};
    reg [6:0] slot;
    wire [6:0] tail=hits==64 ? 7'd63 : hits;
    wire [5:0] lookup=state==DIVIDE ? tail-1'b1 :
                      state==INSERT ? slot-2'd2 : index;
    wire shift=slot!=0 && depth>qt;
    wire [40:0] hit={!t[31],p5,qt,qu[14] ? 14'h3fff : qu[13:0]};
    always @(posedge clk) begin
        h<=sorted[lookup];
        if(state==INSERT) sorted[slot[5:0]]<=shift ? h : hit;
    end

    always @(posedge clk) begin
        done<=0;
        if(reset) begin
            state<=IDLE;
            visible<=0;
            hits<=0;
        end else begin
            if(advance) begin
                live<={live[3:0],cur!=stop};
                if(cur!=stop)cur<=cur+1'b1;
            end
            if(add_visible)visible<=visible+1'b1;
            case(state)
                IDLE: if(launch) begin
                    cur<=0;
                    stop<=cull||query ? count : visible;
                    if(cull)visible<=0;
                    live<=0;
                    limit<=32767;
                    hits<=0;
                    state<=SCAN;
                end
                SCAN: if(candidate) begin
                    rt<=mag_t;
                    ru<={mag_a,1'b0};
                    den<={mag_d,1'b0};
                    qt<=0; qu<=0;
                    left<=14;
                    state<=DIVIDE;
                end else if(cur==stop && live==0) begin
                    done<=1;
                    state<=IDLE;
                end
                DIVIDE: begin
                    rt<=delta_t[34] ? rt<<1 : delta_t<<1;
                    ru<=delta_u[34] ? ru<<1 : delta_u<<1;
                    qt<=next_t; qu<=next_u;
                    left<=left-1'b1;
                    if(!left)begin
                        slot<=tail;
                        if(next_t>limit || (hits==64 && next_t>=depth))state<=RESUME;
                        else begin
                            if(!query && solid5)limit<=next_t;
                            state<=INSERT;
                        end
                    end
                end
                INSERT: if(shift)slot<=slot-1'b1;
                    else begin
                        if(hits<64)hits<=hits+1'b1;
                        state<=RESUME;
                    end
                RESUME: state<=SCAN;
            endcase
        end
    end
endmodule

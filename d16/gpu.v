// Command processor for the G16 column renderer. The private segment cache
// stores geometry only. Doors, floors, lights, and objects are live SDRAM data.
module d16_gpu(
    input clk, reset, input wr, input [4:0] slot, input [15:0] d,
    input load, cast, show, input page,
    output reg done, output [6:0] hits,
    input [5:0] inspect, output [15:0] hit_id, output [14:0] hit_depth, output [13:0] hit_u,
    output [7:0] flash, output reg [31:0] signature,
    output req, we, output [20:0] address, output [31:0] data,
    input ack, input [31:0] q
);
    localparam IDLE=0, COLORS=1, TEX=2, A=3, B=4, OV0=5, OV1=6, OV2=7,
        QUERY=8, QUERY_WAIT=9, CULL=10, CULL_WAIT=11,
        COLUMN=12, BEGIN_OV=13, CHECK_OV=14, START_OV=15, WAIT_OV=16,
        NEXT_HIT=17, TEST_HIT=18, LINE=19, SIDE0=20, SIDE1=21,
        FRONT0=22, FRONT1=23, OTHER0=24, OTHER1=25,
        TX_UP=26, TX_LOW=27, TX_MID=28, RESOLVE=29,
        OBJ0=30, OBJ1=31, OBJ2=32, OBJECT=33, SPAN=34, WAIT_SPAN=35,
        FLUSH=36, WAIT_FLUSH=37, FINISH=38;
    reg [5:0] state;
    reg [15:0] g[0:19];
    always @(posedge clk)if(wr)g[slot]<=d;
    wire [3:0] level=g[0];
    wire [10:0] lines=g[1], sprites=g[2];
    wire [6:0] overlays=g[3];
    wire signed [15:0] px=g[4],py=g[5],eye=g[6],cosine=g[7],sine=g[8];
    wire [9:0] angle=g[9];
    assign flash=g[10];
    wire [2:0] boost=g[11];
    wire [7:0] frame=g[12];
    reg [10:0] i;
    reg [8:0] x;
    reg [6:0] item;
    reg [31:0] first,second;
    reg dynamic_list, covers_pending;
    reg overlay,sprite,shadow,bright,flip;
    reg signed [31:0] gx,gy;
    wire signed [31:0] ix=(sine*16'sd13107)>>>13;
    wire signed [31:0] iy=-((cosine*16'sd13107)>>>13);
    wire signed [15:0] rx=gx[23:8],ry=gy[23:8];

    wire query=state==QUERY || state==QUERY_WAIT;
    wire culling=state==CULL || state==CULL_WAIT;
    wire launch=state==QUERY || state==CULL || state==COLUMN;
    wire ray_done;
    reg waiting;
    wire [63:0] segment={q,first[31:16],!dynamic_list && first[15],first[14:0]};
    wire [10:0] id=hit_id[10:0];
    wire back=hit_id[15];
    wire [10:0] cache_index=dynamic_list ? lines+i : i;
    d16_rays rays(clk,reset,state==B && ack,cache_index,segment,
        launch,culling,query,{1'b0,lines}+(query ? 12'd0 : {1'b0,sprites}),
        query ? g[16] : px,query ? g[17] : py,
        query ? g[18] : culling ? cosine : rx,query ? g[19] : culling ? sine : ry,
        ray_done,hits,state==IDLE ? inspect : item[5:0],hit_id,hit_depth,hit_u);
    always @(posedge clk)begin
        if(launch)waiting<=1;
        else if(ray_done)waiting<=0;
    end

    // Screen-space descriptors are fetched once per frame. A descriptor is
    // signed X, signed Y, width, height, and a byte pointer to column zero.
    (* ram_style="block" *) reg [59:0] layers[0:127];
    reg [59:0] layer;
    always @(posedge clk)begin
        if(state==OV2 && ack)
            layers[i[6:0]]<={first[9:0],first[25:16],second[8:0],second[23:16],q[22:0]};
        layer<=layers[i[6:0]];
    end
    wire signed [9:0] lx=layer[59:50],ly=layer[49:40];
    wire [8:0] lw=layer[39:31];
    wire [7:0] lh=layer[30:23];
    wire signed [10:0] lu=$signed({1'b0,x})-lx;
    wire signed [10:0] bottom=ly+$signed({1'b0,lh});
    wire covers=lu>=0 && lu<$signed({1'b0,lw}) && ly<180 && bottom>0;
    wire signed [23:0] layer_ptr=$signed({1'b0,layer[22:0]})-ly;

    reg [15:0] length_units;
    reg [7:0] front,other,offset_u;
    reg signed [15:0] offset_v;
    reg [7:0] tx_upper,tx_lower,tx_mid;
    reg [2:0] flags;
    reg signed [15:0] f1,c1,f2,c2;
    reg [7:0] flat,roof;
    reg joint;
    reg [3:0] light;
    wire portal=other!=255;
    wire signed [5:0] ambient=$signed({1'b0,light})-$signed({1'b0,boost});
    wire [14:0] frac=back && !sprite ? 15'd16384-hit_u : {1'b0,hit_u};
    wire [30:0] scaled=frac*length_units;
    wire [7:0] col=offset_u+scaled[21:14]+(flags[2] ? frame : 8'd0);
    wire signed [15:0] bot=portal && f2>f1 ? f2 : f1;
    wire signed [15:0] top=portal && c2<c1 ? c2 : c1;
    reg [31:0] textures[0:255];
    reg [31:0] texture;
    wire [7:0] lookup=state==TX_UP ? tx_upper : state==TX_LOW ? tx_lower : tx_mid;
    always @(posedge clk)begin
        if(state==TEX && ack)textures[i[7:0]]<=q;
        texture<=textures[lookup];
    end
    wire [13:0] tex_addr=texture[13:0]+(col & texture[23:16]);
    wire signed [15:0] tex_h={8'b0,texture[31:24]};
    reg [13:0] upper,lower,mid;
    reg signed [15:0] upper_z,lower_z,mid_z;
    reg [7:0] mid_height;

    reg [22:0] patch_base;
    reg [7:0] y0,y1,height;
    reg signed [15:0] patch_top;
    wire [8:0] obj_u=flip ? length_units-scaled[22:14]-1'b1 : scaled[22:14];
    reg signed [31:0] step_z,first_z;
    wire [30:0] step_product=hit_depth*16'd26214;
    always @(posedge clk)begin
        step_z<=step_product>>7;
        first_z<=(eye<<<16)+step_z*73+(step_z>>>1);
    end

    wire draw_done,full,draw_req;
    wire [20:0] draw_addr;
    d16_draw painter(clk,reset,state==COLUMN,state==START_OV || state==SPAN,state==FLUSH,
        x,page,px,py,eye,rx,ry,angle,frame[0],hit_depth,ambient,first_z,step_z,
        overlay,sprite,shadow,bright,patch_base,y0,y1,height,patch_top,
        f1,c1,f2,c2,flat,roof,portal,joint,!tx_mid,!tx_upper,!tx_lower,
        mid,upper,lower,mid_z,upper_z,lower_z,mid_height,
        state==COLORS && ack,i[9:0],draw_done,full,draw_req,we,draw_addr,data,
        ack && draw_req,q);

    wire [20:0] map_base={2'b0,level,15'h80};
    wire [20:0] line_base=map_base+{id,3'b0};
    wire [20:0] side_base=line_base+(back ? 5 : 3);
    wire [20:0] obj_base=21'h50000+((id-lines)<<3);
    wire [20:0] list_base=(dynamic_list ? 21'h50000 : map_base)+{i,3'b0};
    wire [20:0] layer_base=21'h51800+{i,2'b0};
    reg [20:0] read_addr;
    reg fetch;
    always @* begin
        fetch=1;
        case(state)
            COLORS:read_addr=21'h800+i;
            TEX:read_addr=21'h400+i;
            A:read_addr=list_base;
            B:read_addr=list_base+1;
            OV0:read_addr=layer_base;
            OV1:read_addr=layer_base+1;
            OV2:read_addr=layer_base+2;
            LINE:read_addr=line_base+2;
            SIDE0:read_addr=side_base;
            SIDE1:read_addr=side_base+1;
            FRONT0:read_addr=21'h52000+{front,1'b0};
            FRONT1:read_addr=21'h52001+{front,1'b0};
            OTHER0:read_addr=21'h52000+{other,1'b0};
            OTHER1:read_addr=21'h52001+{other,1'b0};
            OBJ0:read_addr=obj_base+2;
            OBJ1:read_addr=obj_base+3;
            OBJ2:read_addr=obj_base+4;
            default:begin fetch=0;read_addr=0;end
        endcase
    end
    assign req=fetch || draw_req;
    assign address=fetch ? read_addr : draw_addr;
    always @(posedge clk)begin
        if(show)signature<=0;
        else if(we && ack)signature<={signature[26:0],signature[31:27]}^data;
    end

    always @(posedge clk)begin
        done<=0;
        if(reset)state<=IDLE;
        else case(state)
            IDLE:begin
                i<=0;
                if(load)begin
                    dynamic_list<=0;
                    state<=COLORS;
                end else if(cast)state<=QUERY;
                else if(show)begin
                    dynamic_list<=1;
                    state<=sprites ? A : overlays ? OV0 : CULL;
                end
            end
            COLORS:if(ack)begin
                i<=i+1'b1;
                if(i==1023)begin i<=0;state<=TEX;end
            end
            TEX:if(ack)begin
                i<=i+1'b1;
                if(i==255)begin i<=0;state<=A;end
            end
            A:if(ack)begin first<=q;state<=B;end
            B:if(ack)begin
                i<=i+1'b1;
                state<=A;
                if(i+1'b1==(dynamic_list ? sprites : lines))begin
                    i<=0;
                    state<=dynamic_list ? (overlays ? OV0 : CULL) : FINISH;
                end
            end
            OV0:if(ack)begin first<=q;state<=OV1;end
            OV1:if(ack)begin second<=q;state<=OV2;end
            OV2:if(ack)begin
                i<=i+1'b1;
                state<=i+1'b1==overlays ? CULL : OV0;
            end
            QUERY:state<=QUERY_WAIT;
            QUERY_WAIT:if(ray_done)state<=FINISH;
            CULL:begin
                gx<=(cosine<<<8)-ix*160+(ix>>>1);
                gy<=(sine<<<8)-iy*160+(iy>>>1);
                x<=0;
                state<=CULL_WAIT;
            end
            CULL_WAIT:if(ray_done)state<=COLUMN;
            COLUMN:begin
                i<=0;
                item<=0;
                overlay<=1;
                sprite<=0;
                state<=BEGIN_OV;
            end
            BEGIN_OV:if(draw_done)state<=CHECK_OV;
            CHECK_OV:if(i==overlays)begin
                overlay<=0;
                state<=NEXT_HIT;
            end else begin
                i<=i+1'b1;
                if(covers)begin
                    patch_base<=layer_ptr+lu[8:0]*lh;
                    y0<=ly<0 ? 0 : ly[7:0];
                    y1<=bottom>180 ? 180 : bottom[7:0];
                    state<=START_OV;
                end else state<=WAIT_OV;
            end
            START_OV:state<=WAIT_OV;
            WAIT_OV:if(!covers_pending || draw_done)state<=CHECK_OV;
            NEXT_HIT:if(!waiting)state<=TEST_HIT;
            TEST_HIT:if(full || item==hits)state<=FLUSH;
                else begin
                    sprite<=id>=lines;
                    state<=id>=lines ? OBJ0 : LINE;
                end
            LINE:if(ack)begin
                length_units<=q[15:0];
                front<=back ? q[31:24] : q[23:16];
                other<=back ? q[23:16] : q[31:24];
                state<=SIDE0;
            end
            SIDE0:if(ack)begin
                offset_u<=q[7:0];
                offset_v<=q[31:16];
                if(front==255)begin
                    item<=item+1'b1;
                    state<=NEXT_HIT;
                end else state<=SIDE1;
            end
            SIDE1:if(ack)begin
                tx_mid<=q[7:0];
                tx_upper<=q[15:8];
                tx_lower<=q[23:16];
                flags<=q[26:24];
                state<=FRONT0;
            end
            FRONT0:if(ack)begin f1<=q[15:0];c1<=q[31:16];state<=FRONT1;end
            FRONT1:if(ack)begin
                flat<=q[7:0];roof<=q[15:8];
                light<=q[19:16];
                state<=portal ? OTHER0 : TX_UP;
            end
            OTHER0:if(ack)begin f2<=q[15:0];c2<=q[31:16];state<=OTHER1;end
            OTHER1:if(ack)begin joint<=!roof && !q[15:8];state<=TX_UP;end
            TX_UP:state<=TX_LOW;
            TX_LOW:begin
                upper<=tex_addr;
                upper_z<=offset_v+(flags[0] ? c1 : c2+tex_h);
                state<=TX_MID;
            end
            TX_MID:begin
                lower<=tex_addr;
                lower_z<=offset_v+(flags[1] ? c1 : f2);
                state<=RESOLVE;
            end
            RESOLVE:begin
                mid<=tex_addr;
                mid_z<=offset_v+(flags[1] ? bot+tex_h : top);
                mid_height<=tex_h[7:0];
                state<=SPAN;
            end
            OBJ0:if(ack)begin length_units<=q[15:0];patch_top<=q[31:16];state<=OBJ1;end
            OBJ1:if(ack)begin patch_base<=q[22:0];state<=OBJ2;end
            OBJ2:if(ack)begin
                height<=q[7:0];
                light<=q[19:16];
                flip<=q[24];bright<=q[25];shadow<=q[26];
                state<=OBJECT;
            end
            OBJECT:begin
                patch_base<=patch_base+obj_u*height;
                state<=SPAN;
            end
            SPAN:state<=WAIT_SPAN;
            WAIT_SPAN:if(draw_done)begin
                item<=item+1'b1;
                state<=!sprite && !portal ? FLUSH : NEXT_HIT;
            end
            FLUSH:state<=WAIT_FLUSH;
            WAIT_FLUSH:if(draw_done)begin
                gx<=gx+ix;
                gy<=gy+iy;
                x<=x+1'b1;
                state<=x==319 ? FINISH : COLUMN;
            end
            FINISH:begin done<=1;state<=IDLE;end
        endcase
    end
    always @(posedge clk)if(state==CHECK_OV)covers_pending<=covers;
endmodule

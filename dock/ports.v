// D16 ports and GPU on the resident supervisor bus. Only the decoder
// and its peripherals are active here. G16 itself stays in dock_bus.
module dock_ports(
    input clk, reset, blank,
    input [15:0] mouse, input [7:0] warp, command,
    output reg page, output swap, output reg [15:0] ticks, output reg online,
    output [7:0] flash, output pal_write, output [7:0] pal_index,
    output req, output [20:0] address, output [3:0] lanes, output [31:0] data,
    input ack, input [31:0] q,
    input [15:0] a, ir, input [1:0] phase,
    input present,put,send,
    output cpu_reset, enabled, output reg [15:0] aux,
    output load_rom, output [13:0] rom_at, output [15:0] code_word,
    output clear_local, output [11:0] clear_at,
    input pixel, refill, input [12:0] refill_at,
    input [14:0] art_addr, icon_addr, output [3:0] texel, icon,
    output reg [31:0] signature, output reg [3:0] state, output reg [23:0] cost
);
    localparam PALETTE=0, PROGRAM=1, RUN=2, READ=3, RETURN=4, WRITE=5,
               WAIT_DEVICE=6, RENDER=7, VS=8;
    reg [12:0] count;
    reg [15:0] high;
    reg hold;
    reg [12:0] saved;
    reg [10:0] port;
    reg [21:0] ptr;
    reg addressed;
    reg [15:0] value;
    reg [23:0] elapsed;
    wire boot=state==PALETTE || state==PROGRAM;
    assign cpu_reset=reset || boot || hold;
    assign clear_local=state==PROGRAM && !count[12] && ack;
    assign clear_at=count[11:0];
    assign load_rom=hold || (state==PROGRAM && ack);
    assign rom_at=hold ? {saved,1'b1} : {count,1'b0};
    assign code_word=hold ? high : q[15:0];
    always @(posedge clk)begin
        hold<=!reset && state==PROGRAM && ack;
        if(state==PROGRAM && ack)begin high<=q[31:16];saved<=count;end
    end
    assign pal_write=state==PALETTE && ack;
    assign pal_index=count[7:0];
    wire ext=port<64;
    wire read_intent=phase==2 && ir==33 && ext;
    assign enabled=(state==RUN && !read_intent) || state==RETURN || swap;
    assign swap=state==VS && blank;
    wire [6:0] hits;
    wire [15:0] hit_id;
    wire [14:0] hit_depth;
    wire [13:0] hit_u;
    reg signed [15:0] lhs;
    reg signed [31:0] product;
    always @* begin
        case(port[10:6])
            0:aux=value;
            2:aux={9'b0,hits};
            4:aux=product>>>port[4:0];
            8:case(port[1:0])
                0:aux=mouse;
                1:aux={8'b0,warp};
                2:aux={8'b0,command};
                3:aux=cost[23:8];
            endcase
            16:aux=hit_id;
            17:aux={1'b0,hit_depth};
            18:aux={2'b0,hit_u};
            default:aux=0;
        endcase
    end
    wire load=send && a==160,cast=send && a==161;
    wire show=state==RUN && present;
    wire device_done,gpu_req,gpu_we;
    wire [20:0] gpu_addr;
    wire [31:0] gpu_data,frame_sig;
    wire gfx=port>=128 && port<160;
    wire owned=state==WAIT_DEVICE || state==RENDER;
    d16_gpu gpu(clk,reset,put && gfx,port[4:0],a,load,cast,show,!page,
        device_done,hits,port[5:0],hit_id,hit_depth,hit_u,flash,frame_sig,
        gpu_req,gpu_we,gpu_addr,gpu_data,ack && owned,q,
        pixel,refill,refill_at,art_addr,icon_addr,texel,icon);
    assign req=boot || state==READ || state==WRITE || (owned && gpu_req);
    assign address=state==PALETTE ? 21'h600+count :
                   state==PROGRAM ? {8'hbf,count} : owned ? gpu_addr : ptr[21:1];
    assign lanes=owned && gpu_we ? 4'hf : state==WRITE ? (ptr[0] ? 4'hc : 4'h3) : 0;
    assign data=owned ? gpu_data : {2{value}};

    always @(posedge clk)begin
        elapsed<=elapsed+1'b1;
        if(reset)begin
            state<=PALETTE;
            page<=0;
            ticks<=0;
            online<=0;
            count<=0;
            port<=0;
            addressed<=0;
            elapsed<=0;
            cost<=0;
            signature<=0;
        end else case(state)
            PALETTE:if(ack)begin
                count<=count+1'b1;
                if(count==255)begin count<=0;state<=PROGRAM;end
            end
            PROGRAM:if(ack)begin
                count<=count+1'b1;
                if(count==8191)begin state<=RUN;elapsed<=0;end
            end
            RUN:if(read_intent)state<=READ;
                else if(present)state<=RENDER;
                else if(send)begin
                    addressed<=0;
                    port<=a[10:0];
                    if(load || cast)state<=WAIT_DEVICE;
                end else if(put)begin
                    addressed<=1;
                    if(ext)begin
                        if(!addressed)ptr<={port[5:0],a};
                        else begin value<=a;state<=WRITE;end
                    end else if(gfx)port<=port+1'b1;
                    else begin
                        lhs<=a;
                        product<=lhs*$signed(a);
                    end
                end
            READ:if(ack)begin
                value<=ptr[0] ? q[31:16] : q[15:0];
                ptr<=ptr+1'b1;
                state<=RETURN;
            end
            RETURN:state<=RUN;
            WRITE:if(ack)begin ptr<=ptr+1'b1;state<=RUN;end
            WAIT_DEVICE:if(device_done)state<=RUN;
            RENDER:if(device_done)begin
                state<=VS;
                cost<=elapsed;
            end
            VS:if(blank)begin
                ticks<=ticks+1'b1;
                elapsed<=0;
                page<=!page;
                online<=1;
                signature<=frame_sig;
                state<=RUN;
            end
        endcase
    end
endmodule

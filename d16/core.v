// G16 cartridge bus. This is the same three-clock CPU as Beacon. OUT selects
// a device, PUT streams parameters, INPUT reads a reply. SHOW retires only
// after the renderer has finished and the TV is in vertical blank.
module d16_core(
    input clk, reset, blank,
    input [15:0] keys, mouse, input [7:0] warp, command,
    output reg page, output swap, output reg [15:0] ticks, output reg online,
    output [7:0] flash, output pal_write, output [7:0] pal_index,
    output fire, output [15:0] sound,
    output req, output [20:0] address, output [3:0] lanes, output [31:0] data,
    input ack, input [31:0] q,
    input [11:0] inspect, output reg [15:0] inspected,
    output [13:0] pc, output reg [3:0] state, output halted,
    output reg [31:0] signature, output reg [23:0] cost
);
    localparam PALETTE=0, PROGRAM=1, RUN=2, READ=3, RETURN=4, WRITE=5,
               WAIT_DEVICE=6, RENDER=7, VS=8;
    reg [12:0] count;
    reg [15:0] rom[0:16383];
    reg [15:0] ram[0:4095];
    reg [15:0] rom_q,ram_q,high;
    reg hold;
    reg [12:0] saved;
    wire [13:0] rom_addr;
    wire [11:0] ram_addr;
    wire [15:0] a,ir;
    wire [1:0] phase;
    wire present,store,put,send;
    reg [10:0] port;
    reg [21:0] ptr;
    reg addressed;
    reg [15:0] value;
    reg [23:0] elapsed;
    wire boot=state==PALETTE || state==PROGRAM;
    wire clear=state==PROGRAM && !count[12] && ack;
    reg [11:0] probe_addr;
    wire probing=state==RENDER || state==VS;
    wire [11:0] ram_index=clear ? count[11:0] : probing ? inspect : ram_addr;
    always @(posedge clk)begin
        hold<=state==PROGRAM && ack;
        if(state==PROGRAM && ack)begin high<=q[31:16];saved<=count;end
        if(hold || (state==PROGRAM && ack))
            rom[hold ? {saved,1'b1} : {count,1'b0}]<=hold ? high : q[15:0];
        rom_q<=rom[rom_addr];
        if(clear || store)ram[ram_index]<=clear ? 0 : a;
        ram_q<=ram[ram_index];
        probe_addr<=ram_index;
        if(probing && probe_addr==inspect)inspected<=ram_q;
    end
    assign pal_write=state==PALETTE && ack;
    assign pal_index=count[7:0];
    wire ext=port<64;
    wire read_intent=phase==2 && ir==33 && ext;
    wire enabled=(state==RUN && !read_intent) || state==RETURN || swap;
    assign swap=state==VS && blank;
    wire [6:0] hits;
    wire [15:0] hit_id;
    wire [14:0] hit_depth;
    wire [13:0] hit_u;
    reg signed [15:0] lhs;
    reg signed [31:0] product;
    reg [15:0] aux;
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
    g16 cpu(.clk(clk),.reset(reset || boot),.enable(enabled),
        .rom_addr(rom_addr),.rom_q(rom_q),.ram_addr(ram_addr),.ram_q(ram_q),.store(store),
        .keys(keys),.ticks(ticks),.aux(aux),.accepted(swap),.present(present),.put(put),
        .sfx(fire),.send(send),.pc(pc),.a(a),.ir(ir),.phase(phase),.halted(halted));
    assign sound=a;
    wire load=send && a==160,cast=send && a==161;
    wire show=state==RUN && present;
    wire device_done,gpu_req,gpu_we;
    wire [20:0] gpu_addr;
    wire [31:0] gpu_data,frame_sig;
    wire gfx=port>=128 && port<160;
    wire owned=state==WAIT_DEVICE || state==RENDER;
    d16_gpu gpu(clk,reset,put && gfx,port[4:0],a,load,cast,show,!page,
        device_done,hits,port[5:0],hit_id,hit_depth,hit_u,flash,frame_sig,
        gpu_req,gpu_we,gpu_addr,gpu_data,ack && owned,q);
    assign req=boot || state==READ || state==WRITE || (owned && gpu_req);
    assign address=state==PALETTE ? 21'h600+count :
                   state==PROGRAM ? {8'he0,count} : owned ? gpu_addr : ptr[21:1];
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

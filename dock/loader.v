// Fixed-length, read-only cartridge channel. The only command it can put
// on NOR is READ 300000. The page counter, never the serial data, chooses
// RAM addresses. The CPU stays in reset until the entire image passes CRC.
module dock_loader(
    input clk, reset, mounted, idle, slot, quit, invalidate,
    output cs, sck, mosi, input miso, output reading,
    output req, output [20:0] addr, output write_ram, output [31:0] data, input ack,
    output playing, leaving, output reg damaged=0, output reg artwork=0,
    output refill, output [12:0] refill_at, output [10:0] progress
);
    localparam BOOT=0, REFILL=1, HOME=2, OPEN=3, MAGIC=4, TAG=5, BODY=6,
               WRITE=7, CHECK=8, GAME=9, RETURN=10, CLEAR=11;
    reg [3:0] state=BOOT;
    reg cached=0;
    reg [20:0] pointer;
    reg start,finish,fold,present,header;
    wire [31:0] rx,crc;
    wire done;
    assign reading=state>=OPEN && state<=CHECK;
    assign playing=state==GAME;
    assign leaving=state==RETURN;
    assign refill=ack && state==REFILL;
    assign refill_at=pointer[12:0];
    assign progress=pointer[20:10];
    assign req=write_ram || state==REFILL;
    assign write_ram=state==WRITE || state==CLEAR;
    assign addr=state==REFILL ? {8'h06,pointer[12:0]} : pointer;
    assign data=present ? rx : 0;
    station_spi reader(clk,reset || !reading,start,finish,6'd32,header ? 32'h03300000 : 0,
                      1'b0,{1'b0,fold},done,rx,crc,cs,sck,mosi,miso);
    task read_word;
        input [3:0] dest;
        begin
            start<=1;
            header<=dest==OPEN;
            finish<=dest==CHECK;
            fold<=dest!=OPEN && dest!=CHECK;
            state<=dest;
        end
    endtask
    always @(posedge clk)begin
        start<=0;
        if(reset || invalidate)cached<=0;
        if(reset)begin
            state<=BOOT;
            damaged<=0;
            artwork<=0;
        end else case(state)
            BOOT:if(mounted)begin
                pointer<=0;
                state<=REFILL;
            end
            REFILL:if(ack)begin
                pointer<=pointer+1'b1;
                if(pointer==6143)begin
                    artwork<=1;
                    state<=slot ? RETURN : HOME;
                end
            end
            HOME:if(slot && idle)begin
                damaged<=0;
                if(cached && !invalidate)begin
                    // An intervening compilation invalidates the cache.
                    // On a hit only banks 10 and 11 need a fresh start.
                    pointer<=21'h50000;
                    present<=0;
                    state<=CLEAR;
                end else begin
                    pointer<=0;
                    read_word(OPEN);
                end
            end
            CLEAR:if(ack)begin
                pointer<=pointer+1'b1;
                if(pointer==21'h5ffff)begin
                    state<=GAME;
                    artwork<=0;
                end
            end
            OPEN:if(done)read_word(MAGIC);
            MAGIC:if(done)begin
                if(rx==32'h47313644)read_word(TAG);
                else begin damaged<=1;state<=RETURN;end
            end
            TAG:if(done)begin
                present<=rx[0];
                if(|rx[31:1])begin damaged<=1;state<=RETURN;end
                else if(rx[0])read_word(BODY);
                else state<=WRITE;
            end
            BODY:if(done)state<=WRITE;
            WRITE:if(ack)begin
                pointer<=pointer+1'b1;
                if(pointer==21'h17ffff)read_word(CHECK);
                else if(&pointer[9:0])read_word(TAG);
                else if(present)read_word(BODY);
            end
            CHECK:if(done)begin
                if(rx==crc)begin
                    cached<=1;
                    state<=GAME;
                    artwork<=0;
                end else begin damaged<=1;state<=RETURN;end
            end
            GAME:if(quit)begin
                pointer<=0;
                state<=REFILL;
            end
            RETURN:if(!slot)state<=HOME;
            default:state<=BOOT;
        endcase
    end
endmodule

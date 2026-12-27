`include "build/config.vh"

// Synchronous memory subsystem, software ports and producer side of the video
// mailbox. Every SHOW acts as a release fence. No writes to a submitted page.
module computer(
    input clk, input reset, input enable, input [15:0] controls, input [15:0] aux,
    input page, output reg request=0,
    output list_write, output [8:0] list_addr, output [31:0] list_data,
    output reg [7:0] count, output reg [1:0] mode,
    input [11:0] inspect, output reg [15:0] inspected,
    output [13:0] pc, output [15:0] a, output [15:0] x, output [15:0] ir,
    output [4:0] sp, output [4:0] rp, output [1:0] phase, output halted,
    output retire, output present, output swap, output audio_write,
    output reg [15:0] sound, output reg [15:0] ticks, output reg [15:0] keys,
    output reg [15:0] frame_hash, output reg [15:0] frame_cost,
    output reg [15:0] port_out, output reg excess, output clearing,
    input loading, input upload, input [13:0] upload_addr, input [15:0] upload_data,
    output [15:0] readback, output send
);
    localparam BITS = `PROGRAM_BITS;
    reg [15:0] rom[0:(1<<BITS)-1];
    reg [15:0] ram[0:4095];
    initial $readmemh("build/program.hex",rom);
    reg [15:0] rom_q, ram_q;
    reg outside;
    wire [13:0] rom_addr, link;
    wire [11:0] ram_addr;
    wire [15:0] left;
    wire store, put;
    reg [12:0] scrub=0;
    assign clearing = !scrub[12];
    wire init = reset || clearing;
    wire [11:0] data_addr = clearing ? scrub[11:0] : ram_addr;
    // The CPU is held in reset throughout cartridge replacement. The
    // program port is read-only during execution, including compilation.
    wire [BITS-1:0] program_addr = loading ? upload_addr[BITS-1:0] : rom_addr[BITS-1:0];
    assign readback = rom_q;
    always @(posedge clk) begin
        if (reset) scrub <= 0;
        else if (clearing) scrub <= scrub + 1'b1;
        if (loading && upload) rom[program_addr] <= upload_data;
        rom_q <= rom[program_addr];
        outside <= rom_addr >= (1 << BITS);
        if (clearing || store) ram[data_addr] <= clearing ? 16'd0 : a;
        ram_q <= ram[data_addr];
        inspected <= ram[inspect];
    end

    reg page1=0, page2=0, pending=0;
    wire accepted = pending && page2 == request;
    assign swap = present && accepted;
    g16 cpu(clk,init,enable,rom_addr,outside ? 16'd1 : rom_q,ram_addr,ram_q,store,
            keys,ticks,aux,accepted,present,put,audio_write,send,
            pc,a,x,sp,rp,halted,ir,phase,retire,left,link);

    reg [15:0] first, checksum, work;
    reg [8:0] cursor;
    assign list_addr = {~request,cursor[8:1]};
    assign list_data = {a,first};
    assign list_write = put && cursor[0] && cursor < 510;
    always @(posedge clk) begin
        page1 <= page;
        page2 <= page1;
        if (init) begin
            cursor <= 0;
            checksum <= 0;
            work <= 0;
            pending <= 0;
            sound <= 0;
            ticks <= 0;
            keys <= 0;
            port_out <= 0;
            frame_hash <= 0;
            frame_cost <= 0;
            excess <= 0;
            count <= 0;
            mode <= 0;
        end else begin
            if (audio_write) sound <= a;
            if (send) port_out <= a;
            if (retire) work <= work + 1'b1;
            if (put) begin
                if (cursor < 510) begin
                    cursor <= cursor + 1'b1;
                    first <= a;
                    checksum <= {checksum[12:0],checksum[15:13]} ^ a;
                end else excess <= 1;
            end
            if (present && !pending && page2 == request) begin
                request <= ~request;
                pending <= 1;
                count <= cursor[8:1];
                mode <= port_out[1:0];
            end
            if (swap) begin
                if (cursor[0]) excess <= 1;
                pending <= 0;
                cursor <= 0;
                frame_hash <= checksum;
                frame_cost <= work+1'b1;
                checksum <= 0;
                work <= 0;
                keys <= controls;
                ticks <= ticks+1'b1;
            end
        end
    end
endmodule

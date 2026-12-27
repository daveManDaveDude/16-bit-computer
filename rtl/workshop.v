`include "build/config.vh"

// Cartridge loader and an optional G16 disk. In normal play no operations on
// INPUT / OUT reach this device and the controller never stalls the processor.
// In disk mode the client supplies OUT(page), OUT(offset), INPUT or OUT(value).
// The PC provides only a volume of raw 16-bit words. Dirty lines must reach
// the volume before a completed compilation can be reported.
module workshop(
    input clk, input reset, input command_valid, input [15:0] command,
    input [15:0] response_id, input [15:0] response_check, input [511:0] response,
    output [639:0] view,
    output reg loading=0, output upload, output [13:0] upload_addr,
    output [15:0] upload_data, input [15:0] readback,
    input retire, input send, input [15:0] ir, input [15:0] a, input halted,
    output reg disk_mode=0, output waiting, output [15:0] disk_input
);
    localparam IDLE=0, LOAD=1, WRITE_ROM=2, ROM_PRIME=3, ECHO=4,
               FIND=5, MISS=6, PRIME=7, GATHER=8, WRITEBACK=9, REQUEST=10,
               RECEIVE=11, FILL=12, REFILL=13, SWEEP=14, FINISHED=15, ERROR=16;
    localparam [7:0] ROM_BITS = `PROGRAM_BITS;
    reg [4:0] state=IDLE, cursor=0;
    reg [511:0] packet;
    reg [31:0] executed=0;
    reg [15:0] serial=0, checksum=0, expected;
    reg [20:0] sector=0;
    reg [1:0] phase=0;
    reg [23:0] address=0;

    // The valid message, its serial number and the contents of packet stay
    // steady until an acknowledgement. Status 6 indicates work in progress.
    wire [7:0] status = state==LOAD ? 1 : state==RECEIVE ? 2 :
                        state==WRITEBACK ? 3 : state==FINISHED ? 4 :
                        state==ERROR ? 5 : (!disk_mode && state==IDLE) ? 0 : 6;
    assign view = {16'h4616,ROM_BITS,status,executed,11'b0,sector,checksum,serial,packet};
    wire matching = command_valid && response_id==serial;
    wire enter_loader = command_valid && command==16'h6e10 &&
                        response_id==16'h474e && response_check==16'h1616;
    assign waiting = disk_mode && state!=IDLE;
    assign upload = state==WRITE_ROM;
    assign upload_data = packet[15:0];
    // Prime the synchronous read port one cycle before collecting word zero.
    wire [4:0] sequential = cursor + 1'b1;
    assign upload_addr = {sector[8:0],state==ECHO ? sequential : cursor};

    // 128 fully associative, 32-word lines. A sequential tag search is small
    // and still much faster than a USB round trip. Replacement is FIFO.
    reg [15:0] cache [0:4095];
    reg [18:0] tag [0:127];
    reg [127:0] present=0, dirty=0;
    reg [6:0] way=0, victim=0;
    reg flushing=0;
    reg [15:0] data;
    wire writing = disk_mode && state==IDLE && send && phase==2 && address[23:21]!=0;
    wire [4:0] index = state==GATHER ? sequential :
                       (state==FILL || state==PRIME) ? cursor : address[4:0];
    wire [11:0] word_addr={way,index};
    assign disk_input = data;
    always @(posedge clk) begin
        if (writing || state==FILL)
            cache[word_addr] <= writing ? a : packet[15:0];
        data <= cache[word_addr];
    end
    wire [15:0] check_in = state==FILL ? packet[15:0] : state==ECHO ? readback : data;
    wire [15:0] next_check = {checksum[12:0],checksum[15:13]} ^ check_in;

    always @(posedge clk) begin
        if (reset || enter_loader) begin
            loading <= enter_loader;
            disk_mode <= 0;
            state <= enter_loader ? LOAD : IDLE;
            present <= 0;
            dirty <= 0;
            flushing <= 0;
            victim <= 0;
            phase <= 0;
            executed <= 0;
            sector <= 0;
            checksum <= 0;
            serial <= serial + 1'b1;
        end else begin
            if (retire && disk_mode) executed <= executed+1'b1;
            case (state)
                LOAD: if (matching) begin
                    if (command==16'h6e11 || command==16'h6e12) begin
                        loading <= 0;
                        disk_mode <= command[1];
                        state <= IDLE;
                    end else if ((command[15:12]==7 || command[15:12]==8) &&
                                 command[11:0] < (1 << (ROM_BITS-5))) begin
                        sector <= {9'd0,command[11:0]};
                        packet <= response;
                        cursor <= 0;
                        checksum <= 0;
                        state <= command[15:12]==7 ? WRITE_ROM : ROM_PRIME;
                    end
                end
                WRITE_ROM: begin
                    packet <= {16'd0,packet[511:16]};
                    cursor <= sequential;
                    if (&cursor) state <= ROM_PRIME;
                end
                ROM_PRIME: state <= ECHO;
                ECHO: begin
                    packet <= {readback,packet[511:16]};
                    cursor <= sequential;
                    checksum <= next_check;
                    if (&cursor) begin
                        state <= LOAD;
                        serial <= serial+1'b1;
                    end
                end
                IDLE: if (disk_mode) begin
                    if (halted) begin
                        flushing <= 1;
                        way <= 0;
                        state <= phase==0 ? SWEEP : ERROR;
                    end else if (send) begin
                        case (phase)
                            0: begin
                                if (a[15:8]!=0) state <= ERROR;
                                address[23:16] <= a[7:0];
                                phase <= 1;
                            end
                            1: begin
                                address[15:0] <= a;
                                way <= 0;
                                phase <= 2;
                                state <= FIND;
                            end
                            2: begin
                                if (address[23:21]==0) state <= ERROR;
                                else dirty[way] <= 1;
                                phase <= 0;
                            end
                        endcase
                    end else if (retire && ir==33) begin
                        if (phase!=2) state <= ERROR;
                        phase <= 0;
                    end
                end
                FIND: begin
                    if (present[way] && tag[way]==address[23:5]) state <= IDLE;
                    else if (&way) begin
                        way <= victim;
                        victim <= victim+1'b1;
                        state <= MISS;
                    end else way <= way+1'b1;
                end
                MISS: begin
                    if (dirty[way]) begin
                        cursor <= 0;
                        checksum <= 0;
                        sector <= tag[way];
                        state <= PRIME;
                    end else state <= REQUEST;
                end
                PRIME: state <= GATHER;
                GATHER: begin
                    packet <= {data,packet[511:16]};
                    cursor <= sequential;
                    checksum <= next_check;
                    if (&cursor) begin
                        serial <= serial+1'b1;
                        state <= WRITEBACK;
                    end
                end
                WRITEBACK: if (matching && command==16'h9002 && response_check==checksum) begin
                    dirty[way] <= 0;
                    state <= flushing ? SWEEP : REQUEST;
                end
                REQUEST: begin
                    sector <= address[23:5];
                    serial <= serial+1'b1;
                    state <= RECEIVE;
                end
                RECEIVE: if (matching && command==16'h9001) begin
                    expected <= response_check;
                    packet <= response;
                    cursor <= 0;
                    checksum <= 0;
                    state <= FILL;
                end
                FILL: begin
                    packet <= {16'd0,packet[511:16]};
                    cursor <= sequential;
                    checksum <= next_check;
                    if (&cursor) begin
                        if (next_check!=expected) state <= REQUEST;
                        else begin
                            tag[way] <= address[23:5];
                            present[way] <= 1;
                            state <= REFILL;
                        end
                    end
                end
                REFILL: state <= IDLE;
                SWEEP: begin
                    if (dirty[way]) state <= MISS;
                    else if (&way) begin
                        state <= FINISHED;
                        serial <= serial+1'b1;
                    end else way <= way+1'b1;
                end
                FINISHED: state <= FINISHED;
                default: state <= ERROR;
            endcase
        end
    end
endmodule

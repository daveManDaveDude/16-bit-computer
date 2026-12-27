// 8N1. Receiver validates the centre of both start and stop bits.
module uart #(parameter PERIOD=234)(
    input clk, input rx, output tx, output reg [7:0] received, output reg valid,
    input [7:0] send_data, input send, output busy
);
    reg [2:0] sync = 7;
    reg [9:0] rc = 0, tc = 0;
    reg [3:0] ri = 0, ti = 0;
    reg [7:0] incoming;
    reg [9:0] outgoing = 10'h3ff;
    assign tx = outgoing[0];
    assign busy = ti != 0;

    always @(posedge clk) begin
        sync <= {sync[1:0],rx};
        valid <= 0;
        if (!ri) begin
            if (!sync[2]) begin
                rc <= PERIOD/2 - 1;
                ri <= 1;
            end
        end else if (rc != 0) rc <= rc - 1'b1;
        else begin
            rc <= PERIOD - 1;
            ri <= ri + 1'b1;
            if (ri == 1) begin
                if (sync[2]) ri <= 0;
            end else if (ri == 10) begin
                received <= incoming;
                valid <= sync[2];
                ri <= 0;
            end else incoming <= {sync[2], incoming[7:1]};
        end

        if (!busy) begin
            if (send) begin
                outgoing <= {1'b1, send_data, 1'b0};
                ti <= 10;
                tc <= PERIOD - 1;
            end
        end else if (tc != 0) tc <= tc - 1'b1;
        else begin
            outgoing <= {1'b1, outgoing[9:1]};
            ti <= ti - 1'b1;
            tc <= PERIOD - 1;
        end
    end
endmodule

// USB UART B, 115200 8N1. A SLIP envelope carries one input report.
// The two control masks let Orbit take text without treating A and D
// as steering. Only complete, checked reports can refresh the watchdog.
module desk_input #(parameter TIMEOUT=8100000)(
    input clk, reset, valid, input [7:0] data, input typing, swap,
    output [15:0] controls, output reg [7:0] point_hi,
    output character, output [6:0] code,
    output reg [15:0] accepted, rejected, output [4:0] queued
);
    localparam END_BYTE=8'hc0, ESC_BYTE=8'hdb;
    reg started, escaped, invalid;
    reg [2:0] count;
    reg [47:0] body;
    reg [7:0] crc;
    wire [7:0] octet = !escaped ? data : (data==8'hdc ? END_BYTE : ESC_BYTE);
    function [7:0] update_crc;
        input [7:0] v;
        integer i;
        begin
            for (i=0;i<8;i=i+1) v={v[6:0],1'b0} ^ (v[7]?8'h07:8'h00);
            update_crc=v;
        end
    endfunction
    wire [7:0] common_keys=body[39:32], play_keys=body[31:24], ascii=body[23:16];
    wire [15:0] location={body[7:0],body[15:8]};
    wire closed=started && valid && data==END_BYTE;
    wire good=closed && !invalid && !escaped && count==7 && crc==0 &&
              body[47:40]==8'h47 && !common_keys[6] && play_keys[7:6]==0 &&
              location<=57600 && (!common_keys[7] || location!=0) &&
              (ascii==0 || ascii==8 || ascii==13 || (ascii>=32 && ascii<=95));

    always @(posedge clk) begin
        if(reset) begin
            started<=0; escaped<=0; invalid<=0; count<=0; crc<=0;
        end else if(valid) begin
            if(data==END_BYTE) begin
                started<=1; escaped<=0; invalid<=0; count<=0; crc<=0;
            end else if(started) begin
                if(!escaped && data==ESC_BYTE) escaped<=1;
                else begin
                    if(escaped && data!=8'hdc && data!=8'hdd) invalid<=1;
                    escaped<=0;
                    if(count==7) invalid<=1;
                    else begin
                        if(count!=6) body<={body[39:0],octet};
                        crc<=update_crc(crc^octet);
                        count<=count+1'b1;
                    end
                end
            end
        end
    end

    reg [22:0] ttl;
    reg [7:0] shared, game;
    reg [15:0] point;
    wire alive=ttl!=0;
    wire [7:0] buttons=shared | (typing ? 8'd0 : game);
    assign controls=alive ? {point[7:0],buttons} : 16'd0;

    // Queue bursts of typing and transfer at most one byte per SHOW.
    // The pointer high byte is latched on the same edge as KEYS.
    reg [6:0] fifo[0:15];
    reg [4:0] head,tail;
    assign queued=tail-head;
    assign character=swap && typing && alive && queued!=0;
    assign code=fifo[head[3:0]];
    wire push=good && typing && ascii!=0;
    wire full=queued==16 && !character;
    always @(posedge clk) begin
        if(reset) begin
            ttl<=0; head<=0; tail<=0;
            point_hi<=0; accepted<=0; rejected<=0;
        end else begin
            if(good) begin
                shared<=common_keys; game<=play_keys; point<=location;
                ttl<=TIMEOUT;
                accepted<=accepted+1'b1;
            end else if(alive) ttl<=ttl-1'b1;
            if((closed && !good && (count!=0 || escaped || invalid)) || (push && full))
                rejected<=rejected+1'b1;
            if(swap) point_hi<=alive ? point[15:8] : 0;
            if(!typing || (!alive && !good)) begin
                head<=0;
                tail<=0;
            end else begin
                if(push && !full) begin
                    fifo[tail[3:0]]<=ascii[6:0];
                    tail<=tail+1'b1;
                end
                if(character) head<=head+1'b1;
            end
        end
    end
endmodule

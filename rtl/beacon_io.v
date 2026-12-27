// Version 2 of the input report shares SLIP, CRC-8 and the UART with
// Beacon 1. The tag now also carries the high five bits of the line number.
// A foreground window can send ordinary mixed-case text or editing keys.
module beacon_io #(parameter TIMEOUT=8100000)(
    input clk, reset, valid, input [7:0] data,
    input apply, flush, input [1:0] mode, input terminal,
    output [10:0] mx, output [9:0] my, output [15:0] controls,
    output [7:0] character, output [7:0] pointer_high,
    output cancel, output reg [15:0] accepted, rejected,
    output [6:0] depth
);
    reg start,esc,bad;
    reg [2:0] count;
    reg [7:0] crc;
    reg [47:0] payload;
    function [7:0] fold;
        input [7:0] n;
        integer i;
        begin
            for(i=0;i<8;i=i+1)n={n[6:0],1'b0} ^ (n[7]?8'h07:8'd0);
            fold=n;
        end
    endfunction
    wire [7:0] byte_in=esc ? (data==8'hdc ? 8'hc0 : 8'hdb) : data;
    always @(posedge clk) begin
        if(reset || (valid && data==8'hc0)) begin
            start<=!reset;esc<=0;bad<=0;count<=0;crc<=0;
        end else if(valid && start) begin
            if(!esc && data==8'hdb) esc<=1;
            else begin
                if(esc && data!=8'hdc && data!=8'hdd)bad<=1;
                esc<=0;
                if(count==7)bad<=1;
                else begin
                    if(count<6)payload<={payload[39:0],byte_in};
                    crc<=fold(crc^byte_in);
                    count<=count+1'b1;
                end
            end
        end
    end
    wire [10:0] sx={payload[2:0],payload[15:8]};
    wire [9:0] sy={payload[44:40],payload[7:3]};
    wire [7:0] common=payload[39:32],play=payload[31:24],ascii=payload[23:16];
    wire closed=start && valid && data==8'hc0;
    wire legal=closed && !bad && !esc && count==7 && !crc && payload[47:45]==3'b011 &&
               ((sx<1280 && sy<720) || (sx==2047 && sy==1023 && !common[7])) &&
               !common[6] && !play[7] && !play[6];
    reg [22:0] ttl;
    reg [10:0] x;
    reg [9:0] y;
    reg [7:0] held,game;
    wire active=ttl!=0;
    // A long redraw may span several vertical blanks. Queue transitions
    // with their original coordinates, not every motion report. Never
    // drop a press just because its release arrived before the next SHOW.
    reg [28:0] edges[0:7];
    reg [3:0] first,last;
    wire [3:0] queued=last-first;
    wire pending=active && mode==0 && queued!=0;
    wire [28:0] event_data=edges[first[2:0]];
    wire take=apply && pending;
    wire incoming=legal && mode==0 && common!=(active ? held : 8'd0);
    wire space=queued<8 || take;
    assign mx=pending ? event_data[20:10] : active ? x : 11'h7ff;
    assign my=pending ? event_data[9:0] : active ? y : 10'h3ff;
    wire [15:0] point=active && x<1280 ? {y[9:2],8'd0}+{y[9:2],6'd0}+x[10:2]+1'b1 : 0;
    wire [7:0] buttons=pending ? event_data[28:21] :
                       active ? (held | (mode[1] && !terminal ? game : 0)) : 0;
    assign controls=mode[1] ? {point[7:0],buttons} : {8'd0,buttons};
    assign pointer_high=mode[1] ? point[15:8] : 0;
    assign cancel=legal && ascii[6:0]==31;
    wire [6:0] upper=ascii[6:0]>=97 && ascii[6:0]<=122 ? ascii[6:0]-32 : ascii[6:0];
    wire orbit=terminal && mode[1] && (upper==8 || upper==13 || (upper>=32 && upper<=95));
    reg [7:0] keys[0:63];
    reg [6:0] head,tail;
    assign depth=tail-head;
    wire pop=apply && depth!=0 && active && !pending;
    wire push=legal && ascii[6:0]!=0 && !cancel && (mode==0 || orbit);
    wire full=depth==64 && !pop;
    assign character=pop ? keys[head[5:0]] : 0;
    always @(posedge clk) begin
        if(reset) begin
            ttl<=0;accepted<=0;rejected<=0;
            head<=0;tail<=0;first<=0;last<=0;
        end else begin
            if(flush || mode!=0 || (!active && !legal)) begin
                first<=0;last<=0;
            end else begin
                if(take)first<=first+1'b1;
                if(incoming && space)begin
                    edges[last[2:0]]<={common,sx,sy};
                    last<=last+1'b1;
                end
            end
            if(legal) begin
                x<=sx;y<=sy;held<=common;game<=play;ttl<=TIMEOUT;
                accepted<=accepted+1'b1;
            end else if(active) ttl<=ttl-1'b1;
            if((closed && !legal && (count!=0 || esc || bad)) ||
               (push && full) || (incoming && !space))
                rejected<=rejected+1'b1;
            if(flush || (!active && !legal) || (mode!=0 && !terminal)) begin
                head<=0;tail<=0;
            end else begin
                if(pop)head<=head+1'b1;
                if(push && !full) begin
                    keys[tail[5:0]]<=mode==0 ? ascii : {1'b0,upper};
                    tail<=tail+1'b1;
                end
            end
        end
    end
endmodule

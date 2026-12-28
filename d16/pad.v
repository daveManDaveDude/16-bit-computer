// SLIP, CRC-8/ATM. D6, key bits (little endian), relative turn, map,
// command, CRC. Retain short taps between SHOWs and release lost keyboards.
module d16_pad #(parameter TIMEOUT=8100000)(
    input clk,reset,valid,input [7:0] data, input swap,
    output reg [15:0] keys,mouse, output reg [7:0] warp,command,
    output reg [15:0] good,bad
);
    reg active,escaped,invalid;
    reg [2:0] count;
    reg [47:0] body;
    reg [7:0] crc;
    reg [22:0] age;
    reg [15:0] held,taps,turn;
    reg [7:0] select_map,action;
    wire [7:0] octet=escaped ? (data==8'hdc ? 8'hc0 : 8'hdb) : data;
    wire [15:0] mask={body[31:24],body[39:32]};
    wire [15:0] delta={{8{body[23]}},body[23:16]};
    function [7:0] advance;
        input [7:0] v;
        integer i;
        begin
            for(i=0;i<8;i=i+1)v={v[6:0],1'b0} ^ (v[7] ? 8'h07 : 0);
            advance=v;
        end
    endfunction
    wire packet=valid && active && data==8'hc0;
    wire accepted=packet && !escaped && !invalid && count==7 && !crc &&
        body[47:40]==8'hd6 && body[15:8]<=9;
    always @(posedge clk)begin
        if(reset)begin
            active<=0;escaped<=0;invalid<=0;count<=0;crc<=0;
            age<=0;held<=0;taps<=0;turn<=0;select_map<=0;action<=0;
            keys<=0;mouse<=0;warp<=0;command<=0;good<=0;bad<=0;
        end else begin
            if(valid)begin
                if(data==8'hc0)begin
                    active<=1;escaped<=0;invalid<=0;count<=0;crc<=0;
                end else if(active)begin
                    if(!escaped && data==8'hdb)escaped<=1;
                    else begin
                        if(escaped && data!=8'hdc && data!=8'hdd)invalid<=1;
                        escaped<=0;
                        if(count==7)invalid<=1;
                        else begin
                            count<=count+1'b1;
                            if(count!=6)body<={body[39:0],octet};
                            crc<=advance(crc^octet);
                        end
                    end
                end
            end
            if(swap)begin
                keys<=held|taps;
                mouse<=turn;warp<=select_map;command<=action;
                taps<=0;turn<=0;select_map<=0;action<=0;
            end
            if(age!=0)age<=age-1'b1;
            else begin held<=0;taps<=0;turn<=0;select_map<=0;action<=0;end
            if(accepted)begin
                good<=good+1'b1;
                age<=TIMEOUT;
                held<=mask;
                taps<=(swap ? 16'b0 : taps) | (mask & ~held);
                turn<=(swap ? 16'b0 : turn)+delta;
                if(body[15:8]!=0)select_map<=body[15:8];
                if(body[7:0]!=0)action<=body[7:0];
            end else if(packet && (count!=0 || escaped || invalid))bad<=bad+1'b1;
        end
    end
endmodule

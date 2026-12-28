// Temporary cartridge loader. The only writable target is the volatile
// SDRAM bus. No flash pins or flash commands exist in this image.
module d16_loader(
    input clk,reset,strobe, input [15:0] command, input [255:0] payload,
    output reg running, output busy, output reg [20:0] ptr,
    output [31:0] checksum, output reg [11:0] inspect,
    output req, output reg wr, output [31:0] data, input ack, input [31:0] q
);
    reg [20:0] left;
    reg [255:0] queue;
    reg [31:0] crc,word;
    reg [2:0] remain;
    function [31:0] crc_byte;
        input [31:0] a;
        input [7:0] b;
        reg [31:0] value;
        integer k;
        begin
            value=a^b;
            for(k=0;k<8;k=k+1)
                value=(value>>1)^(value[0] ? 32'hedb88320 : 0);
            crc_byte=value;
        end
    endfunction
    assign req=left!=0;
    assign busy=req || remain!=0;
    assign data=queue[31:0];
    assign checksum=~crc;
    always @(posedge clk)begin
        if(reset)begin
            running<=0;ptr<=0;left<=0;wr<=0;crc<=~0;remain<=0;inspect<=0;
        end else begin
            if(remain!=0)begin
                remain<=remain-1'b1;
                crc<=crc_byte(crc,word[7:0]);
                word<=word>>8;
            end
            if(ack)begin
                left<=left-1'b1;
                ptr<=ptr+1'b1;
                if(wr)queue<=queue>>32;
                else begin word<=q;remain<=4;end
            end
            if(strobe && !busy)begin
                if(command==16'hd100)running<=0;
                if(command==16'hd105)inspect<=payload[11:0];
                if(!running)case(command)
                    16'hd101:ptr<=payload[20:0];
                    16'hd102:begin
                        wr<=1;
                        left<=8;
                        queue<=payload;
                    end
                    16'hd103:begin
                        wr<=0;
                        ptr<=payload[20:0];
                        left<=payload[52:32];
                        crc<=~0;
                    end
                    16'hd104:if(payload[15:0]==16'h4716)running<=1;
                    16'hd106:begin
                        wr<=1;
                        left<=payload[20:0];
                        queue<=0;
                    end
                endcase
            end
        end
    end
endmodule

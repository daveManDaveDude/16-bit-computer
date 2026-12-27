// A 32-word window on the existing extended ER1 scan. The host can mount
// system assets and user documents only before the volume goes online.
// Subsequent file data goes in the opposite direction. Saving is a separate
// ticketed handshake and is never initiated by compiler or guest code.
module beacon_host(
    input clk,reset,ready, input strobe, input [15:0] cmd,argument,tag,
    input [511:0] payload, input [1:0] pass, input failed, input [1:0] mode,
    input [5:0] settings, input save, input [3:0] file_id, output [639:0] view,
    output reg mounted=0, output reg [5:0] initial_prefs=0,
    output [15:0] calendar, output reg [3:0] status=0, output online,
    output reg [5:0] progress=0,
    output reg busy=0, output [20:0] addr, output reg writing=0,
    output [31:0] data, input ack, input [31:0] result
);
    reg [511:0] block;
    reg [3:0] cursor;
    reg [16:0] sector;
    reg [15:0] serial=0,checksum=0,ticket=0;
    reg [3:0] slot=0;
    wire [15:0] flags={pass,failed,mode,mounted,busy,ready,2'b0,settings};
    assign view={16'h4243,flags,ticket,7'd0,sector[16],status,slot,
                 sector[15:0],serial,checksum,16'h0201,block};
    reg [15:0] wall_time;
    reg [26:0] lease=0;
    assign online=|lease;
    assign calendar=online ? wall_time : 16'hffff;
    assign data=block[31:0];
    assign addr={sector,cursor};
    wire [15:0] half={checksum[12:0],checksum[15:13]}^result[15:0];
    wire upload=argument<16'h0200 || (argument>=16'h0300 && argument<16'h0a00) ||
                (argument>=16'h1000 && argument<16'h1800);
    always @(posedge clk) begin
        if(reset) begin
            busy<=0;
            mounted<=0;
            status<=0;
            lease<=0;
            progress<=0;
            serial<=0;
            ticket<=0;
            sector<=0;
            slot<=0;
            checksum<=0;
        end else begin
            if(online)lease<=lease-1'b1;
            if(strobe && ready && !busy) begin
                if((cmd==16'hb100 && !mounted && upload) || cmd[15:1]==15'h5881) begin
                    if(tag==serial) begin
                        busy<=1;
                        sector<={cmd[0],argument};
                        cursor<=0;
                        writing<=!cmd[1];
                        if(!cmd[1])progress<=argument[12] ? 6'd40 :
                            argument[11:6]+1'b1;
                        block<=payload;
                        checksum<=0;
                    end
                end
                if(cmd==16'hb200 && tag==16'hbec2 && !mounted && argument[1:0]!=3) begin
                    mounted<=1;
                    initial_prefs<=argument[5:0];
                end
                if(cmd==16'hb201)begin
                    wall_time<=argument;
                    lease<=27'd81000000;
                end
                if(cmd==16'hb202 && status==1 && argument==ticket)
                    status<=tag==16'h600d ? 2 : 3;
            end
            if(save && mounted) begin
                status<=file_id==0 ? 0 : 1;
                slot<=file_id;
                ticket<=ticket+1'b1;
            end
            if(ack) begin
                cursor<=cursor+1'b1;
                if(writing) begin
                    block<={32'd0,block[511:32]};
                    if(cursor==15)writing<=0;
                end else begin
                    block<={result,block[511:32]};
                    checksum<={half[12:0],half[15:13]}^result[31:16];
                    if(cursor==15) begin
                        busy<=0;
                        serial<=serial+1'b1;
                    end
                end
            end
        end
    end
endmodule

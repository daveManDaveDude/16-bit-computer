// Drive ER1 commands around a stallable 16-doubleword SDRAM sector.
module host_tb;
    reg clk=0, reset=1, ready=1, strobe=0, save=0, ack=0;
    always #1 clk=~clk;
    reg [15:0] cmd,argument,tag;
    reg [3:0] slot=0;
    reg [511:0] payload;
    wire [639:0] view;
    wire mounted,busy,online,writing;
    wire [5:0] prefs,progress;
    wire [3:0] status;
    wire [15:0] calendar;
    wire [20:0] address;
    wire [31:0] data;
    reg [31:0] result;
    beacon_host host(clk,reset,ready,strobe,cmd,argument,tag,payload,2'd3,1'b0,
        2'd0,6'd17,save,slot,view,mounted,prefs,calendar,status,online,progress,
        busy,address,writing,data,ack,result);
    wire [15:0] serial=view[559:544],ticket=view[607:592],digest=view[543:528];
    task send(input [15:0] op,input [15:0] arg,input [15:0] id);
        begin
            strobe=1;cmd=op;argument=arg;tag=id;@(negedge clk);strobe=0;
        end
    endtask
    task job(input [3:0] id);
        begin
            save=1;slot=id;@(negedge clk);save=0;
        end
    endtask
    task sector(input [16:0] addr,input write_enable);
        integer j;
        reg [15:0] checksum;
        begin
            if(!busy)$fatal(1,"Request refused");
            if(write_enable)for(j=0;j<16;j=j+1)begin
                if(address!=={addr,j[3:0]} || !writing || data!==payload[j*32+:32])
                    $fatal(1,"Write cursor %d",j);
                repeat(2)@(negedge clk);
                ack=1;@(negedge clk);ack=0;
            end
            checksum=0;
            for(j=0;j<16;j=j+1)begin
                if(address!=={addr,j[3:0]} || writing)$fatal(1,"Read cursor %d",j);
                result=payload[j*32+:32];
                checksum={checksum[12:0],checksum[15:13]}^result[15:0];
                checksum={checksum[12:0],checksum[15:13]}^result[31:16];
                ack=1;@(negedge clk);ack=0;
            end
            if(busy || digest!==checksum || view[511:0]!==payload ||
               {view[584],view[575:560]}!==addr)$fatal(1,"Sector readback failed");
        end
    endtask
    integer i;
    initial begin
        for(i=0;i<32;i=i+1)payload[16*i+:16]=i*1337+17;
        repeat(4)@(negedge clk);reset=0;
        if(online || calendar!==65535 || view[639:624]!==16'h4243 ||
           view[527:512]!==16'h0201)$fatal(1,"Invalid initial view");
        ready=0;
        send(16'hb100,0,0);
        ready=1;
        send(16'hb100,16'h0200,0); // suspended local memory
        send(16'hb100,16'h0a00,0); // save staging area
        send(16'hb100,16'h1800,0); // editor
        send(16'hb100,16'h0100,3); // stale sequence number
        if(busy || serial!=0)$fatal(1,"Unsafe probe write");
        send(16'hb100,16'h17ff,0);
        send(16'hb200,53,16'hbec2); // busy
        sector(17'h017ff,1);
        if(serial!=1 || mounted || progress!=40)$fatal(1,"Bad completion");
        send(16'hb200,4,16'h0000);
        send(16'hb200,3,16'hbec2);
        if(mounted)$fatal(1,"Bad mount arguments accepted");
        send(16'hb200,53,16'hbec2);
        send(16'hb200,1,16'hbec2);
        send(16'hb100,0,1);
        if(!mounted || prefs!=53 || busy)$fatal(1,"Disc changed after mount");
        send(16'hb103,16'hffff,1);
        sector(17'h1ffff,0);
        if(serial!=2)$fatal(1,"High bank read");
        send(16'hb201,16'h173b,0);
        if(!online || calendar!==16'h173b)$fatal(1,"No calendar");
        host.lease=2;
        repeat(3)@(negedge clk);
        if(online || calendar!==65535)$fatal(1,"Calendar did not expire");
        job(4);
        if(ticket!=1 || status!=1 || view[579:576]!=4)$fatal(1,"New ticket");
        job(0);
        job(5);
        send(16'hb202,1,16'h600d);
        if(status!=1 || ticket!=3)$fatal(1,"Old ticket acknowledged a new save");
        send(16'hb202,3,16'hdead);
        if(status!=3)$fatal(1,"Failed save accepted");
        job(5);
        send(16'hb202,4,16'h600d);
        if(status!=2)$fatal(1,"Success not delivered");
        $display("PASS mount guard, USB window, ticket ordering, calendar and upper bank");
        $finish;
    end
    initial begin #4000;$fatal(1,"Timeout");end
endmodule

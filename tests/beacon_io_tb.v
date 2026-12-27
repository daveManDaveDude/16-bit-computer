// The same framed UART bytes that tools.desk sends to the FTDI.
module beacon_io_tb;
    reg clk=0,reset=1,valid=0,apply=0,flush=0,terminal=0;
    reg [7:0] data;
    reg [1:0] mode=0;
    always #1 clk=~clk;
    wire [10:0] mx;
    wire [9:0] my;
    wire [15:0] keys,ok,errors;
    wire [7:0] code,high;
    wire cancel;
    wire [6:0] depth;
    beacon_io #(.TIMEOUT(240)) receiver(clk,reset,valid,data,apply,flush,mode,terminal,
        mx,my,keys,code,high,cancel,ok,errors,depth);
    integer cancels=0;
    always @(posedge clk)if(cancel)cancels<=cancels+1;
    integer f;
    task packet;
        integer size,i;
        begin
            size=$fgetc(f);
            if(size<=0)$fatal(1,"Missing input fixture");
            for(i=0;i<size;i=i+1)begin
                data=$fgetc(f);valid=1;
                @(negedge clk);
            end
            valid=0;@(negedge clk);
        end
    endtask
    task sample(input [10:0] x,input [9:0] y,input [7:0] buttons,input [7:0] ch);
        begin
            apply=1;
            @(posedge clk);
            if(mx!==x || my!==y || keys[7:0]!==buttons || code!==ch)
                $fatal(1,"Cursor %d %d keys %h char %h, expected %d %d %h %h",
                       mx,my,keys,code,x,y,buttons,ch);
            @(negedge clk);apply=0;
        end
    endtask
    integer k;
    initial begin
        f=$fopen("build/hd-reports.bin","rb");
        repeat(5)@(negedge clk);reset=0;
        // Quick click and release during a long drawing command. A letter
        // arriving on that same report must survive both pointer edges.
        packet();packet();packet();
        sample(1279,719,128,0);
        sample(218,192,0,0);
        sample(192,219,0,97);
        sample(192,219,0,8'hc0);
        sample(192,219,0,0);
        packet();packet();packet();
        if(errors!=3 || ok!=3)$fatal(1,"Malformed packet count");
        packet();
        sample(0,0,32,0);
        sample(0,0,32,8'hdb);
        repeat(241)@(negedge clk);
        sample(2047,1023,0,0);
        // A guest uses the same absolute coordinates in the old 4x format.
        mode=3;packet();
        if({high,keys[15:8]}!=57600 || depth!=0)$fatal(1,"Bad mapped corner");
        sample(1279,719,132,0);
        terminal=1;packet();sample(0,0,0,65);
        packet();sample(2047,1023,0,13);
        packet();sample(2047,1023,0,0);
        if(cancels!=1 || depth!=0)$fatal(1,"Cancel not out of band");
        terminal=0;mode=0;
        for(k=0;k<65;k=k+1)packet();
        if(depth!=64 || errors!=4)$fatal(1,"FIFO full");
        for(k=0;k<64;k=k+1)sample(2047,1023,0,32+k);
        packet();flush=1;@(negedge clk);flush=0;
        if(depth!=0)$fatal(1,"Stale letter on application switch");
        $display("PASS Beacon IO quick click, escaping, terminal, watchdog, FIFO and cancel");
        $finish;
    end
    initial begin #20000;$fatal(1,"Timeout");end
endmodule

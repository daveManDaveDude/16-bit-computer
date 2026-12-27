module sdram_tb;
    reg clk=0, reset=1, go=0, clear=0;
    always #5 clk=~clk;
    reg [20:0] addr;
    reg [3:0] mask;
    reg [31:0] data;
    wire done,ready,out,cke,cs,ras,cas,we;
    wire [10:0] a;
    wire [1:0] ba;
    wire [3:0] dqm;
    wire [31:0] dq,readback;
    wire [20:0] cursor,failure;
    wire [3:0] lanes;
    wire [31:0] expected,got,write_data;
    wire [1:0] pass;
    wire failed;
    reg damage=0;
    wire checking=pass!=3;
    memcheck #(.LAST(21'd511),.SCRATCH(21'd256)) check(clk,reset,clear,1'b0,
        pass,cursor,lanes,write_data,done && checking,
        readback ^ (damage && cursor==9 && pass==1 ? 32'h10 : 32'd0),failed,failure,got,expected);
    sdram dut(clk, reset,checking||go,ready,checking ? cursor : addr,checking ? lanes : mask,
        checking ? write_data : data,done,readback,out,cke,cs,ras,cas,we,a,ba,dqm,dq);
    sdr_chip chip(out,cke,cs,ras,cas,we,a,ba,dqm,dq);
    integer visits=0;
    task transfer(input [20:0] address,input [3:0] which,input [31:0] value);
        begin
            @(negedge clk);
            addr=address;mask=which;data=value;go=1;
            while(!ready)@(negedge clk);
            @(negedge clk);
            go=0;
            addr=~address;data=~value;mask=~which;
            while(!done)@(negedge clk);
            if(!which && readback!==value)$fatal(1,"Read [%h] got %h, wanted %h",address,readback,value);
            visits=visits+1;
        end
    endtask
    integer i,j;
    reg [31:0] value,other;
    reg [20:0] where;
    initial begin
        repeat(6)@(negedge clk);reset=0;
        wait(pass==3);
        if(failed || chip.reads!=512 || chip.writes!=1024)$fatal(1,"Startup sweep failed");
        for(i=0;i<512;i=i+1)if(chip.words[i]!==0)$fatal(1,"Nonzero boot RAM");
        for(i=0;i<4;i=i+1)begin
            transfer((i<<19),15,32'hbadc0ffe+i);
            transfer((i<<19)+21'h7ffff,15,32'h7711ba50+i);
        end
        for(i=0;i<4;i=i+1)begin
            transfer((i<<19),0,32'hbadc0ffe+i);
            transfer((i<<19)+21'h7ffff,0,32'h7711ba50+i);
        end
        for(i=1;i<=750;i=i+1)begin
            where=i*1783129;
            value=32'h7db2c226*i;
            other=32'hb45aff51^(i*79);
            transfer(where,15,value);
            transfer(where,1+(i%15),other);
            for(j=0;j<4;j=j+1)if(((1+(i%15))>>j)&1)value[j*8+:8]=other[j*8+:8];
            transfer(where,0,value);
        end
        transfer(100,15,32'hdeed1234);
        transfer(258,15,32'hfeedface);
        @(negedge clk);clear=1;@(negedge clk);clear=0;
        wait(pass==3);
        transfer(100,0,32'hdeed1234);
        transfer(258,0,0);
        repeat(1500)@(posedge clk);
        if(chip.refreshes<40)$fatal(1,"No refresh");
        $display("PASS SDRAM all banks, masks, %d transfers, %d refreshes and selective clear",visits,chip.refreshes);
        $finish;
    end
    // Independent error injection tests the address, expected, observed latches.
    wire [1:0] bad_pass;
    wire [20:0] bad_addr,first;
    wire [31:0] pattern,before_error,after_error;
    wire bad;
    wire [3:0] bad_mask;
    memcheck #(.LAST(21'd127)) inject(clk,reset,1'b0,1'b0,bad_pass,bad_addr,
        bad_mask,pattern,1'b1,{bad_addr[10:0],bad_addr}^32'ha53cf06d^
        (bad_addr>=23?32'h1000:32'h0),bad,first,after_error,before_error);
    initial begin
        wait(bad_pass==3);
        if(!bad || first!=23 || (after_error^before_error)!=32'h1000)
            $fatal(1,"Failed to isolate the first incorrect word");
    end
    initial begin #2000000;$fatal(1,"Timeout");end
endmodule

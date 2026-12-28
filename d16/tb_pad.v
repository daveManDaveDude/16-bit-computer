// Independent literal reports for the UART deframer. The full system bench
// drives the UART wire. Here, exercise the boundary cases at individual bytes.
module tb_pad;
    reg clk=0,reset=1,valid=0,swap=0;
    reg [7:0] data;
    wire [15:0] keys,mouse,good,bad;
    wire [7:0] warp,command;
    d16_pad #(.TIMEOUT(48)) pad(.*);
    always #1 clk=!clk;

    task send;
        input integer n;
        input [95:0] stream;
        integer i;
        begin
            valid=1;
            for(i=n-1;i>=0;i=i-1)begin
                data=stream[i*8+:8];
                @(negedge clk);
            end
            valid=0;
        end
    endtask
    task latch;
        input [15:0] mask,turn;
        input [7:0] map,action;
        begin
            swap=1;
            @(negedge clk);
            swap=0;
            if({keys,mouse,warp,command}!=={mask,turn,map,action})
                $fatal(1,"Unexpected controls %h %h %h %h",keys,mouse,warp,command);
        end
    endtask

    initial begin
        repeat(2)@(negedge clk);
        reset=0;
        send(12,96'hc0d6dbdcdbdddbdc0904c6c0);
        send(12,96'hc0d6dbdcdbdddbdc0904c6c0);
        send(9,72'hc0d60000000000f2c0);
        latch(16'hdbc0,-128,9,4);
        latch(0,0,0,0);
        send(9,72'hc0d6010000010085c0);
        latch(1,0,1,0);
        latch(1,0,0,0);
        send(9,72'hc0d60000000000f3c0); // checksum
        send(4,32'hc0d6dbc0);           // truncated escape
        send(5,40'hc0d6db12c0);         // unknown escape
        send(10,80'hc0d60000000000f200c0); // too long
        latch(1,0,0,0);
        repeat(49)@(negedge clk);
        latch(0,0,0,0);
        if(good!==4 || bad!==4)$fatal(1,"Wrong counts %d/%d",good,bad);
        send(8,64'hc0d6010000010085);
        swap=1;send(1,8'hc0);swap=0;
        latch(1,0,1,0);
        if(good!==5 || bad!==4)$fatal(1,"Lost report on frame boundary");
        $display("PASS. UART stuffing, taps, motion, commands, errors, timeout and frame boundary.");
        $finish;
    end
endmodule

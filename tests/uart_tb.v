module uart_tb;
    reg clk=0;
    always #1 clk=!clk;
    reg send=0;
    reg [7:0] value=0;
    wire tx,valid,busy;
    reg echo=1, manual=1;
    wire [7:0] rx;
    uart #(.PERIOD(32)) dut(clk,echo?tx:manual,tx,rx,valid,value,send,busy);
    integer count=0, n;
    always @(negedge clk)
        if(valid) begin
            if(!echo || rx !== count[7:0]) $fatal(1,"Unexpected UART byte %h at %d",rx,count);
            count=count+1;
        end
    initial begin
        echo=0;
        // Truncated start pulse, then a frame with no stop bit.
        repeat(8) @(negedge clk);
        manual=0; repeat(6) @(negedge clk);
        manual=1; repeat(64) @(negedge clk);
        manual=0; repeat(320) @(negedge clk);
        manual=1; repeat(64) @(negedge clk);
        echo=1;
        for(n=0;n<256;n=n+1) begin
            value=n;
            send=1;
            @(negedge clk);
            send=0;
            while(busy) @(negedge clk);
        end
        repeat(64) @(negedge clk);
        if(count!=256) $fatal(1,"Expected 256 bytes, got %d",count);
        $display("PASS full UART alphabet and framing");
        $finish;
    end
endmodule

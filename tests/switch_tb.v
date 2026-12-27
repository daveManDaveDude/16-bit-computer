// Walk every real watchdog tick. Omit the uneventful part of each field.
module switch_tb;
    reg clk=0, osc=0, reset=1, strobe=0;
    reg [15:0] command=0;
    reg [10:0] x=10;
    reg [9:0] y=720;
    wire [7:0] mode, elapsed;
    wire [11:0] meter;
    always #4 clk=!clk;
    always #11 osc=!osc;
    av_control dut(clk,reset,x,y,osc,strobe,command,30'h155aacc3,12'hf7b,mode,elapsed,meter);

    task send;
        input [15:0] code;
        begin
            @(negedge osc);
            command=code; strobe=1;
            @(negedge osc);
            strobe=0; command=0;
            repeat(7) @(negedge clk);
        end
    endtask
    task next_field;
        input [7:0] expected;
        begin
            @(negedge clk);
            x=0;
            @(negedge clk);
            x=10;
            if(mode!==expected)$fatal(1,"Video mode expected %h got %h",expected,mode);
        end
    endtask
    initial begin
        repeat(6) @(negedge clk);
        reset=0;
        next_field(0);
        send(16'had4e);
        if(mode!==0)$fatal(1,"Mid-field switch");
        next_field(8'h4e);
        send(16'hae01);
        if(meter!==12'hf4e)$fatal(1,"Wrong mode page");
        send(16'hae00);
        if(meter!==12'hf7b)$fatal(1,"Meter not restored");
        repeat(2699) next_field(8'h4e);
        next_field(0);
        send(16'had8e);
        next_field(8'h8e);
        repeat(2800) next_field(8'h8e);
        send(16'had0d);
        next_field(8'h0d);
        send(16'had00);
        next_field(0);
        $display("PASS mode changes only during blank, 2700-frame timeout, hold and release");
        $finish;
    end
endmodule

// All 256 x 256 adjacent video byte pairs, with all four blank control words.
module link_tb;
    reg clk=0;
    always #1 clk=!clk;
    reg [7:0] data=0;
    reg active=0;
    reg [1:0] ctrl=0;
    wire [9:0] symbol;
    tmds encoder(clk,data,active,ctrl,symbol);
    integer u,v,n=0;

    task drive(input enable, input [7:0] value);
        begin
            active=enable;
            data=value;
            ctrl=value[1:0];
            @(negedge clk);
            if (n>=2) $display("%03x",symbol);
            n=n+1;
        end
    endtask

    initial begin
        for (u=0;u<256;u=u+1) begin
            drive(0,u);
            for (v=0;v<256;v=v+1) begin
                drive(1,u);
                drive(1,v);
            end
        end
        drive(0,0);
        drive(0,0);
        $finish;
    end
endmodule

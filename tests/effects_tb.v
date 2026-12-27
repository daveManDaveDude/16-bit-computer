module effects_tb;
    reg clk=0,reset=1,trigger=0,sample=0;
    reg [15:0] effect=0;
    wire ready;
    wire signed [15:0] left,right;
    effects dut(clk,reset,trigger,effect,sample,ready,left,right);
    always #1 clk=!clk;
    reg [39:0] pcm [0:34999];
    integer i,k,d;
    initial begin
        $readmemh("build/effects.hex",pcm);
        repeat(4) @(negedge clk);
        reset=0;
        for(i=0;i<35000;i=i+1) begin
            if(i==0) begin
                // These IDs must not alias a voice.
                trigger=1;effect=0;@(negedge clk);
                effect=16'hffff;@(negedge clk);
                effect=16'h0102;@(negedge clk);
            end
            for(k=0;k<8;k=k+1) if(pcm[i][32+k]) begin
                trigger=1;
                effect=k+1;
                @(negedge clk);
            end
            trigger=0;
            sample=1;
            @(negedge clk);
            sample=0;
            d=0;
            while(!ready && d<100) begin
                @(negedge clk);
                d=d+1;
            end
            if(d!=89 || {left,right}!==pcm[i][31:0])
                $fatal(1,"PCM %d after %d cycles: %h %h expected %h",i,d,left,right,pcm[i][31:0]);
        end
        if({left,right}!==0)$fatal(1,"Output did not return to silence");
        $display("PASS 35,000 stereo samples from eight voices");
        $finish;
    end
endmodule

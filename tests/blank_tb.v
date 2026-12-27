// Test the complete blanking intervals across both vertical transitions.
// Mode changes and timer behaviour are exercised separately by switch_tb.
module blank_tb;
    reg clk=0,reset=1;
    always #1 clk=!clk;
    reg [10:0] h=0;
    reg [9:0] v=720;
    wire active=h<1280 && v<720;
    wire [11:0] activity;
    wire [29:0] symbols;
    reg [7:0] mode;
    av_stream output_stage(clk,reset,h,v,24'h1853e1,active,h>=1390 && h<1430,
                           v>=725 && v<730,mode,8'd0,1'b0,1'b0,16'd0,symbols,activity);
    integer fd,k,rows,profiles,j,x;
    reg [29:0] word;
    initial begin
        fd=$fopen("build/blank.hex","r");
        if(!fd || $fscanf(fd,"%d %d",profiles,rows)!=2) $fatal(1,"Invalid vector file");
        for(j=0;j<profiles;j=j+1) begin
            if($fscanf(fd,"%x",mode)!=1) $fatal(1,"Missing mode");
            reset=1;
            h=0;v=720;
            repeat(8) @(negedge clk);
            reset=0;
            for(k=0;k<rows*1650+4;k=k+1) begin
                x=(k-4)%1650;
                if(x>=1280) begin
                    if($fscanf(fd,"%x",word)!=1) $fatal(1,"Missing expected symbol");
                    if(symbols!==word)
                        $fatal(1,"Mode %h row %d x %d got %h, expected %h",
                              mode,(k-4)/1650,x,symbols,word);
                end
                h=k%1650;
                v=(720+k/1650)%750;
                @(negedge clk);
            end
        end
        $fclose(fd);
        $display("PASS %0d profiles, %0d three-lane blanking characters",profiles,profiles*rows*370);
        $finish;
    end
endmodule

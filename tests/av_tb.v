// Run three entire 720p fields. Check decoded RGB and control intervals
// here. Hand off 32 or 64 raw island words per line to the Python receiver.
module av_tb #(parameter [7:0] MODE=8'h8e);
    reg clk=0,osc=0,reset=1,fire=0;
    reg [15:0] command=0;
    always #4 clk=!clk;
    always #11 osc=!osc;
    wire [10:0] x;
    wire [9:0] y;
    wire de,hs,vs,tick;
    raster timing(clk,reset,x,y,de,hs,vs,tick);
    // Use the actual four-stage display datapath. A timing surrogate
    // could conceal a disagreement between pixel DE and the guards.
    reg [31:0] lists[0:511];
    reg [23:0] pixels[0:115199];
    reg [8:0] addr=0;
    reg writing=0,request=1;
    wire page,overrun,active,ho,vo;
    wire [23:0] rgb;
    wire [15:0] digest,refresh;
    wire [31:0] config_word=lists[{request,8'd255}];
    display screen(osc,writing,addr,lists[addr],request,config_word[7:0],config_word[9:8],
                   clk,reset,x,y,de,hs,vs,tick,page,overrun,rgb,active,ho,vo,digest,refresh);
    always @(negedge clk) if(!reset && x==0 && y==719)request=!request;
    wire [29:0] symbols;
    wire [11:0] meter;
    reg strobe=0;
    reg [15:0] control_word=0;
    av_link #(.START_MODE(MODE)) dut(clk,reset,x,y,rgb,active,ho,vo,osc,reset,fire,command,
                                      strobe,control_word,symbols,meter);

    task effect;
        input [15:0] code;
        begin
            @(negedge osc);
            fire=1;command=code;
            @(negedge osc);
            fire=0;command=16'hffff;
        end
    endtask
    initial begin
        wait(!reset);
        forever begin
            @(negedge clk);
            if(x==40) case(y)
                720: begin effect(1);@(negedge osc);effect(3);end
                0: effect(6);
                250: effect(7);
                600: effect(4);
            endcase
        end
    end
    function [7:0] decode;
        input [9:0] word;
        reg [7:0] q;
        begin
            q=word[7:0]^{8{word[9]}};
            decode={q[7:1]^q[6:0]^{7{!word[8]}},q[0]};
        end
    endfunction
    function [9:0] control;
        input v,h;
        begin
            case ({v,h})
                0:control=10'h354;
                1:control=10'h0ab;
                2:control=10'h154;
                3:control=10'h2ab;
            endcase
        end
    endfunction
    integer fd,cycle,h,v,line_no,frames,slot,tail;
    reg hori,vert,coming,seen_level;
    reg [29:0] expected;
    reg [23:0] colour;
    initial begin
        if(!$value$plusargs("FRAMES=%d",frames))frames=3;
        fd=$fopen("build/islands.hex","w");
        if(!fd)$fatal(1,"islands file");
        $readmemh("build/av-lists.hex",lists);
        $readmemh("build/av-pixels.hex",pixels);
        @(negedge osc);
        writing=1;
        repeat(512) begin
            @(negedge osc);
            addr=addr+1'b1;
        end
        writing=0;
        repeat(8) @(negedge clk);
        reset=0;
        seen_level=0;
        repeat(7) @(negedge clk);
        for(cycle=0;cycle<frames*1237500;cycle=cycle+1) begin
            @(negedge clk);
            h=cycle%1650;
            line_no=cycle/1650;
            v=(line_no+720)%750;
            hori=h>=1390 && h<1430;
            vert=MODE[2] && h>=1390 ? v>=724 && v<729 : v>=725 && v<730;
            slot=h+(MODE[3]?128:0);
            tail=MODE[0] || v==720 || v==721 || line_no%45==2 ? 1504 : 1472;
            coming=((v+1)%750)<720;
            if(meter[10:8]>0)seen_level=1;
            if(meter[11]!==1)$fatal(1,"Sound marker");
            if(h==1638 && meter[7:0]!==((line_no+1+(line_no/15)+1)&255))
                $fatal(1,"Sample count at line %d got %d",line_no,meter[7:0]);
            if(h<1280 && v<720) begin
                colour={decode(symbols[29:20]),decode(symbols[19:10]),decode(symbols[9:0])};
                if(overrun || page!==(1-(line_no/750)%2)) $fatal(1,"Page timing %d",page);
                if(colour!==pixels[page*57600+(v/4)*320+h/4])
                    $fatal(1,"RGB %d %d %h",h,v,colour);
            end else if(slot>=1440 && slot<tail) begin
                $fdisplay(fd,"%08h",symbols);
            end else begin
                expected={10'h354,10'h354,control(vert,hori)};
                if(slot>=1430 && slot<=1437)
                    expected={10'h0ab,10'h0ab,control(vert,hori)};
                if(slot==1438 || slot==1439 || slot==tail || slot==tail+1)
                    expected={10'h133,10'h133,vert?10'h163:10'h28e};
                if(h>=1640 && h<=1647 && coming)
                    expected={10'h354,10'h0ab,control(vert,hori)};
                if(h>=1648 && coming)
                    expected={10'h2cc,10'h133,10'h2cc};
                if(symbols!==expected)$fatal(1,"Control %d %d got %h expected %h",h,v,symbols,expected);
            end
            if(h==1649 && line_no%750==749) begin
                $display("AV field %d, %d visible colours checked",line_no/750+1,921600);
                $fflush();
            end
        end
        if(!seen_level)$fatal(1,"Expected nonzero audio");
        $fclose(fd);
        $display("PASS video and control characters");
        $finish;
    end
endmodule

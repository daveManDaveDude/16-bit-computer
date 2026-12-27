module video_tb;
    reg clk=0;
    always #5 clk=!clk;
    reg reset=1, requested=0, writing=0;
    reg [8:0] addr=0;
    reg [31:0] packet=0;
    reg [31:0] list[0:255];
    reg [15:0] pixels[0:57599];
    wire [10:0] x;
    wire [9:0] y;
    wire de,hs,vs,tick,page,overrun,active,ho,vo;
    wire [15:0] picture,refresh;
    wire [23:0] rgb;
    raster timing(clk,reset,x,y,de,hs,vs,tick);
    display monitor(clk,writing,addr,packet,requested,list[0][7:0],list[0][9:8],
        clk,reset,x,y,de,hs,vs,tick,page,overrun,rgb,active,ho,vo,picture,refresh);
    integer i, count=0, xp=0, yp=0, errors=0, cx=0, cy=720;
    wire [15:0] c = {rgb[23:19],rgb[15:10],rgb[7:3]};
    initial begin
        $readmemh("build/frame.hex",list);
        $readmemh("build/pixels.hex",pixels);
        repeat (2) @(negedge clk);
        for(i=0;i<list[0][7:0];i=i+1) begin
            writing=1; addr=256+i; packet=list[i+1];
            @(negedge clk);
        end
        writing=0;
        requested=1;
        repeat(3) @(negedge clk);
        reset=0;
        repeat(1250000) begin
            if (x !== cx || y !== cy || de !== (cx < 1280 && cy < 720) ||
                hs !== (cx >= 1390 && cx < 1430) || vs !== (cy >= 725 && cy < 730) ||
                tick !== (cx == 0 && cy == 720)) $fatal(1,"Raster error at %d,%d",cx,cy);
            cx=cx+1;
            if (cx==1650) begin cx=0; cy=(cy+1)%750; end
            @(negedge clk);
            if(active) begin
                if (!page || overrun) $fatal(1,"page missed or scanline overrun");
                if (c !== pixels[(yp/4)*320+xp/4]) begin
                    if(errors < 8) $display("Mismatch (%0d,%0d): %h vs %h",xp,yp,c,pixels[(yp/4)*320+xp/4]);
                    errors=errors+1;
                end
                count=count+1;
                xp=xp+1;
                if(xp==1280) begin xp=0; yp=yp+1; end
            end
            if(refresh==2) begin
                if(count != 921600 || errors) $fatal(1,"Active %0d, mismatches %0d",count,errors);
                $display("PASS %0d pixels, hash %h",count,picture);
                $finish;
            end
        end
        $fatal(1,"Missing frame");
    end
endmodule

// Compare the desktop, colour lookup, cursor, scanline buffer and actual
// SDRAM read sequence with the browser one pixel at a time.
module desktop_tb;
    reg sys=0,pixel=0,boot=1,reset=1;
    always #11 sys=~sys;
    always #4 pixel=~pixel;
    wire [10:0] x;
    wire [9:0] y;
    wire de,hs,vs,blank;
    raster timing(pixel,reset,x,y,de,hs,vs,blank);
    reg cfg=0,emit=0;
    reg [15:0] value;
    wire busy,overflow,late;
    wire [5:0] settings;
    wire [23:0] rgb;
    wire [3:0] pen;
    reg [10:0] mx;
    reg [9:0] my;
    reg [15:0] screen[0:5122];
    reg [31:0] expected[0:921599];
    reg [3:0] scene[0:57599];
    wire fetch,ack,ready;
    wire [20:0] addr;
    wire [31:0] data,pins;
    wire clk,cke,cs,ras,cas,we;
    wire [10:0] sa;
    wire [1:0] ba;
    wire [3:0] dqm;
    desktop desk(sys,boot,1'b0,cfg,emit,value,busy,overflow,settings,pixel,
                 reset,blank,1'b0,x,y,pen,1'b1,mx,my,rgb);
    underlay background(pixel,reset,x,y,1'b0,sys,!boot,fetch,addr,ack,data,pen,late);
    sdram mem(sys,boot,fetch,ready,addr,4'd0,32'd0,ack,data,clk,cke,cs,ras,cas,we,sa,ba,dqm,pins);
    sdr_chip chip(clk,cke,cs,ras,cas,we,sa,ba,dqm,pins);
    integer f,i,j,k;
    string name;
    task send(input bit command,input [15:0] word);
        begin
            @(negedge sys);
            while(busy)@(negedge sys);
            cfg=command;emit=!command;value=word;
        end
    endtask
    initial begin
        if(!$value$plusargs("scene=%s",name))name="desktop";
        f=$fopen({"build/beacon-",name,".cells"},"rb");
        if(!f || $fread(screen,f)!=10246)$fatal(1,"Missing screen fixture");
        $fclose(f);
        f=$fopen({"build/beacon-",name,".rgba"},"rb");
        if(!f || $fread(expected,f)!=3686400)$fatal(1,"Missing raster fixture");
        $fclose(f);
        // Eight neighbouring four-bit pixels per SDR word, lowest nibble first.
        $readmemh("build/wallpaper.hex",scene);
        for(i=0;i<7200;i=i+1)for(j=0;j<8;j=j+1)
            chip.words[32768+i][4*j+:4]=scene[i*8+j];
        mx=screen[1];my=screen[2];
        repeat(4)@(negedge sys);boot=0;
        send(1,16'hc000+screen[0]);
        send(1,16'h8000);
        send(1,16'hb3ff); // Clear 128 columns by 40 rows.
        send(0,16'h0000);
        @(negedge sys);emit=0;
        send(1,16'h8000);
        for(k=0;k<5120;k=k+1)send(0,screen[3+k]);
        @(negedge sys);emit=0;
        repeat(4)@(negedge pixel);reset=0;
    end
    integer count=0;
    always @(negedge pixel)begin
        if(!reset && y<720 && x>=4 && x<1284)begin
            if((y*1280+x-4)!=count)$fatal(1,"Scan order");
            if(rgb!==expected[count][31:8])
                $fatal(1,"Pixel (%d,%d) got %h expected %h",x-4,y,rgb,expected[count][31:8]);
            count=count+1;
            if(count==921600)begin
                if(overflow || late || chip.reads!=7200 || chip.writes!=0 || settings!=screen[0])
                    $fatal(1,"Video underflow, overrun or SDR error");
                $display("PASS %s, 921600 pixels, 7200 reads, %d refreshes",name,chip.refreshes);
                $finish;
            end
        end
    end
    initial begin #15000000;$fatal(1,"Raster timeout");end
endmodule

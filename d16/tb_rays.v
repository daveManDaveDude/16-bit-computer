module tb_rays;
    reg clk=0,reset=1,we=0,launch=0,cull=0,query=0;
    reg [10:0] wr;
    reg [63:0] line;
    reg [11:0] count;
    reg signed [15:0] ox,oy,rx,ry;
    reg [5:0] index;
    wire done;
    wire [6:0] hits;
    wire [15:0] id;
    wire [14:0] depth;
    wire [13:0] u;
    `ifdef RESIDENT
    reg [3:0] zone=0;
    integer groups=0, full=0, visits=0, baseline=0;
    wire pixel=clk;
    wire refill=1'b0;
    wire [12:0] refill_at=0;
    wire [14:0] icon_addr=0,art_addr=0;
    wire [26:0] restore=0;
    wire [3:0] texel,icon;
    `endif
    d16_rays uut(.*);
    initial begin #15000000; $fatal(1,"Ray test stalled");end
    always #1 clk=!clk;
    integer fd,mode,expect_n,expect_v,i,j,tmp,aa,bb,cc,checked=0;
    initial begin
        `ifdef RESIDENT
        `ifdef SYNTHETIC_DEPTH
        fd=$fopen("build/depth-rays.txt","r");
        `else
        fd=$fopen("build/dock/rays.txt","r");
        `endif
        `else
        fd=$fopen("build/d16/rays.txt","r");
        `endif
        repeat(4)@(negedge clk);
        reset=0;
        while($fscanf(fd,"%d%d%d%d%d%d%d%d",mode,count,ox,oy,rx,ry,expect_n,expect_v)==8)begin
            if(mode==3) begin
                for(i=0;i<count;i=i+1)begin
                    we=1;wr=i;
                    tmp=$fscanf(fd,"%h",line);
                    @(negedge clk);
                end
                we=0;
            end else begin
                query=mode==1;
                cull=mode==2;
                `ifdef RESIDENT
                if(mode==2)zone=0;
                if(mode>=8)begin
                    zone=mode[3:0];
                    cull=1;
                end
                `endif
                launch=1;
                @(negedge clk);launch=0;
                while(!done)@(negedge clk);
                `ifdef RESIDENT
                if(mode==2)full=expect_v;
                if(mode>=8)begin
                    if(^uut.visible===1'bx || uut.visible>full)$fatal(1,"bad section length");
                    groups=groups+1;
                    visits=visits+uut.visible*40;
                    baseline=baseline+full*40;
                end
                `endif
                if(hits!==expect_n || (expect_v>=0 && uut.visible!==expect_v))
                    $fatal(1,"bad result count %d != %d visible %d != %d",hits,expect_n,uut.visible,expect_v);
                for(j=0;j<hits;j=j+1)begin
                    index=j;
                    tmp=$fscanf(fd,"%d%d%d",aa,bb,cc);
                    @(negedge clk);
                    if(id!==aa || depth!==bb || u!==cc)
                        $fatal(1,"hit %d %h/%d/%d != %h/%d/%d",j,id,depth,u,aa,bb,cc);
                    checked=checked+1;
                end
            end
        end
        `ifdef RESIDENT
        `ifdef SYNTHETIC_DEPTH
        if(checked!=270)$fatal(1,"missing synthetic intersections");
        `else
        if(groups!=72 || visits==0 || visits>=baseline)$fatal(1,"section test missing");
        $display("Sections passed. %0d groups, %0d out of %0d segment visits.",groups,visits,baseline);
        `endif
        `endif
        if(checked<100)$fatal(1,"test input not loaded");
        $display("Rays passed. %0d exact id, depth, U tuples.",checked);
        $finish;
    end
endmodule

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
    d16_rays uut(.*);
    always #1 clk=!clk;
    integer fd,mode,expect_n,expect_v,i,j,tmp,aa,bb,cc,checked=0;
    initial begin
        fd=$fopen("build/d16/rays.txt","r");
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
                launch=1;
                @(negedge clk);launch=0;
                while(!done)@(negedge clk);
                if(hits!==expect_n || uut.visible!==expect_v)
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
        if(checked<100)$fatal(1,"test input not loaded");
        $display("Rays passed. %0d exact id, depth, U tuples.",checked);
        $finish;
    end
endmodule

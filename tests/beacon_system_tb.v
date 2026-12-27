// Compare the loader, real Glimmer supervisor, Forge and the binary it
// compiled to the ISA model. The SDRAM chip is tested in sdram_tb. Here
// we deliberately vary the transaction latency and every SHOW wait.
module beacon_system_tb;
    reg clk=0,boot=1,mounted=0,page=0,ack=0;
    always #1 clk=~clk;
    reg [1:0] pass=3;
    reg [15:0] result;
    reg [10:0] mx=2047;
    reg [9:0] my=1023;
    reg [15:0] controls=0;
    reg [7:0] character=0;
    wire mem,writing,request,guest_frame,cmd,emit,busy,overflow,save,halted;
    wire clear_scratch,clear_heap,swap,retire,excess;
    wire [21:0] location;
    wire [15:0] data,a,x,ir;
    wire [13:0] pc;
    wire [4:0] sp,rp;
    wire [1:0] mode;
    reg [11:0] probe=0;
    beacon_system dut(
        .clk(clk),.boot(boot),.pass(pass),.failed(1'b0),
        .clear_scratch(clear_scratch),.clear_heap(clear_heap),
        .mem(mem),.location(location),.writing(writing),.data(data),
        .ack(ack),.result(result),.controls(controls),.character(character),
        .point_high(8'd0),.mx(mx),.my(my),.cancel(1'b0),
        .mode(mode),.mounted(mounted),.initial_prefs(6'd0),.save_status(4'd0),
        .save(save),.calendar(16'h111c),.online(1'b1),.progress(6'd0),
        .desktop_cmd(cmd),.desktop_put(emit),.blitting(busy),
        .page(page),.request(request),.guest_frame(guest_frame),
        .inspect(probe),.pc(pc),.a(a),.x(x),.ir(ir),.sp(sp),.rp(rp),
        .swap(swap),.retire(retire),.excess(excess));
    desktop gfx(.sys(clk),.boot(boot),.target_page(!request),.command(cmd),
        .emit(emit),.value(a),.busy(busy),.overflow(overflow),
        .pixel(1'b0),.reset(1'b0),.blank(1'b0),.page(page),
        .x(11'd0),.y(10'd0),.sea(4'd0),.mounted(mounted),.mx(mx),.my(my));

    reg [15:0] ram[0:4194303],expected[0:9215];
    reg [79:0] record;
    integer trace,pages,f,tally=0,frames=0,latency=0,wait_page=0,cycles=0;
    integer clears=0,reads=0,writes=0,i,j,n,base;
    reg [3:0] seen=0;
    initial begin
        trace=$fopen("build/beacon-cpu-trace.bin","rb");
        pages=$fopen("build/beacon-cpu-pages.bin","rb");
        f=$fopen("build/beacon-cpu-begin.bin","rb");
        if($fread(ram,f)!=8388608 || !trace || !pages)$fatal(1,"Missing ISA fixtures");
        $fclose(f);
        repeat(5)@(negedge clk);
        boot=0;
    end
    always @(negedge clk) if(!boot)begin
        cycles=cycles+1;
        if(cycles>6000000)$fatal(1,"CPU timeout %d instructions PC %h",tally,pc);
        probe=probe+1'b1;
        ack=0;
        if(mem)begin
            if(!latency)latency=2+(cycles%7);
            latency=latency-1;
            if(latency==0)begin
                if(writing)begin
                    ram[location]=data;
                    writes=writes+1;
                end else begin
                    result=ram[location];
                    reads=reads+1;
                end
                ack=1;
            end
        end
        if(clear_scratch || clear_heap)begin
            if(mem || (clears==0 && !clear_scratch) || (clears==1 && !clear_heap))
                $fatal(1,"Incorrect SDRAM clear");
            // The initial image already has a zero compiler workspace.
            if(clear_heap)for(i=3145728;i<4194304;i=i+1)ram[i]=0;
            clears=clears+1;
            pass=2;
        end else if(cycles%17==0)pass=3;
        if(request!=page)begin
            wait_page=wait_page+1;
            if(wait_page==11+frames)begin
                page=request;
                wait_page=0;
                mx=2047;my=1023;controls=0;character=0;
                case(frames)
                    1:begin mx=0;my=0;character=25;end
                    2:begin mx=120;my=176;controls=128;end
                    3:begin mx=120;my=176;end
                    4:character=12;
                endcase
            end
        end
    end
    always @(posedge clk) if(!boot)begin
        if(overflow || excess || save)$fatal(1,"Spurious output at PC %h",pc);
        if(retire)begin
            if($fread(record,trace)!=10)$fatal(1,"Extra retirement at %d",tally);
            if({2'b0,pc,ir,a,x,4'b0,mode,rp,sp}!==record)
                $fatal(1,"Retire %d frame %d PC IR A X MRP,SP: got %h want %h",tally,frames,
                    {2'b0,pc,ir,a,x,4'b0,mode,rp,sp},record);
            seen[mode]=1;
            tally=tally+1;
        end
        if(swap)begin
            if(guest_frame || !retire || mode!=0 || ir!=2)$fatal(1,"Unexpected swap");
            if($fread(expected,pages)!=18432)$fatal(1,"Missing screen or work RAM");
            base=page ? 5120 : 0;
            for(j=0;j<5120;j=j+1)
                if(gfx.cells[base+j]!==expected[j])
                    $fatal(1,"Frame %d cell %d: %h != %h",frames,j,gfx.cells[base+j],expected[j]);
            for(j=0;j<4096;j=j+1)
                if(dut.ram[j]!==expected[5120+j])
                    $fatal(1,"Frame %d local %d: %h != %h",frames,j,dut.ram[j],expected[5120+j]);
            mounted<=1;
            frames=frames+1;
            if(frames==8)begin
                if(clears!=2 || seen!=7 || $fgetc(trace)!=-1 || $fgetc(pages)!=-1)
                    $fatal(1,"Incomplete task or trace");
                f=$fopen("build/beacon-cpu-end.bin","rb");
                for(base=0;base<4194304;base=base+8192)begin
                    n=$fread(expected,f,0,8192);
                    if(n!=16384)$fatal(1,"Incomplete SDRAM image");
                    for(j=0;j<8192;j=j+1)if(ram[base+j]!==expected[j])
                        $fatal(1,"SDRAM %h: %h != %h",base+j,ram[base+j],expected[j]);
                end
                $display("PASS Beacon system %0d retirements, %0d frames, %0d reads, %0d writes, 8 MiB",
                    tally,frames,reads,writes);
                $finish;
            end
        end
    end
endmodule

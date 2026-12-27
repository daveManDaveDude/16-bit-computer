// Reference vectors are one line per committed instruction. Include the
// external bus effects and wait several clocks before accepting each SHOW.
module core_tb;
    reg clk=0, reset=1, accepted=0;
    always #5 clk = !clk;
    reg [15:0] rom [0:16383], ram [0:4095];
    reg [15:0] rom_q, ram_q, keys, aux, ticks=0;
    wire [15:0] ir, a, x, left;
    wire [13:0] pc, rom_addr, link;
    wire [11:0] ram_addr;
    wire [4:0] sp,rp;
    wire [1:0] phase;
    wire halted, store, present, put, sfx, send, retire;
    g16 cpu(clk,reset,1'b1,rom_addr,rom_q,ram_addr,ram_q,store,keys,ticks,aux,
            accepted,present,put,sfx,send,pc,a,x,sp,rp,halted,ir,phase,retire,left,link);
    always @(posedge clk) begin
        rom_q <= rom[rom_addr];
        ram_q <= ram[ram_addr];
        if (store) ram[ram_addr] <= a;
        if (present && retire) ticks <= ticks + 1;
    end

    integer f, n, i, count=0, stall;
    reg [15:0] exp_pc, exp_a, exp_x, exp_sp, exp_rp, exp_ir, exp_ticks;
    reg [15:0] exp_effects, exp_data, exp_addr, exp_halt;
    initial begin
        $readmemh("build/case.hex",rom);
        for(i=0;i<4096;i=i+1) ram[i]=0;
        f=$fopen("build/case.trace","r");
        if (!f) $fatal(1, "Missing vectors");
        repeat (3) @(negedge clk);
        reset=0;
        while (!$feof(f)) begin
            n=$fscanf(f,"%h %h %h %h %h %h %h %h %h %h %h %h %h\n",
                keys,aux,exp_ir,exp_effects,exp_data,exp_addr,
                exp_pc,exp_a,exp_x,exp_sp,exp_rp,exp_ticks,exp_halt);
            if(n != 13) $fatal(1, "Bad reference vector %0d",count);
            repeat(2) @(negedge clk);
            if (present) begin
                for (stall=0;stall<5;stall=stall+1) begin
                    if (retire || store || put || sfx || send || !present || ir!==16'd2)
                        $fatal(1,"Side effect while waiting for blank");
                    @(negedge clk);
                end
                accepted=1;
                #1;
            end
            if(!retire || ir!==exp_ir || {store,present,put,sfx,send}!==exp_effects[4:0]
               || (store && ram_addr!==exp_addr[11:0]) || a!==exp_data)
                $fatal(1,"Issue mismatch #%0d pc %h ir %h want %h a %h addr %h",
                       count,pc,ir,exp_ir,a,ram_addr);
            @(negedge clk);
            accepted=0;
            if (pc!==exp_pc[13:0] || a!==exp_a || x!==exp_x || sp!==exp_sp[4:0]
                || rp!==exp_rp[4:0] || ticks!==exp_ticks || halted!==exp_halt[0])
                $fatal(1,"State mismatch #%0d ir %h pc %h/%h a %h/%h x %h/%h sp %h rp %h",
                    count,exp_ir,pc,exp_pc,a,exp_a,x,exp_x,sp,rp);
            count=count+1;
        end
        $display("RTL matched %0d retirements",count);
        $finish;
    end
endmodule

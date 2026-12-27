// Use the production computer and an immediately responding page consumer.
// This keeps the three CPU phases and CDC handshake, omitting wall-clock blank.
module endurance_tb;
    reg clk=0, reset=1;
    always #1 clk=!clk;
    reg [15:0] controls=0, aux=0;
    wire page, list_write, halted, retire, swap, sfx, excess;
    wire [8:0] list_addr;
    wire [31:0] list_data;
    wire [7:0] objects;
    wire [1:0] phase, style;
    wire [13:0] pc;
    wire [15:0] a,x,ir,ticks,keys,sound,port,cost;
    wire [4:0] sp,rp;
    computer dut(.clk(clk),.reset(reset),.enable(1'b1),.controls(controls),.aux(aux),
        .page(page),.request(page),.list_write(list_write),.list_addr(list_addr),.list_data(list_data),
        .count(objects),.mode(style),.inspect(12'b0),.pc(pc),.a(a),.x(x),.ir(ir),.sp(sp),.rp(rp),
        .phase(phase),.halted(halted),.retire(retire),.swap(swap),.audio_write(sfx),.sound(sound),
        .ticks(ticks),.keys(keys),.frame_cost(cost),.port_out(port),.excess(excess),
        .loading(1'b0),.upload(1'b0),.upload_addr(14'd0),.upload_data(16'd0));

    reg [15:0] row [0:4717];
    integer i, n, fd, job, frames, expected_steps;
    integer drawn=0, events=0, total=0, elapsed=0;
    string path;
    always @(posedge clk) begin
        if (retire) begin
            elapsed=elapsed+1;
            total=total+1;
            if (elapsed>150000 || keys!==row[1]) $fatal(1,"Input or budget at %0d, PC %h",job,pc);
        end
        if (halted || excess) $fatal(1,"Halt or invalid list at frame %d",job);
        if (list_write) begin
            if (drawn>=row[11] || list_data!=={row[4177+drawn],row[4176+drawn]} ||
                    list_addr[7:0]!==drawn[8:1] || list_addr[8]===page)
                $fatal(1,"Display list at frame %d word %d",job,drawn);
            drawn=drawn+2;
        end
        if (sfx) begin
            if (events>=row[15] || a!==row[4686+events]) $fatal(1,"SFX at frame %d",job);
            events=events+1;
        end
    end
    initial begin
        if (!$value$plusargs("FILE=%s",path) || !$value$plusargs("FRAMES=%d",frames) ||
            !$value$plusargs("STEPS=%d",expected_steps)) $fatal(1,"Need trace, frame and step count");
        fd=$fopen(path,"rb");
        if (!fd) $fatal(1,"Unable to open trace");
        repeat(3) @(negedge clk);
        reset=0;
        for (job=1; job<=frames; job=job+1) begin
            n=$fread(row,fd);
            if (n!=9436) $fatal(1,"Short vector %0d at frame %0d",n,job);
            aux=row[2];
            controls=row[3];
            // The rising edge acknowledging SHOW commits the completed frame.
            wait(swap);
            @(posedge clk);
            @(negedge clk);
            if (phase!==0 || pc!==row[4] || a!==row[5] || x!==row[6] || sp!==row[7] ||
                rp!==row[8] || sound!==row[9] || port!==row[10] || ticks!==row[0] ||
                keys!==row[3] || style!==row[10][1:0] || {objects,1'b0}!==row[11] ||
                cost!==row[12] || elapsed!=={row[13],row[12]} || drawn!=row[11] || events!=row[15])
                $fatal(1,"Frame %0d PC=%h steps=%0d DRAW=%0d SFX=%0d",job,pc,elapsed,drawn,events);
            for (i=0;i<4096;i=i+1)
                if (dut.ram[i]!==row[16+i]) $fatal(1,"Frame %d RAM[%h]",job,i);
            for (i=0;i<32;i=i+1) begin
                if (dut.cpu.stack[i]!==row[4112+i]) $fatal(1,"Frame %d stack[%d]",job,i);
                if (dut.cpu.returns[i]!==row[4144+i]) $fatal(1,"Frame %d return[%d]",job,i);
            end
            drawn=0;
            elapsed=0;
            events=0;
            repeat(2) @(negedge clk);
            if (ir!==row[14] || phase!==2) $fatal(1,"Next fetch at frame %d",job);
            if (job%250==0) begin
                $display("RTL %s %0d/%0d frames",path,job,frames);
                $fflush();
            end
        end
        $fclose(fd);
        if (total!==expected_steps) $fatal(1,"Wrong total instruction count");
        $display("PASS RTL %s %0d retirements",path,total);
        $finish;
    end
endmodule

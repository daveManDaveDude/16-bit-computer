// Alternate forge_tb attachment. These commands target the actual cartridge
// RAM and sector cache through the word bus on the device side of the TAP.
reg valid_command=0;
reg [15:0] command=0, receipt=0, check=0;
reg [511:0] payload=0;
wire [639:0] view;
wire loading,upload,disk,stall,stopped,front_page;
wire [13:0] upload_addr;
wire [15:0] upload_data,echo,reply,port;
wire [7:0] status=view[615:608];
wire [15:0] serial=view[527:512];
wire [15:0] checksum=view[543:528];
wire [23:0] base={view[562:544],5'h0};
assign halted=status==4;

workshop adapter(clk,reset,valid_command,command,receipt,check,payload,
    view,loading,upload,upload_addr,upload_data,echo,
    retire,send,ir,a,stopped,disk,stall,reply);
computer computer_under_test(.clk(clk),.reset(reset || loading),.enable(!stall),
    .controls(16'b0),.aux(disk ? reply : 16'h4321),.page(front_page),.request(front_page),
    .inspect(12'd0),.pc(pc),.a(a),.sp(sp),.rp(rp),.ir(ir),.halted(stopped),
    .retire(retire),.port_out(port),.loading(loading),.upload(upload),
    .upload_addr(upload_addr),.upload_data(upload_data),.readback(echo),.send(send));

task issue(input [15:0] code, input [15:0] id, input [15:0] verify);
    begin
        @(negedge clk);
        command=code;
        receipt=id;
        check=verify;
        valid_command=1;
        @(negedge clk);
        valid_command=0;
    end
endtask

function automatic [15:0] digest(input [511:0] data);
    reg [15:0] h;
    integer n;
    begin
        h=0;
        for (n=0;n<32;n=n+1) h={h[12:0],h[15:13]} ^ data[n*16 +: 16];
        digest=h;
    end
endfunction

integer slot,j,reads=0,writes=0;
reg [15:0] prior;
reg [31:0] running=0;
always @(posedge clk) begin
    if (status==5) $fatal(1,"Disk controller rejected CPU operation %h at %h",ir,pc);
    if (retire) begin
        if (stall || loading) $fatal(1,"Retirement during transfer");
        if (running) count=count+1;
    end
end

initial begin
    wait(!reset);
    if (view[639:624]!==16'h4616 || status!==0) $fatal(1,"Wrong workshop signature");
    issue(16'h6e10,0,0);
    if (loading) $fatal(1,"Unguarded cartridge load");
    issue(16'h6e10,16'h474e,16'h1616);
    if (!loading || status!==1) $fatal(1,"Not in cartridge loader");

    // A normal program must keep its own port semantics even with the
    // cache present. Run INPUT, OUT and HALT before uploading Forge.
    payload={464'b0,16'h0001,16'h0022,16'h0021};
    issue(16'h7000,serial,0);
    wait(status==1);
    if (view[511:0]!==payload) $fatal(1,"First page readback");
    issue(16'h6e11,serial,0);
    wait(stopped);
    if (port!==16'h4321 || disk || stall) $fatal(1,"Ordinary I/O changed");

    issue(16'h6e10,16'h474e,16'h1616);
    for (slot=0;slot<(1 << (view[623:616]-5));slot=slot+1) begin
        for (j=0;j<32;j=j+1) payload[j*16 +: 16]=rom[slot*32+j];
        prior=serial;
        issue(16'h7000+slot,prior,0);
        wait(status==1);
        if (serial==prior || base!==slot*32 || view[511:0]!==payload || checksum!==digest(payload))
            $fatal(1,"ROM mismatch at sector %d",slot);
    end
    payload=0;
    issue(16'h8000,serial,0);
    wait(status==1);
    if (view[15:0]!==rom[0]) $fatal(1,"Independent readback of address 0 failed");

    running=1;
    issue(16'h6e12,serial,0);
    while (!halted) begin
        wait(status==2 || status==3 || halted);
        if (status==2) begin
            for (j=0;j<32;j=j+1) payload[j*16 +: 16]=fetch(base+j);
            if (reads==0) begin
                prior=serial;
                issue(16'h9001,serial+1,digest(payload));
                if (status!==2 || serial!==prior) $fatal(1,"Stale sector accepted");
                issue(16'h9001,serial,~digest(payload));
                wait(status==2);
                if (serial==prior) $fatal(1,"Did not retry corrupt transfer");
            end
            issue(16'h9001,serial,digest(payload));
            reads=reads+1;
        end else if (status==3) begin
            if (checksum!==digest(view[511:0]) || base[23:21]==0)
                $fatal(1,"Invalid writeback %h",base);
            if (writes==0) begin
                issue(16'h9002,serial,~checksum);
                if (status!==3) $fatal(1,"Bad acknowledgement accepted");
            end
            for (j=0;j<32;j=j+1) record(base+j,view[j*16 +: 16]);
            issue(16'h9002,serial,checksum);
            writes=writes+1;
        end
    end
    if (view[607:576]!==count || !writes || !reads)
        $fatal(1,"Incorrect retirement count or missing disk traffic");
    $display("Workshop ROM readback and cache passed, %0d reads, %0d writes",reads,writes);
end

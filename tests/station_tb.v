// Shorten just the immutable boot region for faults and interrupted saves.
// WORDS=98304 runs the complete 384 KiB transfer and checks every SDRAM word.
module station_tb #(parameter WORDS=8);
    reg clk=0,reset=1,ready=0,strobe=0,save=0;
    reg [5:0] settings=0;
    reg [3:0] file_id=1;
    reg [15:0] cmd,argument,tag;
    reg [511:0] payload;
    reg [31:0] result;
    wire [639:0] view;
    wire [20:0] location;
    wire [15:0] calendar;
    wire [31:0] data;
    wire [5:0] prefs,progress;
    wire [3:0] status;
    wire cs,sck,mosi,miso,mounted,online,request,writing;
    reg ack=0;
    local_disc #(.PREF_CLOCKS(200),.POLL_LIMIT(20),.SYSTEM_WORDS(WORDS)) dut(
        cs,sck,mosi,miso,clk,reset,ready,strobe,cmd,argument,tag,payload,2'd3,1'b0,
        2'd0,settings,save,file_id,view,mounted,prefs,calendar,status,online,progress,
        request,location,writing,data,ack,result);
    nor_chip nor1(cs,sck,mosi,miso);
    always #1 clk=~clk;
    reg [31:0] memory[0:'h17fff];
    integer cycles=0,waited=0,n=0,i,file,nbytes,slot,k,len,base;
    always @(negedge clk)begin
        cycles=cycles+1;
        ack=0;
        if(request)begin
            waited=waited+1;
            if(waited==4+cycles%4 || waited>7)begin
                if(location>='h18000)$fatal(1,"Outside disc SDRAM %h",location);
                waited=0;
                ack=1;
                if(writing)begin
                    if(mounted)$fatal(1,"USB wrote to a mounted disc");
                    if(location<WORDS)begin
                        i='h100000+4*location;
                        if(data!=={nor1.cells[i],nor1.cells[i+1],nor1.cells[i+2],nor1.cells[i+3]})
                            $fatal(1,"Mismatch at %h",location);
                        n=n+1;
                    end
                    memory[location]=data;
                end else result=memory[location];
            end
        end
        if(cycles>39000000)$fatal(1,"Timeout, state %d progress %d",dut.state,progress);
    end
    task reboot;
        begin
            reset=1;ready=0;n=0;settings=0;
            repeat(10)@(negedge clk);
            reset=0;
            repeat(4)@(negedge clk);
            if(!cs || mounted)$fatal(1,"Read before RAM ready");
            ready=1;
            wait(mounted || progress>=60);
            @(negedge clk);
            if(mounted && (n!=WORDS || !online || calendar!=65535))$fatal(1,"Incomplete mount");
            settings=prefs;
        end
    endtask
    task persist(input [3:0] number,input [3:0] expected);
        begin
            // wait(status!=1) can return immediately after a rising edge.
            // Hold every subsequent request across its own rising edge.
            @(negedge clk);
            file_id=number;save=1;
            @(negedge clk);save=0;
            if(number<=8 && status!==1)$fatal(1,"Missed request for slot %d",number);
            wait(status!=1);
            if(status!==expected || nor1.wel)$fatal(1,"Save result %d want %d",status,expected);
        end
    endtask
    task send(input [15:0] op);
        begin
            strobe=1;cmd=op;argument=0;tag=0;payload='1;
            @(negedge clk);strobe=0;
            repeat(2)@(negedge clk);
        end
    endtask
    initial begin
        file=$fopen(WORDS==8 ? "build/station-short.bin" : "build/station-full.bin","rb");
        if(!file)$fatal(1,"Missing disc");
        nbytes=$fread(nor1.cells,file,'h100000,WORDS*4+8);
        $fclose(file);
        if(nbytes!=WORDS*4+8)$fatal(1,"Bad size %0d",nbytes);
        reboot();
        if(!mounted || nor1.pages || nor1.erases)$fatal(1,"Boot failed, progress %d",progress);
        $display("PASS %0d words of system flash to SDRAM, %0d cycles, no PC",n,cycles);
        if(WORDS!=8)$finish;
        send(16'hb100);send(16'hb201);
        if(request || calendar!=65535 || view[559:544]!=0)$fatal(1,"Host changed volume");
        send(16'hb102);
        wait(!request);@(negedge clk);
        if(view[559:544]!=1 || view[31:0]!==memory[0])
            $fatal(1,"Read-only debugger %h %h != %h",view[559:544],view[31:0],memory[0]);
        nor1.jedec=0;
        reboot();
        if(mounted || progress!=60)$fatal(1,"Unknown chip");
        nor1.jedec='h0b4017;
        nor1.cells['h100002]=nor1.cells['h100002]^1;
        reboot();
        if(mounted || progress!=61)$fatal(1,"Corrupt system accepted");
        nor1.cells['h100002]=nor1.cells['h100002]^1;
        reboot();
        if(!mounted)$fatal(1,"Restart");
        persist(9,3);
        nor1.protected_area=1;persist(1,3);nor1.protected_area=0;
        nor1.refuse=1;persist(1,3);nor1.refuse=0;
        if(nor1.pages || nor1.erases)$fatal(1,"Wrote protected data");
        settings=6;repeat(60)@(negedge clk);settings=5;
        wait(prefs==5);
        if(nor1.pages!=1 || nor1.erases!=1)$fatal(1,"Preference debounce");
        reboot();
        if(prefs!=5)$fatal(1,"Preferences lost");
        for(i=0;i<4096;i=i+1)memory['ha000+i]=0;
        memory['ha000]=32'h00410004; // A.gl with three characters
        memory['ha001]=32'h0067002e;
        memory['ha002]=32'h0000006c;
        memory['ha010]=32'h00420041;
        memory['ha011]=32'h00000043;
        memory['ha020]='h6666;
        persist(8,2);
        if(nor1.pages!=66 || nor1.erases!=6)$fatal(1,"Expected 64 data pages + commit");
        reboot();
        if(memory['h17010]!=='h00420041 || memory['h17020]!==0)$fatal(1,"Saved file lost or tail leaked");
        memory['ha010]='h00420044;
        file_id=8;save=1;@(negedge clk);save=0;
        wait(nor1.pages==71 && nor1.wip==0 && cs);
        reboot();
        if(memory['h17010]!=='h00420041 || !mounted)$fatal(1,"Interrupted save replaced good file");
        persist(8,2);
        reboot();
        if(memory['h17010]!=='h00420044)$fatal(1,"Newer file ignored");
        nor1.cells['h289041]=nor1.cells['h289041]^1;
        reboot();
        if(memory['h17010]!=='h00420041 || !mounted)$fatal(1,"Damaged copy did not roll back");
        nor1.drop_program=1;
        persist(8,3);
        nor1.drop_program=0;
        reboot();
        if(memory['h17010]!=='h00420041 || !mounted)$fatal(1,"Failed program lost earlier save");
        $display("PASS read-only debug, bad ID/CRC, protection, prefs, two saves, power loss, rollback and write failure");
        // Force the last valid generation to 65535. The next save will
        // wrap to zero and must still supersede this copy after reset.
        nor1.cells['h280004]=0;nor1.cells['h280005]=0;
        nor1.cells['h280006]=255;nor1.cells['h280007]=255;
        reboot();
        if(dut.generation[8]!==65535)$fatal(1,"Bad setup for generation wrap");
        // Fill all slots. A.gl is empty. H.gl has the maximum text.
        // Leave stale nonzero words past each terminator to test padding.
        for(slot=1;slot<=8;slot=slot+1)begin
            len=slot==8 ? 8159 : slot-1;
            memory['ha000]=((64+slot)<<16) | (len+1);
            for(k=16;k<4096;k=k+1)memory['ha000+k]=32'h00590058;
            memory['ha010+(len>>1)]=len[0] ? 32'h00000058 : 32'h00590000;
            persist(slot,2);
        end
        for(k='h10000;k<'h18000;k=k+1)memory[k]='hdeadbeef;
        reboot();
        if(!mounted || prefs!=5 || dut.generation[8]!==0)
            $fatal(1,"Reboot mounted=%d prefs=%d gen8=%h slot=%d progress=%d crc=%h expected=%h",
                   mounted,prefs,dut.generation[8],dut.slot,progress,dut.crc,dut.expected);
        for(slot=1;slot<=8;slot=slot+1)begin
            len=slot==8 ? 8159 : slot-1;
            base='h10000+4096*(slot-1);
            if(memory[base]!==(((64+slot)<<16) | (len+1)))$fatal(1,"Wrong slot %0d",slot);
            for(k=16;k<4096;k=k+1)begin
                if((k-16)*2+1<len)begin
                    if(memory[base+k]!==32'h00590058)$fatal(1,"Body %0d %0d",slot,k);
                end else if((k-16)*2<len)begin
                    if(memory[base+k]!==32'h00000058)$fatal(1,"Last word %0d",slot);
                end else if(memory[base+k]!==0)$fatal(1,"Stale data %0d %0d",slot,k);
            end
        end
        // The Python recovery path must decode these exact NOR bytes.
        file=$fopen("build/station-banks.bin","wb");
        if(!file)$fatal(1,"Cannot save NOR fixture");
        for(k='h200000;k<'h290000;k=k+1)$fwrite(file,"%c",nor1.cells[k]);
        $fclose(file);
        $display("PASS eight slots, empty to 8159 characters, generation wrap and clean tail");
        $finish;
    end
endmodule

// Independent wire model for a single-SPI NOR. The port accepts no
// commands outside those used by the standalone boot and local saves.
module nor_chip(input cs,sck,di, output reg dout=1);
    reg [7:0] cells[24'h100000:24'h28ffff];
    reg [23:0] jedec=24'h0b4017;
    reg [7:0] opcode,byte_in;
    reg [23:0] address;
    reg wel=0,protected_area=0,refuse=0,drop_program=0;
    integer i,bits=0,wip=0,erases=0,pages=0;
    initial for(i='h200000;i<'h290000;i=i+1)cells[i]=255;
    always @(negedge cs)begin
        if(sck)$fatal(1,"SCK high at select");
        bits=0;address=0;opcode=0;
    end
    always @(posedge sck)begin
        if(cs)$fatal(1,"SCK high while deselected");
        byte_in={byte_in[6:0],di};
        bits=bits+1;
        if(bits==8)begin
            opcode=byte_in;
            if(wip!=0 && opcode!=5)$fatal(1,"Command during write");
        end else if(bits>8 && bits<=32)address={address[22:0],di};
        if(bits==32 && (opcode==2 || opcode==32))begin
            if(!wel || protected_area || address<'h200000 || address>='h290000 ||
                address[14:12]>4 || address[7:0]!=0)
                $fatal(1,"Unsafe NOR write at %h",address);
        end
        if(opcode==2 && bits>32 && (bits%8)==0)begin
            if(bits>2080)$fatal(1,"Page wrap");
            if(!drop_program)
                cells[address+(bits-40)/8]=cells[address+(bits-40)/8]&byte_in;
        end
    end
    always @(negedge sck)if(!cs)begin
        dout=1;
        if(bits>=8)case(opcode)
            8'h9f: dout=jedec[31-bits];
            8'h05: case(bits)
                13:dout=protected_area;
                14:dout=wel;
                15:dout=wip!=0;
                default:dout=0;
            endcase
            8'h35: dout=0;
            8'h03: if(bits>=32)begin
                if(!((address>='h100000 && address<'h161000) ||
                     (address>='h200000 && address<'h290000)))$fatal(1,"Unexpected read %h",address);
                dout=cells[address+(bits-32)/8][7-bits%8];
            end
        endcase
    end
    always @(posedge cs)if(bits)begin
        if(sck || bits%8)$fatal(1,"Bad NOR transaction length %0d",bits);
        case(opcode)
            8'h06: begin if(bits!=8)$fatal(1,"Enable");wel=!refuse;end
            8'h04: wel=0;
            8'h05: if(wip>0)wip=wip-1;
            8'h02: begin
                if(bits!=2080 && bits!=160)$fatal(1,"Write length %d",bits);
                wel=0; wip=2; pages=pages+1;
            end
            8'h20: begin
                if(bits!=32 || address[11:0])$fatal(1,"Unaligned erase");
                for(i=0;i<4096;i=i+1)cells[address+i]=255;
                wel=0;wip=3;erases=erases+1;
            end
            8'h03,8'h35,8'h9f: ;
            default:$fatal(1,"Unexpected NOR opcode %h",opcode);
        endcase
    end
endmodule

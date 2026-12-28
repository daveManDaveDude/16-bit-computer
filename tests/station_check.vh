`ifdef MONITOR_SPI
    // The SPI shifter can be busy, closing CS or replying, never two at once.
    assign transfer = left!=0 || ending || done;
    assign spi_ok = !(start && transfer) &&
                    !(left!=0 && (cs || ending || done)) &&
                    !(ending && (cs || done || !finish)) &&
                    !(done && cs!=finish);
`else
    // A pending transfer announces whether the following command will still
    // be inside the same CS interval. Between words this is the physical pin.
    wire follows = state==IDENT || state==SYS_WORD || state==SYS_MEM ||
        state==SYS_ACK || state==MARK || state==MAGIC || state==VERSION ||
        state==SUM || state==COMPLEMENT || state==BODY ||
        ((state==COPY || state==COPY_ACK) && cursor!=4095) ||
        state==PROTECT || state==SR2 || state==ENABLE_CHECK ||
        state==REQUEST || state==STORE || state==H0 || state==H1 ||
        state==H2 || state==H3 || state==POLLED;
    wire live = (state>=IDLE && state<=FAULT) || (state>=DISARM && state<=ENABLED_ACK);
    wire armed = state==ENABLED || state==ENABLE_CHECK ||
                 state==ENABLED_ACK || state==OP;
    wire erasing_prefs = (armed || state==PROTECT || state==PROTECTED ||
        state==SR1 || state==SR2 || state==LATCH) && operation==ERASE && slot==0;
    wire [7:0] opcode = value[31:24];
    wire allowed = count==8 && (opcode==8'h9f || opcode==8'h05 ||
                    opcode==8'h35 || opcode==8'h06 || opcode==8'h04);
    // Check the opcode and address presented at each new chip select.
    // Payload words can contain arbitrary bits that look like opcodes.
    wire safe_write = ((opcode==8'h02 && !finish) || (opcode==8'h20 && finish && value[11:0]==0)) &&
        value[23:20]==2 && value[19:16]==slot && slot<=8 &&
        (slot!=0 || value[14:0]==0) && (value[14:12]!=0 || value[11:0]==0) &&
        value[15]!=active[slot] && value[14:12]<=4 && value[7:0]==0 && mounted;
    (* keep *) wire command_ok = !start || ((count==8 || count==24 || count==32) && (!flash_cs || allowed ||
                      (count==32 && (opcode==8'h03 || safe_write))));
    (* keep *) wire station_ok = spi_ok && pending==(start || transfer) &&
           follows==(pending ? !finish : !flash_cs) &&
           (!live || mounted) && (!armed || (slot<=8 && side!=active[slot])) &&
           (!erasing_prefs || sector==0) && command_ok;
    // Start the negative controls from a valid erase of the first document
    // with copy A active. The normal induction proof has no such constraint.
    (* keep *) wire erase_here = !reset && !pending && state==OP &&
        operation==ERASE && slot==1 && sector==0 && !active[1];
`endif

// Run the production logic up to, and including, the ten-bit symbols at
// the serializer inputs. Board clocks and physical differential pins are
// outside this test. No accelerated page acknowledgements.
module scanout(
    input sys, clk, reset, enable,
`ifdef GENESIS_AUDIO
    input link_strobe,
    input [15:0] link_command,
`endif
    input [15:0] controls, aux,
    output [13:0] pc,
    output [15:0] a, x, ir, ticks, keys, sound, port_out, cost, frame_hash,
    output [4:0] sp, rp,
    output store, retire, swap, halted, excess, overrun, page, request,
    output [11:0] address,
    output [7:0] objects,
    output [1:0] style,
    output [10:0] col, output [9:0] row,
    output [15:0] picture, refresh,
    output [29:0] symbols
);
    wire de,hs,vs,tick,active,ho,vo,list_write,audio_write;
    wire [23:0] rgb;
    wire [8:0] list_addr;
    wire [31:0] list_data;
    wire [3:0] p, n;
    computer machine(.clk(sys), .reset(reset), .enable(enable), .controls(controls), .aux(aux),
        .page(page), .request(request), .list_write(list_write), .list_addr(list_addr),
        .list_data(list_data), .count(objects), .mode(style), .inspect(12'd0), .inspected(),
        .pc(pc), .a(a), .x(x), .ir(ir), .sp(sp), .rp(rp), .phase(), .halted(halted),
        .retire(retire), .present(), .swap(swap), .audio_write(audio_write), .sound(sound), .ticks(ticks),
        .keys(keys), .frame_hash(frame_hash), .frame_cost(cost), .port_out(port_out),
        .excess(excess), .clearing(), .loading(1'b0), .upload(1'b0), .upload_addr(14'd0),
        .upload_data(16'd0), .readback(), .send());
    assign store = machine.store;
    assign address = machine.ram_addr;
    raster timing(clk,reset,col,row,de,hs,vs,tick);
    display vdp(sys,list_write,list_addr,list_data,request,objects,style,
        clk,reset,col,row,de,hs,vs,tick,page,overrun,rgb,active,ho,vo,picture,refresh);
`ifdef GENESIS_AUDIO
    wire [11:0] meter;
    video_link link(clk,1'b0,reset,rgb,active,ho,vo,col,row,sys,reset,audio_write,a,
                    link_strobe,link_command,meter,p,n);
`else
    video_link link(clk,1'b0,reset,rgb,active,ho,vo,p,n);
`endif
    // Observe the actual parallel inputs of all four serializers. A
    // swapped connection or stuck reset must fail even if the digital
    // encoder itself has the right words.
    wire [39:0] inputs;
    wire [3:0] held;
    genvar i;
    generate
        for (i=0;i<4;i=i+1) begin : observe
            assign inputs[i*10 +: 10] = link.lane[i].ser.parallel;
            assign held[i] = link.lane[i].ser.RESET;
        end
    endgenerate
    assign symbols = (|held || inputs[39:30]!=10'b1111100000) ? 30'd0 : inputs[29:0];
endmodule

// Terminate the circuit at the serializer inputs. The test never reads
// either of these pad outputs. Analog behaviour is outside this test.
module OSER10(input PCLK,FCLK,RESET,D0,D1,D2,D3,D4,D5,D6,D7,D8,D9,output Q);
    wire [9:0] parallel={D9,D8,D7,D6,D5,D4,D3,D2,D1,D0};
    assign Q=1'b0;
endmodule
module TLVDS_OBUF(input I,output O,OB);
    assign O=I;
    assign OB=~I;
endmodule

// Gowin's hard TAP owns the dedicated pins. nextpnr disconnects the pad
// ports. ER1 is a bidirectional scan register, selected by instruction 0x42.
(* blackbox *)
module GW_JTAG(input tck_pad_i, input tms_pad_i, input tdi_pad_i,
               output tdo_pad_o, input tdo_er1_i, input tdo_er2_i,
               output tck_o, output tdi_o, output test_logic_reset_o,
               output run_test_idle_er1_o, output run_test_idle_er2_o,
               output shift_dr_capture_dr_o, output pause_dr_o,
               output update_dr_o, output enable_er1_o, output enable_er2_o);
endmodule

module probe #(parameter WIDTH=32, parameter COMMAND=16)(
    input [WIDTH-1:0] view, output reg [COMMAND-1:0] command = 0,
    output reg change = 0
);
    wire tck, tdi, scanning, update, active;
    reg [WIDTH-1:0] bits;
    reg sampled = 0, previous = 0, incoming = 0;
    reg [WIDTH-1:0] transfer;
    (* keep *) GW_JTAG debug(.tdo_er1_i(bits[0]), .tdo_er2_i(1'b0),
                  .tck_o(tck), .tdi_o(tdi), .shift_dr_capture_dr_o(scanning),
                  .update_dr_o(update), .enable_er1_o(active),
                  .tck_pad_i(1'b0), .tms_pad_i(1'b0), .tdi_pad_i(1'b0));

    // The hard TAP clock reaches the fabric on local routing. Move the
    // register-to-register shift across opposite edges to provide hold margin.
    always @(negedge tck) begin
        transfer <= bits;
        previous <= sampled;
        // The hard TAP also clocks TDI out on the rising edge. Keep the
        // first shift bit away from that same-edge hold-time boundary.
        incoming <= tdi;
    end
    always @(posedge tck) begin
        sampled <= scanning;
        if (active && scanning) begin
            if (!previous) bits <= view;
            else bits <= {incoming, transfer[WIDTH-1:1]};
        end
        if (active && update) begin
            command <= transfer[WIDTH-1 -: COMMAND];
            change <= ~change;
        end
    end
endmodule

// This read-only monitor goes just inside g16 in the generated SAT target.
// All ng_* values are outputs of the flattened two-input NAND circuit.
// The fetch response is the instruction in phase one. Only phase two
// commits, and SHOW waits for the consumer to accept the page.
wire check_fetch = !halted && phase == 1;
wire check_enabled = !reset && enable && !halted && phase == 2;
wire check_retire = check_enabled && (!ng_show || accepted);
wire [1:0] phase_after = reset ? 2'd0 :
    halted ? phase : phase == 0 ? 2'd1 : phase == 1 ? 2'd2 :
    check_retire ? 2'd0 : phase;

reg [56:0] expected_state;
reg [1:0] expected_phase;
reg [15:0] expected_ir, expected_left;
reg [13:0] expected_link;
reg valid_bus;
// A symbolic slot ranges over all 32 words. A write to some other slot
// must leave this slot untouched, even through reset or a blocked SHOW.
(* anyconst *) wire [4:0] watched;
reg [15:0] expected_stack;
reg [13:0] expected_return;
always @(posedge clk) begin
    expected_state <= reset ? 57'd0 : check_retire ?
        {ng_next_pc,ng_next_a,ng_next_x,ng_next_sp,ng_next_rp,ng_halt} :
        {pc,a,x,sp,rp,halted};
    expected_phase <= phase_after;
    expected_ir <= reset ? 0 : check_fetch ? rom_q : ir;
    expected_left <= reset ? 0 : check_fetch ? stack[ng_stack_index] : left;
    expected_link <= reset ? 0 : check_fetch ? returns[ng_return_index] : link;
    expected_stack <= check_retire && ng_push && sp==watched ? a : stack[watched];
    expected_return <= check_retire && ng_call && rp==watched ? ng_seq : returns[watched];
    valid_bus <= rom_addr == (phase == 0 ? pc : ng_code_address) &&
        ram_addr == ng_address && retire == check_retire &&
        present == (check_enabled && ng_show) &&
        store == (check_retire && ng_store) && put == (check_retire && ng_put) &&
        sfx == (check_retire && ng_sfx) && send == (check_retire && ng_out);
end
(* keep *) wire phase_ok = valid_bus && expected_state == {pc,a,x,sp,rp,halted} &&
    expected_phase == phase && expected_ir == ir && expected_left == left &&
    expected_link == link && expected_stack == stack[watched] &&
    expected_return == returns[watched];

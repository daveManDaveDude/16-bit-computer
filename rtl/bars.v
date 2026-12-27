// Standalone bring-up image, deliberately independent of the processor.
module top(input osc, input [1:0] key, input rx, output tx,
           output [5:0] led, output [3:0] video_p, output [3:0] video_n);
    wire clk, fast, lock, reset, de, hs, vs, tick;
    wire [10:0] x;
    wire [9:0] y;
    video_clocks clocks(osc, clk, fast, lock, reset);
    raster timing(clk, reset, x, y, de, hs, vs, tick);
    reg [10:0] marker = 0;
    reg [7:0] frame = 0;
    reg [1:0] buttons, pressed;
    reg [7:0] last = 0;
    wire [7:0] data;
    wire valid, busy;
    // Keep telemetry alive on the crystal even if the PLL fails to start.
    reg [18:0] count = 0;
    reg [1:0] phase = 0;
    reg [4:0] status1, status2;
    reg [7:0] blue1, blue2;
    wire report = count == 449999;
    wire [15:0] command;
    wire change;
    reg [7:0] rx_count = 0;
    reg [7:0] tx_count = 0;
    reg [15:0] echo = 0;
    reg edge1, edge2, edge3;
    probe #(.WIDTH(64)) scope({16'h5ac3, echo, rx_count, tx_count, last,
        1'b1, status2, key}, command, change);
    uart port(osc, rx, tx, data, valid,
        phase[0] ? {1'b1, status2, key} : last, report, busy);
    always @(posedge osc) begin
        edge1 <= change;
        edge2 <= edge1;
        edge3 <= edge2;
        if (edge3 != edge2) echo <= command;
        if (!rx) rx_count <= rx_count + 1'b1;
        if (!tx) tx_count <= tx_count + 1'b1;
        status1 <= {lock, !reset, frame[4:2]};
        status2 <= status1;
        count <= report ? 0 : count + 1'b1;
        if (report) phase <= phase + 1'b1;
        if (valid) last <= data;
    end
    always @(posedge clk) begin
        buttons <= key;
        pressed <= buttons;
        blue1 <= last;
        blue2 <= blue1;
        if (tick) begin
            marker <= marker >= 1276 ? 0 : marker + 4;
            frame <= frame + 1'b1;
        end
    end
    assign led = ~{lock, pressed, frame[6:4]};
    reg [23:0] colour;
    always @* begin
        if (x < 4 || y < 4 || x >= 1276 || y >= 716) colour = 24'hffffff;
        else if (y > 560) colour = x[10:2] >= marker[10:2] && x[10:2] < marker[10:2]+6 ?
                                    24'hff8844 : {8'h14, 8'h19, 8'h36};
        else if (y > 460) colour = {3{x[9:2]}};
        else if (x < 160) colour = 24'hc0c0c0;
        else if (x < 320) colour = 24'hc0c000;
        else if (x < 480) colour = 24'h00c0c0;
        else if (x < 640) colour = 24'h00c000;
        else if (x < 800) colour = 24'hc000c0;
        else if (x < 960) colour = 24'hc00000;
        else if (x < 1120) colour = 24'h0000c0;
        else colour = {pressed[0],7'b0,pressed[1],7'b0, blue2};
    end
    video_link link(clk, fast, reset, colour, de, hs, vs, video_p, video_n);
endmodule

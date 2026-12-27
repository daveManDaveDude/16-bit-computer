// 8N1. Receiver validates the centre of both start and stop bits.
module uart #(parameter PERIOD=234)(
    input clk, input rx, output tx, output reg [7:0] received, output reg valid,
    input [7:0] send_data, input send, output busy
);
    reg [2:0] sync = 7;
    reg [9:0] rc = 0, tc = 0;
    reg [3:0] ri = 0, ti = 0;
    reg [7:0] incoming;
    reg [9:0] outgoing = 10'h3ff;
    assign tx = outgoing[0];
    assign busy = ti != 0;

    always @(posedge clk) begin
        sync <= {sync[1:0],rx};
        valid <= 0;
        if (!ri) begin
            if (!sync[2]) begin
                rc <= PERIOD/2 - 1;
                ri <= 1;
            end
        end else if (rc != 0) rc <= rc - 1'b1;
        else begin
            rc <= PERIOD - 1;
            ri <= ri + 1'b1;
            if (ri == 1) begin
                if (sync[2]) ri <= 0;
            end else if (ri == 10) begin
                received <= incoming;
                valid <= sync[2];
                ri <= 0;
            end else incoming <= {sync[2], incoming[7:1]};
        end

        if (!busy) begin
            if (send) begin
                outgoing <= {1'b1, send_data, 1'b0};
                ti <= 10;
                tc <= PERIOD - 1;
            end
        end else if (tc != 0) tc <= tc - 1'b1;
        else begin
            outgoing <= {1'b1, outgoing[9:1]};
            ti <= ti - 1'b1;
            tc <= PERIOD - 1;
        end
    end
endmodule

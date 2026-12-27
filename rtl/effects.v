// Eight independent sound effects for the G16 SFX port. A sample request
// visits all eight slots. One signed shift/add multiplier serves every slot.
// 1 sample takes 89 pixel clocks out of a minimum allocation of 600.
module effects(input clk, input reset, input trigger, input [15:0] effect,
               input sample, output reg ready,
               output reg signed [15:0] left, output reg signed [15:0] right);
    localparam WAITING=0, READ=1, START=2, SCALE=3, MIX=4, FINISH=5;
    reg [2:0] state, slot, bit_count;
    reg [7:0] pending, hits, live;
    wire [7:0] arrival = trigger && effect>=1 && effect<=8 ?
                         8'b1 << (effect[2:0]-3'd1) : 8'd0;
    // Store state in small distributed RAM, leaving the block memories for
    // the CPU, artwork and cartridge disk. Invalid slots are never played.
    reg [90:0] bank[0:7];
    reg [23:0] phase;
    reg [19:0] pitch;
    reg [14:0] age;
    reg [15:0] noise;
    reg signed [15:0] pole;
    reg active;
    reg signed [15:0] acc_l, acc_r, product, addend;
    reg [7:0] envelope;
    reg [19:0] initial_pitch;
    reg signed [9:0] slide;
    reg [14:0] limit;
    reg [7:0] decay;
    reg signed [7:0] wave;
    // Phase wraps at 2^24. Inverting the upper half makes a triangle.
    wire signed [7:0] triangle = {~phase[22],phase[21:15]} ^ {8{phase[23]}};
    wire signed [15:0] random_in = $signed(noise) >>> 1;
    wire signed [15:0] error = random_in - pole;
    wire signed [15:0] filtered = pole + (slot==1 ? (error >>> 1) :
                                         slot==2 ? (error >>> 2) : (error >>> 4));
    function [15:0] stir;
        input [15:0] seed;
        integer k;
        begin
            stir=seed;
            for(k=0;k<8;k=k+1) stir={stir[14:0],stir[15]^stir[13]^stir[12]^stir[10]};
        end
    endfunction
    always @* begin
        case(slot)
            0: begin initial_pitch=391468; slide=-88; limit=4095;  end // blaster
            1: begin initial_pitch=149000; slide=-29; limit=4095;  end // shield
            2: begin initial_pitch=62000;  slide=-6;  limit=8191;  end // explosion
            3: begin initial_pitch=55000;  slide=-3;  limit=16383; end // hull
            4: begin initial_pitch=77000;  slide=9;   limit=16383; end // launch
            5: begin initial_pitch=45500;  slide=17;  limit=16383; end // Nova
            6: begin initial_pitch=178000; slide=47;  limit=8191;  end // pickup
            7: begin initial_pitch=116000; slide=-3;  limit=32767; end // loss
        endcase
        case(slot)
            0,1: decay=age[11:4];
            2,6: decay=age[12:5];
            7:   decay=age[14:7];
            default: decay=age[13:6];
        endcase
        case(slot)
            0: wave=triangle >>> 1;
            1,2,3: wave=$signed(pole[15:8]) + (triangle >>> 2);
            5: wave=$signed(phase[23:16]);
            default: wave=triangle;
        endcase
    end
    // The worst case is bounded by 8 * 128 * 255 / 8 = 32640.
    wire signed [15:0] level = product >>> 3;
    wire signed [15:0] soft_level = level - (level >>> 2);
    wire [19:0] next_pitch = pitch + {{10{slide[9]}},slide};
    always @(posedge clk) begin
        ready <= 0;
        if (reset) begin
            state <= WAITING;
            live <= 0;
            pending <= 0;
            left <= 0;
            right <= 0;
        end else begin
            pending <= pending | arrival;
            case(state)
                WAITING: if(sample) begin
                    slot <= 0;
                    hits <= pending | arrival;
                    pending <= 0;
                    acc_l <= 0;
                    acc_r <= 0;
                    state <= READ;
                end
                READ: begin
                    active <= live[slot] || hits[slot];
                    if (hits[slot] || !live[slot]) begin
                        phase <= slot==5 ? 0 : 24'h400000;
                        pitch <= initial_pitch;
                        age <= 0;
                        noise <= 16'habc1 ^ {slot,slot,slot,slot,slot,1'b0};
                        pole <= 0;
                    end else {phase,pitch,age,noise,pole} <= bank[slot];
                    state <= START;
                end
                START: begin
                    live[slot] <= active && age!=limit;
                    bank[slot] <= {phase+{4'b0,pitch},next_pitch,age+15'd1,stir(noise),filtered};
                    // A short attack softens the front edge of each burst.
                    envelope <= !active ? 0 : age<32 ? {age[4:0],3'b0} : ~decay;
                    product <= 0;
                    addend <= {{8{wave[7]}},wave};
                    bit_count <= 0;
                    state <= SCALE;
                end
                SCALE: begin
                    if(envelope[0]) product <= product + addend;
                    addend <= addend << 1;
                    envelope <= envelope >> 1;
                    bit_count <= bit_count+1'b1;
                    if(bit_count==7) state <= MIX;
                end
                MIX: begin
                    acc_l <= acc_l + (slot==2 || slot==5 ? soft_level : level);
                    acc_r <= acc_r + (slot==1 || slot==6 ? soft_level : level);
                    slot <= slot+1'b1;
                    state <= slot==7 ? FINISH : READ;
                end
                FINISH: begin
                    left <= acc_l;
                    right <= acc_r;
                    ready <= 1;
                    state <= WAITING;
                end
                default: state <= WAITING;
            endcase
        end
    end
endmodule

// A retired SFX holds its data until the next event. Even consecutive SFX
// writes are three oscillator clocks apart, more than eight pixel clocks.
module effects_bridge(input osc, input clear, input fire, input [15:0] data,
                      input clk, input reset, output trigger, output [15:0] command,
                      output quiet);
    reg epoch=0;
    reg [15:0] hold_data=0;
    always @(posedge osc) if(fire) begin
        epoch <= ~epoch;
        hold_data <= data;
    end
    reg [3:0] sync=0;
    reg [1:0] flush=3;
    reg [15:0] word1,word2;
    always @(posedge clk) begin
        sync <= {sync[2:0],epoch};
        flush <= {flush[0],clear};
        word1 <= hold_data;
        word2 <= word1;
    end
    assign trigger = sync[2]!=sync[3];
    assign command = word2;
    assign quiet = reset || flush[1];
endmodule

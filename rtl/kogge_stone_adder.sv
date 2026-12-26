//------------------------------------------------------------------------------
// File         : kogge_stone_adder.sv
// Module       : kogge_stone_adder
// Author       : Michael Shepard
// Created      : 2026-12-25
// Description  : Combinational Kogge-Stone parallel-prefix adder with carry-in
//                and carry-out
//
// Parameters   :
//   WIDTH - Number of bits in each operand and the sum
// Dependencies : None
//------------------------------------------------------------------------------

// inspo by https://chipxpert.in/verilog/kogge-stone-adder-verilog-code/

module kogge_stone_adder #(
    parameter int WIDTH = 32,
    localparam int N      = WIDTH + 1,
    localparam int STAGES = $clog2(N)
) (
    input  logic [WIDTH-1:0] a,
    input  logic [WIDTH-1:0] b,
    input  logic             cin,
    output logic [WIDTH-1:0] sum,
    output logic             cout
);
    logic [N-1:0] G [0:STAGES];
    logic [N-1:0] P [0:STAGES];

    logic [WIDTH-1:0] p_bit;

    // Stage 0 init. Fold carry-in into column 0's generate so the prefix
    // network produces carries that already include cin.
    assign p_bit = a ^ b;

    // slot 0 is the carry-in
    assign G[0][0] = cin;
    assign P[0][0] = 1'b0;

    assign G[0][N-1:1] = a & b;
    assign P[0][N-1:1] = p_bit;

    // Parallel-prefix network. At stage s the span is D = 2^s.
    // Dot operator: (G,P) o (G',P') = (G | P&G', P & P').
    genvar s, i;
    generate
        for (s = 0; s < STAGES; s++) begin : stage
            localparam int DIST = 1 << s;
            for (i = 0; i < N; i++) begin : col
                if (i >= DIST) begin : upd
                    assign G[s+1][i] = G[s][i] | (P[s][i] & G[s][i-DIST]);
                    assign P[s+1][i] = P[s][i] & P[s][i-DIST];
                end
                else begin : pass
                    assign G[s+1][i] = G[s][i];
                    assign P[s+1][i] = P[s][i];
                end
            end
        end
    endgenerate

    // Carry into bit i is the group-generate of bits [0..i-1] (cin already folded).
    logic [N-1:0] carry;
    assign carry = G[STAGES];

    assign sum  = p_bit ^ carry[WIDTH-1:0];
    assign cout = carry[WIDTH];
endmodule

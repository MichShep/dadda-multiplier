//------------------------------------------------------------------------------
// File         : tb_dadda.sv
// Module       : tb_dadda
// Author       : Michael Shepard
// Created      : 2026-12-25
// Description  : Self-checking testbench for the generated Dadda multipliers
//
//   Reference  - the * operator on operands extended to N+M bits.
//   Small      - when N+M <= 16, every pair of operands is checked.
//   Large      - every pair of corner values, every pair of single set bits,
//                then COUNT random pairs.
//
// Parameters   :
//   N, M   - operand widths, must match the DUT
//   SIGNED - 1 if the DUT is the signed version
// Run: make test N=33 M=33 SIGNED=1    (+SEED=7 +COUNT=1000000)
// Dependencies : the module named by the DUT macro
//------------------------------------------------------------------------------

`timescale 1ns/1ps

module tb_dadda #(
    parameter int N      = 33,
    parameter int M      = 33,
    parameter bit SIGNED = 1'b1
);
    localparam int W           = N + M;
    localparam int MAX_ERRORS  = 20;
    localparam int NUM_CORNERS = 8;

    logic [N-1:0] a;
    logic [M-1:0] b;
    logic [W-1:0] p;

    `DUT u_dut (.a(a), .b(b), .p(p));

    int errors = 0;
    int checks = 0;

    task automatic check(logic [N-1:0] in_a, logic [M-1:0] in_b);
        logic [W-1:0] ext_a, ext_b, expected;
        a = in_a;
        b = in_b;
        #1;
        ext_a    = {{M{SIGNED & in_a[N-1]}}, in_a};
        ext_b    = {{N{SIGNED & in_b[M-1]}}, in_b};
        expected = ext_a * ext_b;
        checks++;
        if (p !== expected) begin
            errors++;
            $display("ERROR: a=%h b=%h: got %h, expected %h", in_a, in_b, p, expected);
            if (errors >= MAX_ERRORS) $fatal(1, "Too many errors, stopping");
        end
    endtask

    // Wide enough for either operand, the caller's width truncates it.
    // width is the operand's own width, so the sign bit corners line up
    function automatic logic [W-1:0] corner(int index, int width);
        logic [W-1:0] top = W'(1) << (width - 1);
        case (index)
            0:       return '0;
            1:       return W'(1);
            2:       return '1;             // -1 or unsigned max
            3:       return ~W'(1);
            4:       return top;            // most negative
            5:       return top | W'(1);
            6:       return top - W'(1);    // most positive
            default: return {(W+1)/2{2'b10}};
        endcase
    endfunction

    function automatic logic [W-1:0] random_bits();
        logic [W-1:0] value = '0;
        for (int i = 0; i < W; i += 32) value = (value << 32) | W'($urandom);
        return value;
    endfunction

    initial begin
        automatic int seed  = 1;
        automatic int count = 100000;
        automatic string wavefile;
        void'($value$plusargs("SEED=%d", seed));
        void'($value$plusargs("COUNT=%d", count));
        void'($urandom(seed));

        if ($value$plusargs("WAVES=%s", wavefile)) begin
            $dumpfile(wavefile);
            $dumpvars(1, tb_dadda);
        end

        $display("tb_dadda: N=%0d M=%0d SIGNED=%0d SEED=%0d", N, M, SIGNED, seed);

        if (W <= 16) begin
            for (int i = 0; i < (1 << N); i++)
                for (int j = 0; j < (1 << M); j++)
                    check(N'(i), M'(j));
        end
        else begin
            for (int i = 0; i < NUM_CORNERS; i++)
                for (int j = 0; j < NUM_CORNERS; j++)
                    check(N'(corner(i, N)), M'(corner(j, M)));
            for (int i = 0; i < N; i++)
                for (int j = 0; j < M; j++)
                    check(N'(1) << i, M'(1) << j);
            repeat (count) check(N'(random_bits()), M'(random_bits()));
        end

        $display("%0d products checked", checks);
        if (errors == 0) $display("PASS");
        else             $fatal(1, "FAIL: %0d error(s)", errors);
        $finish;
    end
endmodule

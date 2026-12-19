`timescale 1ns/1ps
// First case: 13 / 3 (8 bits), test_id=1, quotient=4, remainder=1.
// Incoming bits: 0,0,0,0,1,1,0,1. After the first four steps r=q=0.
// Last four trial remainders: 1,3,0,1; subtract decisions: 0,1,0,0;
// resulting (partial quotient,remainder): (0,1),(1,0),(2,0),(4,1).
// Fast core combines adjacent steps. Latencies: baseline 8, fast 4 clocks.
// Cycle count excludes the acceptance edge; the next rising edge is cycle 1.
// Inputs change only on falling edges; checks occur #1 after rising edges.
module tb_divider;
    reg clk;
    reg reset;
    reg start;
    reg [2:0] mode;
    reg [127:0] operand_a, operand_b;
    wire busy_baseline, done_baseline, busy_fast, done_fast;
    wire [127:0] quotient_baseline, quotient_fast;
    wire [127:0] remainder_baseline, remainder_fast;
    wire zero_baseline, zero_fast;
    integer test_id;
    integer errors;
    integer mode_index;
    integer width_bits_main;
    reg [127:0] maximum_operand;

    divider_restoring dut_baseline (
        .clk(clk), .reset(reset), .start(start), .mode(mode),
        .dividend(operand_a), .divisor(operand_b),
        .busy(busy_baseline), .done(done_baseline), .quotient(quotient_baseline),
        .remainder(remainder_baseline), .divide_by_zero(zero_baseline)
    );
    divider_two_step dut_fast (
        .clk(clk), .reset(reset), .start(start), .mode(mode),
        .dividend(operand_a), .divisor(operand_b),
        .busy(busy_fast), .done(done_fast), .quotient(quotient_fast),
        .remainder(remainder_fast), .divide_by_zero(zero_fast)
    );

    always #5 clk = ~clk;
    function integer width_for_mode;
        input [2:0] m;
        begin
            case (m)
                0: width_for_mode = 8;
                1: width_for_mode = 16;
                2: width_for_mode = 32;
                3: width_for_mode = 64;
                4: width_for_mode = 128;
                default: width_for_mode = 0;
            endcase
        end
    endfunction

    function [127:0] reference_mask;
        input [127:0] x;
        input integer width_bits;
        reg [127:0] mask;
        begin
            if (width_bits == 0)
                mask = 128'd0;
            else
                mask = {128{1'b1}} >> (128 - width_bits);
            reference_mask = x & mask;
        end
    endfunction

    task run_case;
        input integer case_id;
        input [2:0] case_mode;
        input [127:0] a_value;
        input [127:0] b_value;
        integer width_bits;
        integer elapsed;
        integer cycles_baseline, cycles_fast;
        integer expected_cycles_baseline, expected_cycles_fast;
        integer errors_before;
        reg seen_baseline, seen_fast;
        reg [127:0] a_masked, b_masked;
        reg [127:0] expected_quotient, expected_remainder;
        reg expected_zero;
        begin
            errors_before = errors;
            width_bits = width_for_mode(case_mode);
            a_masked = reference_mask(a_value, width_bits);
            b_masked = reference_mask(b_value, width_bits);
            expected_cycles_baseline = (width_bits == 0) ? 1 : width_bits;
            expected_cycles_fast = (width_bits == 0) ? 1 : width_bits / 2;
            expected_zero = (width_bits != 0 && b_masked == 128'd0);
            if (width_bits == 0) begin
                expected_quotient = 128'd0;
                expected_remainder = 128'd0;
            end else if (expected_zero) begin
                expected_quotient = reference_mask({128{1'b1}}, width_bits);
                expected_remainder = a_masked;
                expected_cycles_baseline = 1;
                expected_cycles_fast = 1;
            end else begin
                // Explicit 128-bit unsigned reference operands and results.
                expected_quotient = a_masked / b_masked;
                expected_remainder = a_masked % b_masked;
            end
            elapsed = 0;
            cycles_baseline = 0;
            cycles_fast = 0;
            seen_baseline = 1'b0;
            seen_fast = 1'b0;
            @(negedge clk);
            test_id = case_id;
            mode = case_mode;
            operand_a = a_value;
            operand_b = b_value;
            start = 1'b1;
            @(posedge clk);
            #1;
            if (busy_baseline !== 1'b1 || busy_fast !== 1'b1 ||
                done_baseline !== 1'b0 || done_fast !== 1'b0) begin
                errors = errors + 1;
                $display("FAIL test_id=%0d start acceptance", test_id);
            end
            @(negedge clk);
            // Leave start high for one busy edge and change all external data.
            // A correct core ignores this request and uses its latched inputs.
            mode = 3'b111;
            operand_a = ~a_value;
            operand_b = ~b_value;
            while (!(seen_baseline && seen_fast) && elapsed < 140) begin
                @(posedge clk);
                #1;
                elapsed = elapsed + 1;
                if (!seen_baseline) begin
                    if (done_baseline === 1'b1) begin
                        seen_baseline = 1'b1;
                        cycles_baseline = elapsed;
                        if (busy_baseline !== 1'b0) begin
                            errors = errors + 1;
                            $display("FAIL test_id=%0d baseline: busy at done", test_id);
                        end
                        if (quotient_baseline !== expected_quotient ||
                            remainder_baseline !== expected_remainder || zero_baseline !== expected_zero) begin
                            errors = errors + 1;
                            $display("FAIL test_id=%0d baseline expected q=%032h r=%032h zero=%b actual q=%032h r=%032h zero=%b",
                                     test_id, expected_quotient, expected_remainder, expected_zero,
                                     quotient_baseline, remainder_baseline, zero_baseline);
                        end
                    end else if (busy_baseline !== 1'b1) begin
                        errors = errors + 1;
                        $display("FAIL test_id=%0d baseline: busy dropped without done", test_id);
                    end
                end else begin
                    if (done_baseline !== 1'b0 || busy_baseline !== 1'b0) begin
                        errors = errors + 1;
                        $display("FAIL test_id=%0d baseline: repeated done or unexpected busy", test_id);
                    end
                    if (quotient_baseline !== expected_quotient ||
                        remainder_baseline !== expected_remainder || zero_baseline !== expected_zero) begin
                        errors = errors + 1;
                        $display("FAIL test_id=%0d baseline expected q=%032h r=%032h zero=%b actual q=%032h r=%032h zero=%b",
                                 test_id, expected_quotient, expected_remainder, expected_zero,
                                 quotient_baseline, remainder_baseline, zero_baseline);
                    end
                end
                if (!seen_fast) begin
                    if (done_fast === 1'b1) begin
                        seen_fast = 1'b1;
                        cycles_fast = elapsed;
                        if (busy_fast !== 1'b0) begin
                            errors = errors + 1;
                            $display("FAIL test_id=%0d fast: busy at done", test_id);
                        end
                        if (quotient_fast !== expected_quotient ||
                            remainder_fast !== expected_remainder || zero_fast !== expected_zero) begin
                            errors = errors + 1;
                            $display("FAIL test_id=%0d fast expected q=%032h r=%032h zero=%b actual q=%032h r=%032h zero=%b",
                                     test_id, expected_quotient, expected_remainder, expected_zero,
                                     quotient_fast, remainder_fast, zero_fast);
                        end
                    end else if (busy_fast !== 1'b1) begin
                        errors = errors + 1;
                        $display("FAIL test_id=%0d fast: busy dropped without done", test_id);
                    end
                end else begin
                    if (done_fast !== 1'b0 || busy_fast !== 1'b0) begin
                        errors = errors + 1;
                        $display("FAIL test_id=%0d fast: repeated done or unexpected busy", test_id);
                    end
                    if (quotient_fast !== expected_quotient ||
                        remainder_fast !== expected_remainder || zero_fast !== expected_zero) begin
                        errors = errors + 1;
                        $display("FAIL test_id=%0d fast expected q=%032h r=%032h zero=%b actual q=%032h r=%032h zero=%b",
                                 test_id, expected_quotient, expected_remainder, expected_zero,
                                 quotient_fast, remainder_fast, zero_fast);
                    end
                end
                @(negedge clk);
                start = 1'b0;
            end
            if (!(seen_baseline && seen_fast)) begin
                errors = errors + 1;
                $display("FAIL test_id=%0d timeout baseline_seen=%b fast_seen=%b elapsed=%0d",
                         test_id, seen_baseline, seen_fast, elapsed);
            end
            if (cycles_baseline != expected_cycles_baseline || cycles_fast != expected_cycles_fast) begin
                errors = errors + 1;
                $display("FAIL test_id=%0d expected cycles baseline=%0d fast=%0d actual baseline=%0d fast=%0d",
                         test_id, expected_cycles_baseline, expected_cycles_fast, cycles_baseline, cycles_fast);
            end
            // Check one-cycle done and retained results through two idle clocks.
            repeat (2) begin
                @(posedge clk);
                #1;
                if (done_baseline !== 1'b0 || done_fast !== 1'b0 ||
                    busy_baseline !== 1'b0 || busy_fast !== 1'b0) begin
                    errors = errors + 1;
                    $display("FAIL test_id=%0d idle pulse/handshake", test_id);
                end
                if (quotient_baseline !== expected_quotient ||
                    remainder_baseline !== expected_remainder || zero_baseline !== expected_zero) begin
                    errors = errors + 1;
                    $display("FAIL test_id=%0d baseline expected q=%032h r=%032h zero=%b actual q=%032h r=%032h zero=%b",
                             test_id, expected_quotient, expected_remainder, expected_zero,
                             quotient_baseline, remainder_baseline, zero_baseline);
                end
                if (quotient_fast !== expected_quotient ||
                    remainder_fast !== expected_remainder || zero_fast !== expected_zero) begin
                    errors = errors + 1;
                    $display("FAIL test_id=%0d fast expected q=%032h r=%032h zero=%b actual q=%032h r=%032h zero=%b",
                             test_id, expected_quotient, expected_remainder, expected_zero,
                             quotient_fast, remainder_fast, zero_fast);
                end
            end
            if (errors == errors_before)
                $display("PASS test_id=%0d mode=%b cycles baseline=%0d fast=%0d", test_id, case_mode, cycles_baseline, cycles_fast);
            else
                $display("FAIL test_id=%0d cycles baseline=%0d fast=%0d", test_id, cycles_baseline, cycles_fast);
        end
    endtask

    initial begin
        clk = 1'b0;
        reset = 1'b1;
        start = 1'b0;
        mode = 3'd0;
        operand_a = 128'd0;
        operand_b = 128'd0;
        test_id = 0;
        errors = 0;
        repeat (3) @(negedge clk);
        reset = 1'b0;
        run_case(1, 3'b000, 128'd13, 128'd3);
        for (mode_index = 0; mode_index < 5; mode_index = mode_index + 1) begin
            width_bits_main = width_for_mode(mode_index);
            maximum_operand = reference_mask({128{1'b1}}, width_bits_main);
            run_case(10 + mode_index * 10, mode_index, maximum_operand, 128'd3);
            run_case(11 + mode_index * 10, mode_index, 128'd0, 128'd7);
            run_case(12 + mode_index * 10, mode_index, maximum_operand, 128'd0);
            run_case(13 + mode_index * 10, mode_index, 128'd3, 128'd13);
            run_case(14 + mode_index * 10, mode_index, maximum_operand, maximum_operand);
            run_case(15 + mode_index * 10, mode_index, maximum_operand, 128'd1);
        end
        // High external bits must be masked in 8-bit mode.
        run_case(70, 3'b000, 128'hffffffffffffffffffffffffffffff0d,
                               128'hffffffffffffffffffffffffffffff03);
        run_case(71, 3'b100, 128'hf123456789abcdef0123456789abcdef,
                               128'h8123456789abcdef0000000000000003);
        run_case(72, 3'b100, 128'h80000000000000000000000000000001,
                               128'h00000000000000008000000000000001);
        // Nonzero external divisor becomes zero after 8-bit masking.
        run_case(73, 3'b000, 128'hffff000000000000000000000000000d, 128'd256);
        run_case(74, 3'b100, 128'd0, 128'd0);
        run_case(80, 3'b101, {128{1'b1}}, 128'd3);
        run_case(81, 3'b110, 128'd13, 128'd0);
        run_case(82, 3'b111, 128'd13, 128'd11);
        if (errors == 0)
            $display("PASS tb_divider: all cases completed without mismatches");
        else
            $display("FAIL tb_divider: %0d errors", errors);
        $finish;
    end

    initial begin
        #200000;
        $display("FAIL tb_divider: global timeout test_id=%0d", test_id);
        $finish;
    end
endmodule

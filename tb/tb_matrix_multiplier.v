`timescale 1ns/1ps
// test_id=1 is a nontrivial 3x3 with the fixed physical row stride of 7:
// A = [1 2 3; 4 5 6; 7 8 9], B = [9 8 7; 6 5 4; 3 2 1].
// C = [30 24 18; 84 69 54; 138 114 90].
// Row 0, lane 0: k=0 product=9 -> accumulator=9;
// k=1 product=12 -> accumulator=21; k=2 product=9 -> stored C[0]=30.
// The final product must be included even though accumulators clear on store.
// Cycle counts exclude the start acceptance edge; next rising edge is cycle 1.
module tb_matrix_multiplier;
    reg clk;
    reg reset;
    reg start;
    reg [1:0] size_mode;
    reg load_en;
    reg load_matrix_b;
    reg [5:0] load_index;
    reg [7:0] load_data;
    reg [5:0] read_index;
    wire [18:0] read_data;
    wire busy;
    wire done;
    integer test_id;
    integer errors;
    integer init_index;
    reg [7:0] reference_a [0:48];
    reg [7:0] reference_b [0:48];
    // Shadow all C entries so inactive entries can be checked for retention.
    reg [18:0] expected_c [0:48];

    matrix_multiplier dut (
        .clk(clk), .reset(reset), .start(start), .size_mode(size_mode),
        .load_en(load_en), .load_matrix_b(load_matrix_b),
        .load_index(load_index), .load_data(load_data), .read_index(read_index),
        .read_data(read_data), .busy(busy), .done(done)
    );

    always #5 clk = ~clk;

    task load_element;
        input matrix_b_select;
        input [5:0] element_index;
        input [7:0] element_value;
        begin
            @(negedge clk);
            start = 1'b0;
            load_en = 1'b1;
            load_matrix_b = matrix_b_select;
            load_index = element_index;
            load_data = element_value;
            @(posedge clk);
            #1;
            if (busy !== 1'b0 || done !== 1'b0) begin
                errors = errors + 1;
                $display("FAIL test_id=%0d loading while unexpectedly busy/done", test_id);
            end
        end
    endtask

    task check_all_c;
        integer element_index;
        begin
            // Also check inactive C entries, which must retain their old values.
            for (element_index = 0; element_index < 49; element_index = element_index + 1) begin
                @(negedge clk);
                read_index = element_index;
                #1;
                if (read_data !== expected_c[element_index]) begin
                    errors = errors + 1;
                    $display("FAIL test_id=%0d C row=%0d col=%0d index=%0d expected=%0d actual=%0d",
                             test_id, element_index / 7, element_index % 7,
                             element_index, expected_c[element_index], read_data);
                end
                if (busy !== 1'b0 || done !== 1'b0) begin
                    errors = errors + 1;
                    $display("FAIL test_id=%0d C read: expected idle and done=0", test_id);
                end
            end
            @(negedge clk);
            read_index = 6'd63;
            #1;
            if (read_data !== 19'd0) begin
                errors = errors + 1;
                $display("FAIL test_id=%0d invalid read index: expected=0 actual=%0d", test_id, read_data);
            end
        end
    endtask

    task run_case;
        input integer case_id;
        input [1:0] case_mode;
        input integer n;
        input integer pattern;
        integer errors_before;
        integer row_index, column_index, k_index;
        integer element_index;
        integer cycles;
        integer expected_cycles;
        reg seen_done;
        reg [15:0] reference_product;
        reg [18:0] reference_sum;
        begin
            errors_before = errors;
            @(negedge clk);
            test_id = case_id;
            // Patterns are generated in the TB only; RTL uses shifts/additions.
            if (n != 0) begin
                for (element_index = 0; element_index < 49; element_index = element_index + 1) begin
                    reference_a[element_index] = 8'd0;
                    reference_b[element_index] = 8'd0;
                end
                for (row_index = 0; row_index < n; row_index = row_index + 1) begin
                    for (column_index = 0; column_index < n; column_index = column_index + 1) begin
                        element_index = row_index * 7 + column_index;
                        case (pattern)
                            0: begin
                                reference_a[element_index] = row_index * 3 + column_index + 1;
                                reference_b[element_index] = 9 - (row_index * 3 + column_index);
                            end
                            1: begin
                                reference_a[element_index] = (row_index * 31 + column_index * 17 + 5) % 256;
                                reference_b[element_index] = (row_index * 13 + column_index * 29 + 11) % 256;
                            end
                            2: begin
                                reference_a[element_index] = 8'd255;
                                reference_b[element_index] = 8'd255;
                            end
                            3: begin
                                reference_a[element_index] = 8'd0;
                                reference_b[element_index] = 8'd255;
                            end
                            default: begin
                                reference_a[element_index] = (row_index == column_index) ? 8'd1 : 8'd0;
                                reference_b[element_index] = row_index * 7 + column_index + 1;
                            end
                        endcase
                    end
                end
                // Load all 49 physical addresses in both matrices before start.
                for (element_index = 0; element_index < 49; element_index = element_index + 1) begin
                    load_element(1'b0, element_index, reference_a[element_index]);
                    load_element(1'b1, element_index, reference_b[element_index]);
                end
                for (row_index = 0; row_index < n; row_index = row_index + 1) begin
                    for (column_index = 0; column_index < n; column_index = column_index + 1) begin
                        reference_sum = 19'd0;
                        for (k_index = 0; k_index < n; k_index = k_index + 1) begin
                            // Both operands are explicitly 16-bit unsigned;
                            // product is 16 bits and accumulation is 19 bits.
                            reference_product = {8'd0, reference_a[row_index * 7 + k_index]} *
                                                {8'd0, reference_b[k_index * 7 + column_index]};
                            reference_sum = reference_sum + {3'd0, reference_product};
                        end
                        expected_c[row_index * 7 + column_index] = reference_sum;
                        if (pattern == 2 && n == 7 && reference_sum !== 19'd455175) begin
                            errors = errors + 1;
                            $display("FAIL test_id=%0d all-255 reference expected=455175 actual=%0d", test_id, reference_sum);
                        end
                    end
                end
            end
            cycles = 0;
            expected_cycles = (n == 0) ? 1 : n * n;
            seen_done = 1'b0;
            @(negedge clk);
            load_en = 1'b0;
            size_mode = case_mode;
            start = 1'b1;
            @(posedge clk);
            #1;
            if (busy !== 1'b1 || done !== 1'b0) begin
                errors = errors + 1;
                $display("FAIL test_id=%0d start acceptance", test_id);
            end
            @(negedge clk);
            // Exercise size latching and ignoring start/loads while busy.
            size_mode = ~case_mode;
            start = 1'b1;
            load_en = 1'b1;
            load_matrix_b = 1'b0;
            load_index = 6'd0;
            load_data = 8'd0;
            while (!seen_done && cycles < 60) begin
                @(posedge clk);
                #1;
                cycles = cycles + 1;
                if (done === 1'b1) begin
                    seen_done = 1'b1;
                    if (busy !== 1'b0) begin
                        errors = errors + 1;
                        $display("FAIL test_id=%0d busy at done", test_id);
                    end
                end else if (busy !== 1'b1) begin
                    errors = errors + 1;
                    $display("FAIL test_id=%0d busy dropped without done", test_id);
                end
                @(negedge clk);
                start = 1'b0;
                load_en = 1'b0;
            end
            if (!seen_done) begin
                errors = errors + 1;
                $display("FAIL test_id=%0d timeout expected done within 60 cycles actual=%0d", test_id, cycles);
            end
            if (cycles != expected_cycles) begin
                errors = errors + 1;
                $display("FAIL test_id=%0d cycles expected=%0d actual=%0d", test_id, expected_cycles, cycles);
            end
            // Sample after NBA updates, verify done clears and results hold.
            repeat (2) begin
                @(posedge clk);
                #1;
                if (done !== 1'b0 || busy !== 1'b0) begin
                    errors = errors + 1;
                    $display("FAIL test_id=%0d idle pulse/handshake", test_id);
                end
            end
            check_all_c;
            if (errors == errors_before)
                $display("PASS test_id=%0d size=%0d cycles=%0d", test_id, n, cycles);
            else
                $display("FAIL test_id=%0d size=%0d cycles=%0d", test_id, n, cycles);
        end
    endtask

    initial begin
        clk = 1'b0;
        reset = 1'b1;
        start = 1'b0;
        size_mode = 2'b00;
        load_en = 1'b0;
        load_matrix_b = 1'b0;
        load_index = 6'd0;
        load_data = 8'd0;
        read_index = 6'd0;
        test_id = 0;
        errors = 0;
        for (init_index = 0; init_index < 49; init_index = init_index + 1) begin
            reference_a[init_index] = 8'd0;
            reference_b[init_index] = 8'd0;
            expected_c[init_index] = 19'd0;
        end
        repeat (3) @(negedge clk);
        reset = 1'b0;
        run_case(1, 2'b00, 3, 0);
        run_case(2, 2'b01, 5, 1);
        run_case(3, 2'b10, 7, 1);
        run_case(4, 2'b10, 7, 2);  // Every active C entry must be 455175.
        run_case(5, 2'b00, 3, 4);  // Identity; outer C entries retain 455175.
        run_case(6, 2'b01, 5, 3);  // Zero A; active C entries become zero.
        run_case(7, 2'b11, 0, 0);  // Invalid mode must leave all C intact.
        if (errors == 0)
            $display("PASS tb_matrix_multiplier: all cases completed without mismatches");
        else
            $display("FAIL tb_matrix_multiplier: %0d errors", errors);
        $finish;
    end

    initial begin
        #200000;
        $display("FAIL tb_matrix_multiplier: global timeout test_id=%0d", test_id);
        $finish;
    end
endmodule

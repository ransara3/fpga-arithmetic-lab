// Board-independent unsigned matrix multiplier, plain Verilog-2001.
// DESIGN ASSUMPTION: A and B elements are unsigned 8-bit values.
// size_mode: 00=3x3, 01=5x5, 10=7x7; 11 is invalid.
// Invalid mode: done one clock after acceptance; leave all C entries intact.
// Fixed row stride 7 for A, B, C: index = (row << 3) - row + column.
// To load the top-left 3x3, write indices 0,1,2; 7,8,9; 14,15,16
// to each matrix (load_matrix_b selects B). Read those same C indices.
// Load on rising edges while idle, with load_en=1 and start=0. start has
// priority over load. Ignore loads and start while busy. Latch size on start.
// read_data is asynchronous; read_index >=49 returns zero. Read C after done.
// C holds until that entry is stored by a subsequent operation or reset.
// Seven parallel lanes compute one row, consuming one k per clock.
// Valid latency is size squared clocks after start acceptance (9,25,49).
// A 19-bit accumulator holds 7 terms of 65025, whose sum is 455175.
module matrix_multiplier (
    input wire clk,
    input wire reset,
    input wire start,
    input wire [1:0] size_mode,
    input wire load_en,
    input wire load_matrix_b,
    input wire [5:0] load_index,
    input wire [7:0] load_data,
    input wire [5:0] read_index,
    output wire [18:0] read_data,
    output reg busy,
    output reg done
);
    reg [7:0] matrix_a [0:48];
    reg [7:0] matrix_b [0:48];
    reg [18:0] matrix_c [0:48];
    reg [1:0] size_mode_latched;
    reg [2:0] matrix_size;
    reg [2:0] current_row;
    reg [2:0] dot_product_index;
    wire [15:0] lane_product [0:6];
    reg [18:0] lane_accumulator [0:6];
    wire [15:0] first_lane_product;
    wire [18:0] first_lane_accumulator;
    integer reset_index;
    integer lane_index;
    genvar lane;

    function [5:0] index7;
        input [2:0] row_value;
        input [2:0] column_value;
        begin
            index7 = ({3'b000, row_value} << 3) - {3'b000, row_value}
                     + {3'b000, column_value};
        end
    endfunction

    function [15:0] multiply_shift_add;
        input [7:0] a_value;
        input [7:0] b_value;
        reg [15:0] sum;
        reg [15:0] shifted_a;
        integer bit_index;
        begin
            sum = 16'd0;
            shifted_a = {8'd0, a_value};
            for (bit_index = 0; bit_index < 8; bit_index = bit_index + 1) begin
                if (b_value[bit_index])
                    sum = sum + shifted_a;
                shifted_a = shifted_a << 1;
            end
            multiply_shift_add = sum;
        end
    endfunction

    generate
        for (lane = 0; lane < 7; lane = lane + 1) begin : lanes
            localparam [2:0] COLUMN = lane;
            assign lane_product[lane] = (COLUMN < matrix_size) ?
                multiply_shift_add(matrix_a[index7(current_row, dot_product_index)],
                                   matrix_b[index7(dot_product_index, COLUMN)]) : 16'd0;
        end
    endgenerate

    assign first_lane_product = lane_product[0];
    assign first_lane_accumulator = lane_accumulator[0];
    assign read_data = (read_index < 6'd49) ? matrix_c[read_index] : 19'd0;

    always @(posedge clk) begin
        if (reset) begin
            busy <= 1'b0;
            done <= 1'b0;
            size_mode_latched <= 2'd0;
            matrix_size <= 3'd0;
            current_row <= 3'd0;
            dot_product_index <= 3'd0;
            for (reset_index = 0; reset_index < 49; reset_index = reset_index + 1) begin
                matrix_a[reset_index] <= 8'd0;
                matrix_b[reset_index] <= 8'd0;
                matrix_c[reset_index] <= 19'd0;
            end
            for (reset_index = 0; reset_index < 7; reset_index = reset_index + 1)
                lane_accumulator[reset_index] <= 19'd0;
        end else begin
            done <= 1'b0;
            if (!busy) begin
                if (start) begin
                    busy <= 1'b1;
                    size_mode_latched <= size_mode;
                    case (size_mode)
                        2'b00: matrix_size <= 3'd3;
                        2'b01: matrix_size <= 3'd5;
                        2'b10: matrix_size <= 3'd7;
                        default: matrix_size <= 3'd0;
                    endcase
                    current_row <= 3'd0;
                    dot_product_index <= 3'd0;
                    for (lane_index = 0; lane_index < 7; lane_index = lane_index + 1)
                        lane_accumulator[lane_index] <= 19'd0;
                end else if (load_en && load_index < 6'd49) begin
                    if (load_matrix_b)
                        matrix_b[load_index] <= load_data;
                    else
                        matrix_a[load_index] <= load_data;
                end
            end else if (matrix_size == 3'd0) begin
                busy <= 1'b0;
                done <= 1'b1;
            end else begin
                for (lane_index = 0; lane_index < 7; lane_index = lane_index + 1) begin
                    if (lane_index < matrix_size) begin
                        if (dot_product_index == matrix_size - 3'd1) begin
                            // Include the final product before clearing this row.
                            matrix_c[index7(current_row, lane_index)] <=
                                lane_accumulator[lane_index] + {3'd0, lane_product[lane_index]};
                            lane_accumulator[lane_index] <= 19'd0;
                        end else begin
                            lane_accumulator[lane_index] <= lane_accumulator[lane_index]
                                                            + {3'd0, lane_product[lane_index]};
                        end
                    end
                end
                if (dot_product_index == matrix_size - 3'd1) begin
                    dot_product_index <= 3'd0;
                    if (current_row == matrix_size - 3'd1) begin
                        busy <= 1'b0;
                        done <= 1'b1;
                    end else begin
                        current_row <= current_row + 3'd1;
                    end
                end else begin
                    dot_product_index <= dot_product_index + 3'd1;
                end
            end
        end
    end
endmodule

// Unsigned run-time-width multiplier; plain Verilog-2001.
// mode: 000=8, 001=16, 010=32, 011=64, 100=128 bits.
// Invalid mode: operands become zero; complete with product=0 one clock
// after acceptance. Valid operation latency: width busy clocks.
// Accept start only while idle; latch inputs then. Ignore start while busy.
// Synchronous active-high reset. done pulses once; product holds until a
// later completion (and therefore throughout idle and a new calculation).

module multiplier_shift_add (
    input wire clk,
    input wire reset,
    input wire start,
    input wire [2:0] mode,
    input wire [127:0] operand_a,
    input wire [127:0] operand_b,
    output reg busy,
    output reg done,
    output reg [255:0] product
);
    reg [7:0] selected_width;
    reg [2:0] mode_latched;
    reg [255:0] multiplicand_shift;
    reg [127:0] multiplier_shift;
    reg [255:0] accumulator;
    reg [7:0] iteration_count;
    wire [0:0] current_multiplier_bits;
    wire [255:0] selected_partial_product;
    wire [255:0] next_accumulator;

    function [7:0] decode_width;
        input [2:0] mode_value;
        begin
            case (mode_value)
                3'b000: decode_width = 8'd8;
                3'b001: decode_width = 8'd16;
                3'b010: decode_width = 8'd32;
                3'b011: decode_width = 8'd64;
                3'b100: decode_width = 8'd128;
                default: decode_width = 8'd0;
            endcase
        end
    endfunction

    function [127:0] mask_operand;
        input [127:0] value;
        input [2:0] mode_value;
        begin
            case (mode_value)
                3'b000: mask_operand = {120'd0, value[7:0]};
                3'b001: mask_operand = {112'd0, value[15:0]};
                3'b010: mask_operand = {96'd0, value[31:0]};
                3'b011: mask_operand = {64'd0, value[63:0]};
                3'b100: mask_operand = value;
                default: mask_operand = 128'd0;
            endcase
        end
    endfunction

    assign current_multiplier_bits = multiplier_shift[0:0];
    assign selected_partial_product = current_multiplier_bits ? multiplicand_shift : 256'd0;
    assign next_accumulator = accumulator + selected_partial_product;

    always @(posedge clk) begin
        if (reset) begin
            busy <= 1'b0;
            done <= 1'b0;
            product <= 256'd0;
            selected_width <= 8'd0;
            mode_latched <= 3'd0;
            multiplicand_shift <= 256'd0;
            multiplier_shift <= 128'd0;
            accumulator <= 256'd0;
            iteration_count <= 8'd0;
        end else begin
            done <= 1'b0;
            if (!busy) begin
                if (start) begin
                    busy <= 1'b1;
                    selected_width <= decode_width(mode);
                    mode_latched <= mode;
                    multiplicand_shift <= {128'd0, mask_operand(operand_a, mode)};
                    multiplier_shift <= mask_operand(operand_b, mode);
                    accumulator <= 256'd0;
                    iteration_count <= 8'd0;
                end
            end else if (selected_width == 8'd0) begin
                product <= 256'd0;
                busy <= 1'b0;
                done <= 1'b1;
            end else begin
                accumulator <= next_accumulator;
                multiplicand_shift <= multiplicand_shift << 1;
                multiplier_shift <= multiplier_shift >> 1;
                iteration_count <= iteration_count + 8'd1;
                if (iteration_count == selected_width - 8'd1) begin
                    product <= next_accumulator[255:0];
                    busy <= 1'b0;
                    done <= 1'b1;
                end
            end
        end
    end
endmodule

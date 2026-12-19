// Unsigned restoring divider; mode: 000=8, 001=16, 010=32,
// 011=64, 100=128. Process the selected dividend MSB first.
// Valid nonzero-divisor latency: selected width >> 1 clocks after acceptance.
// Divide by zero: complete one clock after acceptance; quotient is all
// ones in the selected width, remainder is the masked dividend, flag=1.
// Invalid mode: complete one clock after acceptance; quotient=0,
// remainder=0, flag=0. Invalid mode takes precedence over divide by zero.
// Latch inputs on idle start; ignore start while busy. Synchronous reset.
// done is a one-clock pulse. All result outputs hold until completion.
module divider_two_step (
    input wire clk,
    input wire reset,
    input wire start,
    input wire [2:0] mode,
    input wire [127:0] dividend,
    input wire [127:0] divisor,
    output reg busy,
    output reg done,
    output reg [127:0] quotient,
    output reg [127:0] remainder,
    output reg divide_by_zero
);
    reg [2:0] mode_latched;
    reg [7:0] selected_width;
    reg [127:0] dividend_latched;
    reg [127:0] divisor_latched;
    reg [127:0] quotient_mask;
    reg [127:0] dividend_shift;
    reg [128:0] remainder_register;
    reg [127:0] partial_quotient;
    // Counts dividend bits processed (0 through selected width).
    reg [7:0] iteration_count;
    wire incoming_dividend_bit;
    wire [128:0] trial_remainder;
    wire subtraction_decision;
    wire [128:0] next_remainder;
    wire [127:0] next_partial_quotient;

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

    assign incoming_dividend_bit = dividend_shift[127];
    assign trial_remainder = {remainder_register[127:0], incoming_dividend_bit};
    assign subtraction_decision = (trial_remainder >= {1'b0, divisor_latched});
    assign next_remainder = subtraction_decision ?
                            trial_remainder - {1'b0, divisor_latched} : trial_remainder;
    assign next_partial_quotient = {partial_quotient[126:0], subtraction_decision};
    // Second restoring step consumes the next original dividend bit.
    wire incoming_dividend_bit_second;
    wire [128:0] trial_remainder_second;
    wire subtraction_decision_second;
    wire [128:0] next_remainder_second;
    wire [127:0] next_partial_quotient_second;
    assign incoming_dividend_bit_second = dividend_shift[126];
    assign trial_remainder_second = {next_remainder[127:0], incoming_dividend_bit_second};
    assign subtraction_decision_second = (trial_remainder_second >= {1'b0, divisor_latched});
    assign next_remainder_second = subtraction_decision_second ?
                                  trial_remainder_second - {1'b0, divisor_latched} :
                                  trial_remainder_second;
    assign next_partial_quotient_second = {next_partial_quotient[126:0], subtraction_decision_second};

    always @(posedge clk) begin
        if (reset) begin
            busy <= 1'b0;
            done <= 1'b0;
            quotient <= 128'd0;
            remainder <= 128'd0;
            divide_by_zero <= 1'b0;
            mode_latched <= 3'd0;
            selected_width <= 8'd0;
            dividend_latched <= 128'd0;
            divisor_latched <= 128'd0;
            quotient_mask <= 128'd0;
            dividend_shift <= 128'd0;
            remainder_register <= 129'd0;
            partial_quotient <= 128'd0;
            iteration_count <= 8'd0;
        end else begin
            done <= 1'b0;
            if (!busy) begin
                if (start) begin
                    busy <= 1'b1;
                    mode_latched <= mode;
                    selected_width <= decode_width(mode);
                    dividend_latched <= mask_operand(dividend, mode);
                    divisor_latched <= mask_operand(divisor, mode);
                    quotient_mask <= mask_operand({128{1'b1}}, mode);
                    // Align selected MSB with bit 127. Invalid modes align zero.
                    dividend_shift <= mask_operand(dividend, mode) << (8'd128 - decode_width(mode));
                    remainder_register <= 129'd0;
                    partial_quotient <= 128'd0;
                    iteration_count <= 8'd0;
                end
            end else if (selected_width == 8'd0) begin
                quotient <= 128'd0;
                remainder <= 128'd0;
                divide_by_zero <= 1'b0;
                busy <= 1'b0;
                done <= 1'b1;
            end else if (divisor_latched == 128'd0) begin
                quotient <= quotient_mask;
                remainder <= dividend_latched;
                divide_by_zero <= 1'b1;
                busy <= 1'b0;
                done <= 1'b1;
            end else begin
                remainder_register <= next_remainder_second;
                partial_quotient <= next_partial_quotient_second;
                dividend_shift <= dividend_shift << 2;
                iteration_count <= iteration_count + 8'd2;
                if (iteration_count == selected_width - 8'd2) begin
                    quotient <= next_partial_quotient_second;
                    remainder <= next_remainder_second[127:0];
                    divide_by_zero <= 1'b0;
                    busy <= 1'b0;
                    done <= 1'b1;
                end
            end
        end
    end
endmodule

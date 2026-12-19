// Physical I/O for the shared GUI/switch calculator. No arithmetic or CPU path.
// BTN0/1 capture operands, BTN2 selects manual operation, BTN3 starts pending job.
module demo_board_calc #(
    parameter integer DEBOUNCE_CYCLES = 250000
)(
    input wire clk, reset,
    input wire [3:0] switches, buttons,
    output wire [3:0] button_level, button_pressed,
    output wire [3:0] switches_sync,
    input wire active, valid,
    input wire [1:0] operation,
    input wire [3:0] preview,
    input wire [255:0] product_base, product_fast,
    input wire [127:0] quotient_base, quotient_fast, remainder_base, remainder_fast,
    input wire zero_base, zero_fast, done_base, done_fast, matrix_done,
    output reg [3:0] leds
);
    (* ASYNC_REG = "TRUE" *) reg [3:0] sw_meta, sw_sync;
    assign switches_sync = sw_sync;
    demo_debounce #(.STABLE_CYCLES(DEBOUNCE_CYCLES)) debounce (
        .clk(clk), .reset(reset), .buttons(buttons),
        .level(button_level), .pressed(button_pressed)
    );
    wire matching = (operation == 0) ? product_base == product_fast :
        (operation == 1) && quotient_base == quotient_fast &&
        remainder_base == remainder_fast && zero_base == zero_fast;
    always @(posedge clk) begin
        if (reset) begin sw_meta <= 0; sw_sync <= 0; end
        else begin sw_meta <= switches; sw_sync <= sw_meta; end
    end
    always @* begin
        leds = preview;
        if (active) leds = 0;
        else if (valid) begin
            if (operation == 2) leds = {3'd0, matrix_done};
            else if (sw_sync[3])
                leds = {(operation==1) && (zero_base || zero_fast),
                        matching, done_fast, done_base};
            else if (operation == 0) begin
                case (sw_sync[1:0])
                    0: leds = product_base[3:0];
                    1: leds = product_base[7:4];
                    2: leds = product_fast[3:0];
                    3: leds = product_fast[7:4];
                endcase
            end else if (operation == 1) begin
                case (sw_sync[1:0])
                    0: leds = quotient_base[3:0];
                    1: leds = remainder_base[3:0];
                    2: leds = quotient_fast[3:0];
                    3: leds = remainder_fast[3:0];
                endcase
            end else leds = {3'd0, matrix_done};
        end
    end
endmodule

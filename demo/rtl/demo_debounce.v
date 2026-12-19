// Synchronize four asynchronous active-high buttons and emit one pulse per press.
module demo_debounce #(
    parameter integer STABLE_CYCLES = 250000
)(
    input wire clk,
    input wire reset,
    input wire [3:0] buttons,
    output reg [3:0] level,
    output reg [3:0] pressed
);
    localparam integer CW = (STABLE_CYCLES <= 1) ? 1 : $clog2(STABLE_CYCLES);
    (* ASYNC_REG = "TRUE" *) reg [3:0] meta, sync;
    reg [CW-1:0] count [0:3];
    integer i;
    always @(posedge clk) begin
        if (reset) begin
            meta <= 0;
            sync <= 0;
            level <= 0;
            pressed <= 0;
            for (i = 0; i < 4; i = i + 1) count[i] <= 0;
        end else begin
            meta <= buttons;
            sync <= meta;
            pressed <= 0;
            for (i = 0; i < 4; i = i + 1) begin
                if (sync[i] == level[i]) count[i] <= 0;
                else if (count[i] == STABLE_CYCLES - 1) begin
                    level[i] <= sync[i];
                    pressed[i] <= sync[i];
                    count[i] <= 0;
                end else count[i] <= count[i] + 1'b1;
            end
        end
    end
endmodule

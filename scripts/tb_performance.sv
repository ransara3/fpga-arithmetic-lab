`timescale 1ns/1ps
// Independent throughput instrumentation. Original self-checking TBs still run.
// Continuous start measures actual acceptance intervals at the module boundary.
module tb_performance;
    reg clk=0, reset=1, start=0;
    reg [2:0] mode=0;
    wire busy, done;
    always #5 clk=~clk;
`ifdef MATRIX
    reg [1:0] size_mode=0;
    `CORE dut(.clk(clk),.reset(reset),.start(start),.size_mode(size_mode),
        .load_en(1'b0),.load_matrix_b(1'b0),.load_index(6'd0),.load_data(8'd0),
        .read_index(6'd0),.read_data(),.busy(busy),.done(done));
`elsif DIVIDER
    `CORE dut(.clk(clk),.reset(reset),.start(start),.mode(mode),
        .dividend(128'd13),.divisor(128'd3),.quotient(),.remainder(),
        .divide_by_zero(),.busy(busy),.done(done));
`else
    `CORE dut(.clk(clk),.reset(reset),.start(start),.mode(mode),
        .operand_a(128'd13),.operand_b(128'd11),.product(),.busy(busy),.done(done));
`endif
    integer cfg, limit, tick, accepted, completed, last_accept, first_latency, first_ii;
    integer starts[0:2];
    initial begin
`ifdef MATRIX
        limit=3;
`else
        limit=5;
`endif
        for (cfg=0; cfg<limit; cfg=cfg+1) begin
            @(negedge clk); reset=1; start=0;
            repeat(2) @(negedge clk);
            reset=0; mode=cfg;
`ifdef MATRIX
            size_mode=cfg;
`endif
            start=1; accepted=0; completed=0; tick=0; last_accept=-1;
            first_latency=-1; first_ii=-1;
            while (completed<3 && tick<1000) begin
                @(posedge clk);
                // Pre-NBA sample defines the actual acceptance edge.
                if (start && !busy) begin
                    if (accepted>=3) $fatal(1,"unexpected fourth acceptance");
                    starts[accepted]=tick;
                    if (last_accept>=0) begin
                        if(first_ii<0) first_ii=tick-last_accept;
                        else if(first_ii!=tick-last_accept) $fatal(1,"variable II");
                    end
                    last_accept=tick;
                    accepted=accepted+1;
                end
                #1;
                if (done) begin
                    if (completed>=accepted) $fatal(1,"done without acceptance");
                    if(first_latency<0) first_latency=tick-starts[completed];
                    else if(first_latency!=tick-starts[completed]) $fatal(1,"variable latency");
                    completed=completed+1;
                end
                @(negedge clk);
                if (accepted==3) start=0;
                tick=tick+1;
            end
            if(completed!=3 || accepted!=3 || first_ii<1) $fatal(1,"measurement timeout");
            $display("PERF configuration=%0d latency_cycles=%0d initiation_interval_cycles=%0d samples=%0d",cfg,first_latency,first_ii,completed);
        end
        $display("PASS tb_performance: all measurements completed");
        $finish;
    end
    initial begin #1000000; $fatal(1,"global timeout"); end
endmodule

`timescale 1ns/1ps
// Documentation-only trace bench; original RTL and regression benches are read-only.
module rtl_examples;
  reg clk=0; always #5 clk=~clk;
  reg reset=1, start=0; reg [2:0] mode=0;
  reg [127:0] a=13,b=11,x=173,d=13;
  wire bs,ds,br,dr,bd,dd,bt,dt,z1,z2;
  wire [255:0] ps,pr; wire [127:0] q1,r1,q2,r2;
  multiplier_shift_add sa(clk,reset,start,mode,a,b,bs,ds,ps);
  multiplier_radix4 r4(clk,reset,start,mode,a,b,br,dr,pr);
  divider_restoring dv(clk,reset,start,mode,x,d,bd,dd,q1,r1,z1);
  divider_two_step tv(clk,reset,start,mode,x,d,bt,dt,q2,r2,z2);
  reg ms=0,le=0,lb=0; reg [1:0] sm=0;
  reg [5:0] li=0,ri=0; reg [7:0] ld=0;
  wire [18:0] rd; wire mb,md;
  matrix_multiplier mm(clk,reset,ms,sm,le,lb,li,ld,ri,rd,mb,md);
  integer c,i,j,m,w,n,cycles;
  reg [15:0] p0,p1,p2;
  task tick; begin @(posedge clk); #1; end endtask
  task scalar_trace;
    input integer edge_number;
    begin
      $display("SA,%0d,%0d,%0d,%0d,%0d,%0d,%0d,%0d",edge_number,sa.multiplicand_shift,sa.multiplier_shift,sa.accumulator,sa.iteration_count,bs,ds,ps);
      $display("R4,%0d,%0d,%0d,%0d,%0d,%0d,%0d,%0d",edge_number,r4.multiplicand_shift,r4.multiplier_shift,r4.accumulator,r4.iteration_count,br,dr,pr);
      $display("DV,%0d,%0d,%0d,%0d,%0d,%0d,%0d,%0d,%0d,%0d",edge_number,dv.remainder_register,dv.partial_quotient,dv.iteration_count,dv.dividend_shift>>120,bd,dd,q1,r1,z1);
      $display("TV,%0d,%0d,%0d,%0d,%0d,%0d,%0d,%0d,%0d,%0d",edge_number,tv.remainder_register,tv.partial_quotient,tv.iteration_count,tv.dividend_shift>>120,bt,dt,q2,r2,z2);
    end
  endtask
  initial begin
    tick; @(negedge clk); reset=0; start=1; tick; scalar_trace(0);
    @(negedge clk); start=0;
    for(c=1;c<=9;c=c+1) begin tick; scalar_trace(c); end
    if(ps!==143 || pr!==143 || q1!==13 || q2!==13 || r1!==4 || r2!==4) $fatal(1,"Scalar example failed");
    // Load the documented 3x3 values into both input arrays at fixed stride seven.
    for(j=0;j<2;j=j+1) begin
      for(i=0;i<9;i=i+1) begin
        @(negedge clk); le=1;lb=j;li=(i/3)*7+i%3;ld=i+1; tick;
      end
    end
    @(negedge clk);le=0;ms=1;sm=0;tick;
    $display("MM,0,%0d,%0d,%0d,%0d,%0d,%0d,%0d",mm.current_row,mm.dot_product_index,mm.lane_accumulator[0],mm.lane_accumulator[1],mm.lane_accumulator[2],mb,md);
    @(negedge clk);ms=0;
    for(c=1;c<=9;c=c+1) begin
      p0=mm.lane_product[0];p1=mm.lane_product[1];p2=mm.lane_product[2];
      tick;
      $display("MM,%0d,%0d,%0d,%0d,%0d,%0d,%0d,%0d,%0d,%0d,%0d",c,mm.current_row,mm.dot_product_index,mm.lane_accumulator[0],mm.lane_accumulator[1],mm.lane_accumulator[2],mb,md,p0,p1,p2);
      if(mm.lane_accumulator[3]!==0 || mm.lane_product[6]!==0) $fatal(1,"Inactive lane changed");
      @(negedge clk);
    end
    for(i=0;i<9;i=i+1) begin
      ri=(i/3)*7+i%3; #1;
      $display("C,%0d,%0d",ri,rd);
    end
    ri=49;#1;if(rd!==0) $fatal(1,"Out of range read");
    tick;if(md!==0) $fatal(1,"done pulse");
    // Invalid matrix size must preserve the result matrix.
    @(negedge clk);sm=3;ms=1;tick;
    @(negedge clk);ms=0;tick;
    if(!md || mb || mm.matrix_c[16]!==150) $fatal(1,"Invalid matrix mode semantics");
    $display("CHECK,matrix_invalid_preserves_C,PASS");
    // Check all scalar width latencies on the actual RTL, with changed live
    // operands/mode and a start while busy to validate acceptance latching.
    for(m=0;m<5;m=m+1) begin
      @(negedge clk);reset=1;tick;
      @(negedge clk);reset=0;mode=m;a=13;b=11;x=173;d=13;start=1;tick;
      w=8<<m;
      @(negedge clk);mode=7;a=0;b=0;x=0;d=0;start=1;
      for(c=1;c<=w;c=c+1) begin
        tick;
        if(ds!==(c==w) || dd!==(c==w) || dr!==(c==w/2) || dt!==(c==w/2)) $fatal(1,"Width latency mismatch mode %0d cycle %0d",m,c);
        if(c==w/2 && (pr!==143 || q2!==13 || r2!==4 || z2!==0)) $fatal(1,"Two-bit result mismatch");
        if(c==1) begin @(negedge clk);start=0; end
      end
      if(ps!==143 || q1!==13 || r1!==4 || z1!==0) $fatal(1,"Single-bit result mismatch");
      $display("CHECK,width_%0d_cycles_%0d_%0d,PASS",w,w,w/2);
    end
    // 8-bit divisor zero; output flag/result must hold through next acceptance.
    @(negedge clk);mode=0;a=13;b=11;x=173;d=256;start=1;tick;
    @(negedge clk);start=0;tick;
    if(!dd || !dt || q1!==255 || q2!==255 || r1!==173 || r2!==173 || !z1 || !z2) $fatal(1,"Masked divide by zero");
    repeat(8)tick;
    @(negedge clk);mode=7;d=0;start=1;tick;
    if(q1!==255 || r1!==173 || !z1) $fatal(1,"Results must hold on acceptance");
    @(negedge clk);start=0;tick;
    if(!ds || !dr || !dd || !dt || ps!==0 || pr!==0 || q1!==0 || q2!==0 || r1!==0 || r2!==0 || z1 || z2) $fatal(1,"Invalid-mode precedence");
    $display("CHECK,masked_zero_and_invalid_precedence,PASS");
    // Matrix dimension cycles 5 and 7 on existing fixed arrays (no new loads).
    for(m=1;m<3;m=m+1) begin
      @(negedge clk);sm=m;ms=1;tick;
      n=(m==1)?5:7;
      @(negedge clk);ms=0;sm=3;le=1;lb=0;li=0;ld=255;
      for(c=1;c<=n*n;c=c+1) begin
        tick;
        if(md!==(c==n*n)) $fatal(1,"Matrix dimension latency mismatch");
      end
      if(mm.matrix_a[0]!==0) $fatal(1,"Busy load changed A");
      @(negedge clk);le=0;
      $display("CHECK,matrix_%0d_cycles_%0d,PASS",n,n*n);
    end
    $display("PASS,documentation RTL examples and branch checks");
    $finish;
  end
  initial begin #100000; $fatal(1,"Timeout"); end
endmodule

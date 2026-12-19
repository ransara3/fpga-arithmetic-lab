`timescale 1ns/1ps
module tb_demo_board_calc;
 reg clk=0;always #5 clk=~clk;
 reg reset=1;reg [3:0] switches=0,buttons=0;
 wire [3:0] level,pressed,sw,leds;
 reg active=0,valid=0;reg [1:0] op=0;reg [3:0] preview=0;
 reg [255:0] p0=143,p1=143;reg [127:0] q0=4,q1=4,r0=1,r1=1;
 reg z0=0,z1=0;integer pulses=0;
 demo_board_calc #(.DEBOUNCE_CYCLES(4)) dut(
  .clk(clk),.reset(reset),.switches(switches),.buttons(buttons),
  .button_level(level),.button_pressed(pressed),.switches_sync(sw),
  .active(active),.valid(valid),.operation(op),.preview(preview),
  .product_base(p0),.product_fast(p1),.quotient_base(q0),.quotient_fast(q1),
  .remainder_base(r0),.remainder_fast(r1),.zero_base(z0),.zero_fast(z1),
  .done_base(1'b1),.done_fast(1'b1),.matrix_done(1'b1),.leds(leds));
 always @(posedge clk)if(pressed[3])pulses=pulses+1;
 task ticks(input integer n);begin repeat(n)@(negedge clk);end endtask
 task page(input [3:0] s,input [3:0] expected);
  begin @(negedge clk);switches=s;ticks(4);#1;if(leds!==expected)$fatal(1,"LED page %h",s);end
 endtask
 initial begin
  ticks(4);reset=0;ticks(4);preview=13;#1;if(leds!==13)$fatal(1,"Preview");
  buttons=8;ticks(1);buttons=0;ticks(10);if(pulses)$fatal(1,"Bounce accepted");
  buttons=8;ticks(25);if(pulses!=1)$fatal(1,"Held button repeated");buttons=0;ticks(10);
  valid=1;page(0,15);page(1,8);page(2,15);page(3,8);page(8,7);
  p1=144;page(8,3);p1=143;
  op=1;page(0,4);page(1,1);page(2,4);page(3,1);page(8,7);
  z0=1;z1=1;page(8,15);
  op=2;page(0,1);page(8,1);
  active=1;#1;if(leds!==0)$fatal(1,"Active LEDs");
  reset=1;switches=0;buttons=0;ticks(3);reset=0;ticks(6);if(level||pressed||sw)$fatal(1,"Input reset");
  $display("PASS tb_demo_board_calc: synchronizers, debounce, one press, result pages, mismatch/zero/matrix status");$finish;
 end
 initial begin #200000;$fatal(1,"UI timeout");end
endmodule

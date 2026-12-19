`timescale 1ns/1ps
module tb_demo_axi;
 reg clk=0;always #5 clk=~clk;
 reg resetn=0;
 reg [11:0] awaddr=0,araddr=0;reg awvalid=0,wvalid=0,bready=0,arvalid=0,rready=0;
 reg [31:0] wdata=0;reg [3:0] wstrb=15;
 reg [3:0] board_sw=0,board_btn=0;wire [3:0] board_led;
 wire awready,wready,bvalid,arready,rvalid;wire [1:0] bresp,rresp;wire [31:0] rdata;
 demo_axi #(.BOARD_DEBOUNCE_CYCLES(2)) dut(.aclk(clk),.aresetn(resetn),.board_sw(board_sw),.board_btn(board_btn),.board_led(board_led),.s_axi_awaddr(awaddr),.s_axi_awvalid(awvalid),.s_axi_awready(awready),
 .s_axi_wdata(wdata),.s_axi_wstrb(wstrb),.s_axi_wvalid(wvalid),.s_axi_wready(wready),
 .s_axi_bresp(bresp),.s_axi_bvalid(bvalid),.s_axi_bready(bready),
 .s_axi_araddr(araddr),.s_axi_arvalid(arvalid),.s_axi_arready(arready),
 .s_axi_rdata(rdata),.s_axi_rresp(rresp),.s_axi_rvalid(rvalid),.s_axi_rready(rready));
 task automatic write_reg(input [11:0] addr,input [31:0] data,input integer order=0,input [1:0] expected=0);
  begin
   fork
    begin
     repeat(order==1?3:0) @(negedge clk);
     @(negedge clk);awaddr=addr;awvalid=1;
     do @(posedge clk);while(!awready);
     @(negedge clk);awvalid=0;
    end
    begin
     repeat(order==2?3:0) @(negedge clk);
     @(negedge clk);wdata=data;wvalid=1;
     do @(posedge clk);while(!wready);
     @(negedge clk);wvalid=0;
    end
   join
   wait(bvalid);#1;if(bresp!==expected)$fatal(1,"BRESP addr %h got %d expected %d",addr,bresp,expected);
   repeat(2)begin @(posedge clk);#1;if(!bvalid||bresp!==expected)$fatal(1,"B backpressure");end
   @(negedge clk);bready=1;@(negedge clk);bready=0;
  end
 endtask
 task automatic read_reg(input [11:0] addr,output [31:0] data,input [1:0] expected=0);
  reg [31:0] held;
  begin
   @(negedge clk);araddr=addr;arvalid=1;
   do @(posedge clk);while(!arready);
   @(negedge clk);arvalid=0;wait(rvalid);#1;held=rdata;
   if(rresp!==expected)$fatal(1,"RRESP %h",addr);
   repeat(2)begin @(posedge clk);#1;if(!rvalid||rdata!==held)$fatal(1,"R backpressure");end
   data=held;@(negedge clk);rready=1;@(negedge clk);rready=0;
  end
 endtask
 task automatic setup_scalar(input integer op,input integer mode,input [127:0] a,input [127:0] b);
  integer i;begin
   for(i=0;i<4;i=i+1)begin write_reg('h10+4*i,a[i*32+:32],i%3);write_reg('h20+4*i,b[i*32+:32],i%3);end
   write_reg(8,(op<<4)|mode);write_reg(0,1);
  end
 endtask
 task automatic wait_complete(input [31:0] mask);
  reg [31:0] s;integer k;begin
   s=1;k=0;while((s&(mask|1))!=mask && k<40)begin read_reg(4,s);k=k+1;end
   if(k==40)$fatal(1,"completion timeout %h",s);
  end
 endtask
 task automatic check_wide(input [11:0] base,input [255:0] expected,input integer words);
  reg [31:0] v;integer i;begin
   for(i=0;i<words;i=i+1)begin read_reg(base+4*i,v);if(v!==expected[i*32+:32])$fatal(1,"result %h expected %h got %h",base+4*i,expected[i*32+:32],v);end
  end
 endtask
 task automatic check_cycles(input [11:0] addr,input integer expected);
  reg [31:0] v;begin read_reg(addr,v);if(v!==expected)$fatal(1,"cycles %h expected %d got %d",addr,expected,v);end
 endtask
 task board_press(input [3:0] switches,input [3:0] button);
  begin
   @(negedge clk);board_sw=switches;repeat(3)@(negedge clk);
   board_btn=button;repeat(6)@(negedge clk);board_btn=0;repeat(6)@(negedge clk);
  end
 endtask
 reg [31:0] v;reg [127:0] a,b;reg [255:0] p;integer i,j,k,n,expected;
 initial begin
  repeat(4)@(negedge clk);resetn=1;
  read_reg('hc,v);if(v!==32'h44534431)$fatal(1,"ID");
  read_reg('he0,v);if(v!==32'h42544e33)$fatal(1,"Physical controls feature ID");
  setup_scalar(0,0,13,11);wait_complete(6);
  check_wide('h40,143,8);check_wide('h60,143,8);check_cycles('hc0,8);check_cycles('hc4,4);
  setup_scalar(1,0,13,3);wait_complete('h18);
  check_wide('h80,4,4);check_wide('h90,1,4);check_wide('ha0,4,4);check_wide('hb0,1,4);check_cycles('hc8,8);check_cycles('hcc,4);
  setup_scalar(1,4,128'hf123456789abcdef0123456789abcdef,0);wait_complete('h18);
  check_wide('h80,{128'd0,{128{1'b1}}},4);check_wide('ha0,{128'd0,{128{1'b1}}},4);
  check_wide('h90,256'hf123456789abcdef0123456789abcdef,4);check_wide('hb0,256'hf123456789abcdef0123456789abcdef,4);
  read_reg(4,v);if(v[9:8]!==3)$fatal(1,"zero flags");check_cycles('hc8,1);check_cycles('hcc,1);
  a=128'hf123456789abcdef0123456789abcdef;b=128'h8123456789abcdef0000000000000003;p={128'd0,a}*{128'd0,b};
  setup_scalar(0,4,a,b);
  write_reg(0,1,0,2);write_reg('h10,0,0,2);write_reg(0,8); // cancel is safely ignored while active // active operation protected
  // Shared datapaths reject physical captures while a GUI computation is active.
  board_press(13,1);board_press(11,2);board_press(0,8);
  if(dut.pending_a!==a || dut.pending_b!==b || dut.pending_mode!==4)
   $fatal(1,"Physical buttons changed an active GUI job");
  // Observe fast result while baseline is still working.
  wait(dut.flags[1]);#1;if(dut.flags[0]||!dut.active||dut.product1!==p)$fatal(1,"independent fast completion");
  wait_complete(6);check_wide('h40,p,8);check_wide('h60,p,8);check_cycles('hc0,128);check_cycles('hc4,64);
  setup_scalar(1,4,a,b);wait_complete('h18);check_wide('h80,a/b,4);check_wide('ha0,a/b,4);check_wide('h90,a%b,4);check_wide('hb0,a%b,4);
  for(n=3;n<=7;n=n+2)begin
   for(i=0;i<n;i=i+1)for(j=0;j<n;j=j+1)begin
    write_reg('h400+4*(i*7+j),i*n+j+1);write_reg('h500+4*(i*7+j),n*n-i*n-j);
   end
   write_reg(8,'h20+(n-3)/2);write_reg(0,1);wait_complete('h20);check_cycles('hd0,n*n);
   for(i=0;i<n;i=i+1)for(j=0;j<n;j=j+1)begin
    expected=0;for(k=0;k<n;k=k+1)expected=expected+(i*n+k+1)*(n*n-k*n-j);
    read_reg('h600+4*(i*7+j),v);if(v!==expected)$fatal(1,"matrix %d,%d n=%d expected %d got %d",i,j,n,expected,v);
   end
  end
  // Byte strobes and unmapped/misaligned accesses.
  write_reg(8,0);wstrb=1;write_reg('h10,'hffff000d);wstrb=15;
  write_reg('h20,11);write_reg(0,1);wait_complete(6);check_wide('h40,143,8);
  write_reg(8,7);write_reg(0,1,0,2);read_reg('hfff,v,2);write_reg('h300,0,0,2);
  @(negedge clk);resetn=0;repeat(2)@(negedge clk);resetn=1;read_reg(4,v);if(v!==1024)$fatal(1,"reset");
  // GUI upload arms a job without executing it, even over a long idle period.
  write_reg(0,4);read_reg(4,v);if(!(v&2048))$fatal(1,"BEGIN lock");
  write_reg('h10,13);write_reg('h20,11);write_reg(8,0);write_reg(0,2);
  repeat(40)@(negedge clk);read_reg(4,v);
  if((v&1025)!==1024 || (v&62)!==0)$fatal(1,"Upload started without BTN3");
  board_press(0,8);wait_complete(6);check_wide('h40,143,8);check_wide('h60,143,8);
  check_cycles('hc0,8);check_cycles('hc4,4);
  read_reg('he8,v);expected=v;
  @(negedge clk);board_sw=1;repeat(4)@(negedge clk);#1;
  if(board_led!==8)$fatal(1,"Uploaded result high LED page");
  read_reg('he8,v);if(v!==expected)$fatal(1,"LED paging changed captured state");
  board_press(9,1);board_press(7,2);
  read_reg('h100,v);if(v!==9)$fatal(1,"Captured A readback");
  read_reg('h110,v);if(v!==7)$fatal(1,"Captured B readback");
  read_reg('he4,v);if(v!==0)$fatal(1,"Switch source/mode");
  board_press(0,4);if(board_led!==1)$fatal(1,"Divide selection preview");read_reg('he4,v);if(v!=='h10)$fatal(1,"BTN2 selects divide");
  board_press(0,8);wait_complete('h18);check_wide('h80,1,4);check_wide('h90,2,4);
  check_wide('ha0,1,4);check_wide('hb0,2,4);
  board_press(0,4);board_press(0,8);wait_complete(6);check_wide('h40,63,8);
  board_press(0,2);board_press(0,4);board_press(0,8);wait_complete('h18);
  check_wide('h80,255,4);check_wide('h90,9,4);
  @(negedge clk);board_sw=8;repeat(4)@(negedge clk);#1;if(board_led!==15)$fatal(1,"Zero LED status");
  // Holding an early BTN3 through ARM must not execute: a fresh press is required.
  write_reg(0,4);board_press(2,1);if(dut.manual_a!==9)$fatal(1,"Capture during upload");
  for(i=0;i<4;i=i+1)begin write_reg('h10+4*i,a[i*32+:32]);write_reg('h20+4*i,b[i*32+:32]);end
  write_reg(8,4);@(negedge clk);board_btn=8;repeat(8)@(negedge clk);
  write_reg(0,2);repeat(40)@(negedge clk);read_reg(4,v);
  if((v&1025)!==1024)$fatal(1,"Held early BTN3 executed upload");
  @(negedge clk);board_btn=0;repeat(8)@(negedge clk);
  board_press(0,8);wait_complete(6);check_wide('h40,p,8);check_wide('h60,p,8);
  // Matrix upload also waits for BTN3. Inputs are readable for GUI synchronization.
  write_reg(0,4);
  for(i=0;i<3;i=i+1)for(j=0;j<3;j=j+1)begin
   write_reg('h400+4*(7*i+j),3*i+j+1);write_reg('h500+4*(7*i+j),9-3*i-j);
  end
  write_reg(8,'h20);write_reg(0,2);repeat(30)@(negedge clk);read_reg(4,v);
  if(!(v&1024)||(v&1))$fatal(1,"Matrix did not wait for BTN3");
  read_reg('h420,v);if(v!==5)$fatal(1,"Matrix A input readback");
  read_reg('h520,v);if(v!==5)$fatal(1,"Matrix B input readback");
  board_press(0,8);wait_complete('h20);check_cycles('hd0,9);
  read_reg('h600,v);if(v!==30)$fatal(1,"Button matrix output");
  read_reg('h640,v);if(v!==90)$fatal(1,"Button matrix last output");
  write_reg(0,4);write_reg(8,0);write_reg(0,2);write_reg(0,8);
  read_reg('hf0,v);expected=v;board_press(0,8);read_reg('hf0,v);
  if(v!==expected)$fatal(1,"Cancelled upload ran");
  $display("PASS tb_demo_axi: arithmetic, independent done, matrix, AXI skew/backpressure, protection, reset, atomic uploads, shared switch inputs, BTN3 scalar/matrix starts, captured-input readback, cancel");$finish;
 end
 initial begin #2000000;$fatal(1,"global timeout");end
endmodule

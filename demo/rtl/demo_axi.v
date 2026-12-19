// AXI4-Lite and physical controls share the SAME five original arithmetic cores.
// GUI uploads are staged, atomically armed, and started by debounced BTN3.
module demo_axi #(parameter integer BOARD_DEBOUNCE_CYCLES = 250000) (
 (* X_INTERFACE_INFO = "xilinx.com:signal:clock:1.0 aclk CLK", X_INTERFACE_PARAMETER = "ASSOCIATED_BUSIF s_axi, ASSOCIATED_RESET aresetn, FREQ_HZ 25000000" *)
 input wire aclk,
 (* X_INTERFACE_INFO = "xilinx.com:signal:reset:1.0 aresetn RST", X_INTERFACE_PARAMETER = "POLARITY ACTIVE_LOW" *)
 input wire aresetn,
 input wire [3:0] board_sw, board_btn, output wire [3:0] board_led,
 input wire [11:0] s_axi_awaddr, input wire s_axi_awvalid, output wire s_axi_awready,
 input wire [31:0] s_axi_wdata, input wire [3:0] s_axi_wstrb,
 input wire s_axi_wvalid, output wire s_axi_wready,
 output reg [1:0] s_axi_bresp, output reg s_axi_bvalid, input wire s_axi_bready,
 input wire [11:0] s_axi_araddr, input wire s_axi_arvalid, output wire s_axi_arready,
 output reg [31:0] s_axi_rdata, output reg [1:0] s_axi_rresp,
 output reg s_axi_rvalid, input wire s_axi_rready
);
 reg awheld, wheld; reg [11:0] wa; reg [31:0] wd; reg [3:0] ws;
 assign s_axi_awready = !awheld && !s_axi_bvalid;
 assign s_axi_wready = !wheld && !s_axi_bvalid;
 assign s_axi_arready = !s_axi_rvalid;
 wire commit = awheld && wheld && !s_axi_bvalid;
 wire control_commit = commit && wa==0 && ws[0];
 wire reset = !aresetn;
 // AXI staging data never reaches cores until a complete job is armed/launched.
 reg [127:0] a,b; reg [2:0] mode; reg [1:0] op;
 reg [127:0] pending_a,pending_b,run_a,run_b;
 reg [2:0] pending_mode,run_mode;
 reg [1:0] pending_op,run_op;
 reg source_gui,armed,uploading,active;
 reg [3:0] manual_a,manual_b,preview;
 reg manual_div;
 reg [31:0] revision,run_id,ticks;
 reg [4:0] flags;
 reg start_mul,start_div,start_mat;
 wire [4:0] done,busy;
 wire [255:0] p0,p1;wire [127:0] q0,q1,r0,r1;wire z0,z1;
 reg [255:0] product0,product1;
 reg [127:0] quotient0,quotient1,remainder0,remainder1;
 reg zero0,zero1;reg [31:0] cycles[0:4];
 wire [3:0] switches_sync,button_level,button_pressed;
 wire selected_done = pending_op==0 ? (&flags[1:0]) :
                      pending_op==1 ? (&flags[3:2]) : flags[4];
 demo_board_calc #(.DEBOUNCE_CYCLES(BOARD_DEBOUNCE_CYCLES)) physical_calc (
    .clk(aclk),.reset(reset),.switches(board_sw),.buttons(board_btn),
    .button_level(button_level),.button_pressed(button_pressed),.switches_sync(switches_sync),
    .active(active),.valid(selected_done && !armed && !uploading),.operation(pending_op),.preview(preview),
    .product_base(product0),.product_fast(product1),
    .quotient_base(quotient0),.quotient_fast(quotient1),
    .remainder_base(remainder0),.remainder_fast(remainder1),
    .zero_base(zero0),.zero_fast(zero1),
    .done_base(pending_op==1 ? flags[2] : flags[0]),
    .done_fast(pending_op==1 ? flags[3] : flags[1]),.matrix_done(flags[4]),.leds(board_led)
 );
 wire matload = commit && !active && wa[1:0]==0 && ws[0] &&
   ((wa>=12'h400 && wa<12'h4c4)||(wa>=12'h500 && wa<12'h5c4));
 reg [7:0] matrix_a_shadow[0:48],matrix_b_shadow[0:48];
 wire [18:0] mc;
 matrix_multiplier mat(.clk(aclk),.reset(reset),.start(start_mat),.size_mode(run_mode[1:0]),
    .load_en(matload),.load_matrix_b(wa[8]),.load_index(wa[7:2]),.load_data(wd[7:0]),
    .read_index(s_axi_araddr[7:2]),.read_data(mc),.busy(busy[4]),.done(done[4]));
 multiplier_shift_add m0(.clk(aclk),.reset(reset),.start(start_mul),.mode(run_mode),.operand_a(run_a),.operand_b(run_b),.busy(busy[0]),.done(done[0]),.product(p0));
 multiplier_radix4 m1(.clk(aclk),.reset(reset),.start(start_mul),.mode(run_mode),.operand_a(run_a),.operand_b(run_b),.busy(busy[1]),.done(done[1]),.product(p1));
 divider_restoring d0(.clk(aclk),.reset(reset),.start(start_div),.mode(run_mode),.dividend(run_a),.divisor(run_b),.busy(busy[2]),.done(done[2]),.quotient(q0),.remainder(r0),.divide_by_zero(z0));
 divider_two_step d1(.clk(aclk),.reset(reset),.start(start_div),.mode(run_mode),.dividend(run_a),.divisor(run_b),.busy(busy[3]),.done(done[3]),.quotient(q1),.remainder(r1),.divide_by_zero(z1));
 function valid_config;
    input [1:0] operation;input [2:0] selected_mode;
    begin valid_config=(operation<2 && selected_mode<=4)||(operation==2 && selected_mode<=2);end
 endfunction
 task launch_job;
    input [127:0] operand_a,operand_b;input [1:0] operation;input [2:0] selected_mode;
    begin
       run_a<=operand_a;run_b<=operand_b;run_op<=operation;run_mode<=selected_mode;
       active<=1;armed<=0;uploading<=0;flags<=0;ticks<=0;
       start_mul<=(operation==0);start_div<=(operation==1);start_mat<=(operation==2);
       revision<=revision+1;run_id<=run_id+1;
    end
 endtask
 integer i,j;
 always @(posedge aclk) begin
    if(!aresetn) begin
       awheld<=0;wheld<=0;wa<=0;wd<=0;ws<=0;
       s_axi_bvalid<=0;s_axi_bresp<=0;s_axi_rvalid<=0;s_axi_rresp<=0;s_axi_rdata<=0;
       a<=0;b<=0;mode<=0;op<=0;pending_a<=0;pending_b<=0;pending_op<=0;pending_mode<=0;
       run_a<=0;run_b<=0;run_op<=0;run_mode<=0;
       source_gui<=0;armed<=1;uploading<=0;active<=0;flags<=0;
       manual_a<=0;manual_b<=0;manual_div<=0;preview<=0;
       revision<=0;run_id<=0;ticks<=0;start_mul<=0;start_div<=0;start_mat<=0;
       product0<=0;product1<=0;quotient0<=0;quotient1<=0;remainder0<=0;remainder1<=0;zero0<=0;zero1<=0;
       for(i=0;i<5;i=i+1)cycles[i]<=0;
       for(i=0;i<49;i=i+1)begin matrix_a_shadow[i]<=0;matrix_b_shadow[i]<=0;end
    end else begin
       start_mul<=0;start_div<=0;start_mat<=0;
       if(matload)begin
          if(wa[8])matrix_b_shadow[wa[7:2]]<=wd[7:0];
          else matrix_a_shadow[wa[7:2]]<=wd[7:0];
       end
       if(s_axi_awvalid && s_axi_awready)begin awheld<=1;wa<=s_axi_awaddr;end
       if(s_axi_wvalid && s_axi_wready)begin wheld<=1;wd<=s_axi_wdata;ws<=s_axi_wstrb;end
       if(s_axi_bvalid && s_axi_bready)s_axi_bvalid<=0;
       if(active) begin
          if(start_mul || start_div || start_mat)ticks<=0;else ticks<=ticks+1;
          if(|done)revision<=revision+1;
          for(i=0;i<5;i=i+1)if(done[i])begin flags[i]<=1;cycles[i]<=ticks;end
          if(done[0])product0<=p0;
          if(done[1])product1<=p1;
          if(done[2])begin quotient0<=q0;remainder0<=r0;zero0<=z0;end
          if(done[3])begin quotient1<=q1;remainder1<=r1;zero1<=z1;end
          if((run_op==0 && (flags[0]||done[0]) && (flags[1]||done[1])) ||
             (run_op==1 && (flags[2]||done[2]) && (flags[3]||done[3])) ||
             (run_op==2 && (flags[4]||done[4])))active<=0;
       end
       // CPU control commits take priority over coincident physical events.
       // BEGIN locks physical controls while all GUI operands/matrices are loaded.
       if(!active && !uploading && !control_commit)begin
          case(button_level)
             1: if(button_pressed[0])begin
                manual_a<=switches_sync;pending_a<={124'd0,switches_sync};pending_b<={124'd0,manual_b};
                pending_op<={1'b0,manual_div};pending_mode<=0;source_gui<=0;
                preview<=switches_sync;armed<=1;flags<=0;revision<=revision+1;
             end
             2: if(button_pressed[1])begin
                manual_b<=switches_sync;pending_a<={124'd0,manual_a};pending_b<={124'd0,switches_sync};
                pending_op<={1'b0,manual_div};pending_mode<=0;source_gui<=0;
                preview<=switches_sync;armed<=1;flags<=0;revision<=revision+1;
             end
             4: if(button_pressed[2])begin
                manual_div<=!manual_div;preview<={3'd0,!manual_div};pending_op<={1'b0,!manual_div};pending_mode<=0;
                pending_a<={124'd0,manual_a};pending_b<={124'd0,manual_b};
                source_gui<=0;armed<=1;flags<=0;revision<=revision+1;
             end
             8: if(button_pressed[3] && armed)launch_job(pending_a,pending_b,pending_op,pending_mode);
             default:begin end
          endcase
       end
       if(commit)begin
          awheld<=0;wheld<=0;s_axi_bvalid<=1;s_axi_bresp<=0;
          if(wa[1:0]!=0)s_axi_bresp<=2;
          // BEGIN is a safe handshake even if BTN3 won a preceding clock:
          // busy -> do nothing, OKAY; CPU checks UPLOADING before any data writes.
          else if(wa==0 && ws[0] && wd==4)begin
             if(!active)begin uploading<=1;armed<=0;flags<=0;revision<=revision+1;end
          end else if(wa==0 && ws[0] && wd==8)begin
             if(!active)begin uploading<=0;armed<=0;flags<=0;revision<=revision+1;end
          end else if(active)s_axi_bresp<=2;
          else if(wa==0)begin
             if(ws[0])case(wd)
                0:begin end
                1:if(valid_config(op,mode))begin
                   pending_a<=a;pending_b<=b;pending_op<=op;pending_mode<=mode;source_gui<=1;
                   launch_job(a,b,op,mode);
                end else s_axi_bresp<=2;
                2:if(valid_config(op,mode))begin
                   pending_a<=a;pending_b<=b;pending_op<=op;pending_mode<=mode;source_gui<=1;
                   armed<=1;uploading<=0;flags<=0;revision<=revision+1;
                end else s_axi_bresp<=2;
                8:begin uploading<=0;armed<=0;flags<=0;revision<=revision+1;end
                default:s_axi_bresp<=2;
             endcase
          end else if(wa==8)begin if(ws[0])begin mode<=wd[2:0];op<=wd[5:4];end end
          else if(wa>=12'h010 && wa<12'h020)begin
             for(j=0;j<4;j=j+1)if(ws[j])a[(wa[3:2]*32+j*8)+:8]<=wd[j*8+:8];
          end else if(wa>=12'h020 && wa<12'h030)begin
             for(j=0;j<4;j=j+1)if(ws[j])b[(wa[3:2]*32+j*8)+:8]<=wd[j*8+:8];
          end else if(!((wa>=12'h400 && wa<12'h4c4)||(wa>=12'h500 && wa<12'h5c4)))s_axi_bresp<=2;
       end
       if(s_axi_rvalid && s_axi_rready)s_axi_rvalid<=0;
       if(s_axi_arvalid && s_axi_arready)begin
          s_axi_rvalid<=1;s_axi_rresp<=0;s_axi_rdata<=0;
          if(s_axi_araddr[1:0]!=0)s_axi_rresp<=2;
          else case(s_axi_araddr)
             12'h004:s_axi_rdata<={19'd0,source_gui,uploading,armed,zero1,zero0,2'd0,flags,active};
             12'h008:s_axi_rdata<={26'd0,op,1'b0,mode};
             12'h00c:s_axi_rdata<=32'h44534431;
             12'h0e0:s_axi_rdata<=32'h42544e33; // BTN3 synchronized interface
             12'h0e4:s_axi_rdata<={23'd0,source_gui,2'd0,pending_op,1'b0,pending_mode};
             12'h0e8:s_axi_rdata<=revision;
             12'h0f0:s_axi_rdata<=run_id;
             12'h120:s_axi_rdata<={8'd0,board_led,3'd0,manual_div,manual_b,manual_a,button_level,switches_sync};
             12'h0c0:s_axi_rdata<=cycles[0];12'h0c4:s_axi_rdata<=cycles[1];
             12'h0c8:s_axi_rdata<=cycles[2];12'h0cc:s_axi_rdata<=cycles[3];12'h0d0:s_axi_rdata<=cycles[4];
             default:begin
                if(s_axi_araddr>=12'h040 && s_axi_araddr<12'h060)s_axi_rdata<=product0[s_axi_araddr[4:2]*32+:32];
                else if(s_axi_araddr>=12'h060 && s_axi_araddr<12'h080)s_axi_rdata<=product1[s_axi_araddr[4:2]*32+:32];
                else if(s_axi_araddr>=12'h080 && s_axi_araddr<12'h090)s_axi_rdata<=quotient0[s_axi_araddr[3:2]*32+:32];
                else if(s_axi_araddr>=12'h090 && s_axi_araddr<12'h0a0)s_axi_rdata<=remainder0[s_axi_araddr[3:2]*32+:32];
                else if(s_axi_araddr>=12'h0a0 && s_axi_araddr<12'h0b0)s_axi_rdata<=quotient1[s_axi_araddr[3:2]*32+:32];
                else if(s_axi_araddr>=12'h0b0 && s_axi_araddr<12'h0c0)s_axi_rdata<=remainder1[s_axi_araddr[3:2]*32+:32];
                else if(s_axi_araddr>=12'h100 && s_axi_araddr<12'h110)s_axi_rdata<=pending_a[s_axi_araddr[3:2]*32+:32];
                else if(s_axi_araddr>=12'h110 && s_axi_araddr<12'h120)s_axi_rdata<=pending_b[s_axi_araddr[3:2]*32+:32];
                else if(s_axi_araddr>=12'h400 && s_axi_araddr<12'h4c4)s_axi_rdata<={24'd0,matrix_a_shadow[s_axi_araddr[7:2]]};
                else if(s_axi_araddr>=12'h500 && s_axi_araddr<12'h5c4)s_axi_rdata<={24'd0,matrix_b_shadow[s_axi_araddr[7:2]]};
                else if(s_axi_araddr>=12'h600 && s_axi_araddr<12'h6c4)s_axi_rdata<={13'd0,mc};
                else s_axi_rresp<=2;
             end
          endcase
       end
    end
 end
endmodule

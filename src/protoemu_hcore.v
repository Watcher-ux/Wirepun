// lab-b hybrid test branch: the 4-engine core as two blocks of 2 engines. Each block is
// protoemu_cluster with NENG = 2 and its own program image (one IHP SRAM each, in the
// top level), fixed turns of 2, so a row fetch takes FL = NB + 1 = 3 cycles.
// The ports are those of a 4-engine protoemu_cluster, except that each block has its own
// image port: block b uses prog_addr[b*8 +: 8], prog_data[b*48 +: 48], mem_we[b].
//
// Bridge ring e -> (e + 1) mod 4, as with one 4-engine cluster. Inside a block the cluster
// does 0 -> 1 and 2 -> 3; its own 1 -> 0 and 3 -> 2 are masked off. 1 -> 2 and 3 -> 0 cross
// the blocks and are done here through the blocks' FIFO ports, with the cluster's rules:
// one byte per cycle when the source has a byte and the sink has room; a host read of the
// source, or a host write into the sink's block (it shares the block's write data), takes
// the cycle and the bridge waits, so nothing is lost or doubled. The edit rule applies on
// these paths too, and edit_count counts edits on all four paths (saturates at 255).
`default_nettype none

module protoemu_hcore #(
    parameter DEPTH   = 256,
    parameter AW      = 8,
    parameter FIFO_AW = 4,
    parameter EXT_MEM = 1,
    parameter PF      = 1,           // fast test branch: engines prefetch their next rows
    parameter LB      = 0            // prefetch-only test branch: no loop buffer (claude/test-hybrid-fast has 4 rows)
) (
    input  wire          clk,
    input  wire          rst_n,
    input  wire [1:0]    mem_we,
    input  wire [7:0]    mem_waddr,
    input  wire [47:0]   mem_wdata,
    output wire [15:0]   prog_addr,
    input  wire [95:0]   prog_data,
    input  wire [3:0]    run,
    input  wire [7:0]    role,
    input  wire [63:0]   p0, p1, p2, wdt,
    input  wire [15:0]   od, inv, nrzi,
    input  wire [7:0]    usbcfg,
    input  wire [3:0]    lsb_first,
    input  wire [31:0]   errvec, entry,
    input  wire [15:0]   lane_in,
    output wire [15:0]   lane_val, lane_oe,
    input  wire [3:0]    bridge,
    input  wire          edit_en,
    input  wire [7:0]    edit_m, edit_k, edit_r,
    input  wire          edit_clr,
    output wire [7:0]    edit_count,
    input  wire [3:0]    tx_wr,
    input  wire [7:0]    tx_data,
    output wire [3:0]    tx_full,
    input  wire [3:0]    rx_rd,
    output wire [31:0]   rx_data,
    output wire [3:0]    rx_empty,
    output wire [4*(FIFO_AW+1)-1:0] tx_level, rx_level,
    output wire [31:0]   pc, err_count, valid_count, err_pc,
    output wire [3:0]    err_latched, halted,
    output wire [7:0]    err_code,
    output wire [63:0]   err_tick,
    output wire [11:0]   err_lane
);
    localparam NB = 2;                        // engines per block

    wire [3:0] bmask = {1'b0, bridge[2], 1'b0, bridge[0]};
    wire xf1 = bridge[1] && !rx_empty[1] && !tx_full[2] && !(|tx_wr[3:2]) && !rx_rd[1];   // 1 -> 2
    wire xf3 = bridge[3] && !rx_empty[3] && !tx_full[0] && !(|tx_wr[1:0]) && !rx_rd[3];   // 3 -> 0
    wire [7:0] xs1 = rx_data[15:8], xs3 = rx_data[31:24];
    wire xh1 = edit_en && ((xs1 & edit_k) == (edit_m & edit_k));
    wire xh3 = edit_en && ((xs3 & edit_k) == (edit_m & edit_k));
    wire [7:0] xd1 = xh1 ? edit_r : xs1, xd3 = xh3 ? edit_r : xs3;
    wire [3:0]  tx_wr_c = tx_wr | {1'b0, xf1, 1'b0, xf3};
    wire [3:0]  rx_rd_c = rx_rd | {xf3, 1'b0, xf1, 1'b0};
    wire [15:0] tx_dat_c = {xf1 ? xd1 : tx_data, xf3 ? xd3 : tx_data};   // block b: [b*8 +: 8]
    reg  [7:0]  xcnt;                         // cross-block edits (saturates at 255)
    wire [1:0]  xn = {1'b0, xf1 & xh1} + {1'b0, xf3 & xh3};
    always @(posedge clk or negedge rst_n)
        if (!rst_n) xcnt <= 8'd0;
        else if (edit_clr) xcnt <= 8'd0;
        else if (xn != 2'd0) xcnt <= (xcnt > 8'd255 - {6'd0, xn}) ? 8'd255 : xcnt + {6'd0, xn};

    wire [15:0] ecnts;
    genvar b;
    generate for (b = 0; b < 2; b = b + 1) begin : blk
        protoemu_cluster #(.NENG(NB), .DEPTH(DEPTH), .AW(AW), .FIFO_AW(FIFO_AW), .EXT_MEM(EXT_MEM), .PF(PF), .LB(LB)) cl (
            .clk(clk), .rst_n(rst_n), .mem_we(mem_we[b]), .mem_waddr(mem_waddr), .mem_wdata(mem_wdata),
            .prog_addr(prog_addr[b*8 +: 8]), .prog_data(prog_data[b*48 +: 48]),
            .bridge(bmask[b*NB +: NB]), .edit_en(edit_en), .edit_m(edit_m), .edit_k(edit_k), .edit_r(edit_r),
            .edit_clr(edit_clr), .edit_count(ecnts[b*8 +: 8]),
            .run(run[b*NB +: NB]), .role(role[b*NB*2 +: NB*2]), .p0(p0[b*NB*16 +: NB*16]), .p1(p1[b*NB*16 +: NB*16]),
            .p2(p2[b*NB*16 +: NB*16]), .wdt(wdt[b*NB*16 +: NB*16]), .od(od[b*NB*4 +: NB*4]), .inv(inv[b*NB*4 +: NB*4]),
            .nrzi(nrzi[b*NB*4 +: NB*4]), .usbcfg(usbcfg[b*NB*2 +: NB*2]),
            .lsb_first(lsb_first[b*NB +: NB]), .errvec(errvec[b*NB*8 +: NB*8]), .entry(entry[b*NB*8 +: NB*8]),
            .lane_in(lane_in[b*NB*4 +: NB*4]), .lane_val(lane_val[b*NB*4 +: NB*4]), .lane_oe(lane_oe[b*NB*4 +: NB*4]),
            .tx_wr(tx_wr_c[b*NB +: NB]), .tx_data(tx_dat_c[b*8 +: 8]), .tx_full(tx_full[b*NB +: NB]),
            .rx_rd(rx_rd_c[b*NB +: NB]), .rx_data(rx_data[b*NB*8 +: NB*8]), .rx_empty(rx_empty[b*NB +: NB]),
            .tx_level(tx_level[b*NB*(FIFO_AW+1) +: NB*(FIFO_AW+1)]), .rx_level(rx_level[b*NB*(FIFO_AW+1) +: NB*(FIFO_AW+1)]),
            .pc(pc[b*NB*8 +: NB*8]), .err_count(err_count[b*NB*8 +: NB*8]), .valid_count(valid_count[b*NB*8 +: NB*8]),
            .err_pc(err_pc[b*NB*8 +: NB*8]), .err_latched(err_latched[b*NB +: NB]), .halted(halted[b*NB +: NB]),
            .err_code(err_code[b*NB*2 +: NB*2]), .err_tick(err_tick[b*NB*16 +: NB*16]), .err_lane(err_lane[b*NB*3 +: NB*3]));
    end endgenerate
    wire [9:0] edit_sum = {2'd0, ecnts[7:0]} + {2'd0, ecnts[15:8]} + {2'd0, xcnt};
    assign edit_count = |edit_sum[9:8] ? 8'hFF : edit_sum[7:0];
endmodule
`default_nettype wire

// SPDX-FileCopyrightText: © 2026 Ansh Choubey
// SPDX-License-Identifier: Apache-2.0
// P12 interposer round trip (formal/interposer.sby): listener, bridge, edit rule and talker end to end on the
// 4-engine core (src/protoemu_hcore.v: two blocks of 2 engines, one image each, fixed
// turns of 2, FL = 3), all engines running the one asm/programs/uart.pasm image. Engine 0
// talks (A) and engine 1 listens (B) on line 1; the bridge (bit 1) moves engine 1's byte
// into engine 2's TX FIFO through the edit rule: this is the bridge ACROSS the two blocks;
// engine 2 talks (A) and engine 3 listens (B) on a second line. The host preloads ONE byte
// d into engine 0. With X30 (task x30) the other cross-block path: d goes into engine 2,
// engine 3's byte crosses to engine 0 (bridge bit 3), and engine 1 receives it. The edit rule (match m, mask k, replacement r, on/off) is anyconst, as
// are d and the period P0 = P (4 to 6).
// Bounded proof: no engine raises an error, and the byte engine 3 receives is exactly
// what the rule says: r when the rule is on and (d & k) == (m & k), d otherwise; the edit
// count is 1 for an edited byte and 0 otherwise. Every byte, every rule.
`default_nettype none
module fv_interposer (input wire clk);
    localparam NENG = 4;
    (* anyconst *) wire [7:0] d, m, k, r;
    (* anyconst *) wire en;
    reg [47:0] rom [0:255];
    initial $readmemh("uart.mem", rom);

    reg [9:0] step = 0;
    always @(posedge clk) if (step != 10'h3FF) step <= step + 1'b1;
    wire rst_n = (step != 0);
    wire [NENG-1:0] run = (step >= 2) ? 4'b1111 : 4'b0000;
`ifdef X30
    localparam [3:0] SRC = 4'b0100, BR = 4'b1000;   // preload engine 2; bridge 3 -> 0
    localparam integer DST = 1;                       // engine 1 receives the result
`else
    localparam [3:0] SRC = 4'b0001, BR = 4'b0010;   // preload engine 0; bridge 1 -> 2
    localparam integer DST = 3;
`endif
    wire [NENG-1:0] tx_wr = (step == 1) ? SRC : 4'b0000;

    // two blocks, one image each (both hold the same rows here)
    wire [15:0] prog_addr;
    reg [95:0] prog_data = 0;
    always @(posedge clk) prog_data <= {rom[prog_addr[15:8]], rom[prog_addr[7:0]]};

    // two separate lines (lane 0 of engines 0/1, lane 0 of engines 2/3), pulled up
    wire [NENG*4-1:0] lane_val, lane_oe;
    wire l1 = (!lane_oe[0]  | lane_val[0])  & (!lane_oe[4]  | lane_val[4]);
    wire l2 = (!lane_oe[8]  | lane_val[8])  & (!lane_oe[12] | lane_val[12]);
    wire [NENG*4-1:0] lane_in = {3'h7, l2, 3'h7, l2, 3'h7, l1, 3'h7, l1};

    wire [NENG-1:0] tx_full, rx_empty, err_latched, halted;
    wire [NENG*8-1:0] rx_data, pc, err_count, valid_count, err_pc;
    wire [NENG*2-1:0] err_code; wire [NENG*16-1:0] err_tick; wire [NENG*3-1:0] err_lane;
    wire [7:0] edit_count;
    (* anyconst *) wire [15:0] P;
    always @* assume (P >= 16'd4 && P <= 16'd6);
`ifdef REACH
    always @* assume (P == 16'd6);
`endif
    protoemu_hcore #(.DEPTH(256), .AW(8), .FIFO_AW(4), .EXT_MEM(1)) cl (
        .clk(clk), .rst_n(rst_n), .mem_we(2'b0), .mem_waddr(8'd0), .mem_wdata(48'd0),
        .prog_addr(prog_addr), .prog_data(prog_data),
        .run(run), .role({2'd1, 2'd0, 2'd1, 2'd0}),
        .p0({4{P}}), .p1({4{P}}), .p2({4{P}}), .wdt({4{16'd4000}}),
        .od(16'd0), .inv(16'd0), .nrzi(16'd0), .usbcfg(8'd0), .lsb_first(4'hF), .errvec(32'd0), .entry(32'd0),
        .lane_in(lane_in), .lane_val(lane_val), .lane_oe(lane_oe),
        .bridge(BR), .edit_en(en), .edit_m(m), .edit_k(k), .edit_r(r),
        .edit_clr(1'b0), .edit_count(edit_count),
        .tx_wr(tx_wr), .tx_data(d), .tx_full(tx_full), .rx_rd(4'd0), .rx_data(rx_data),
        .rx_empty(rx_empty), .pc(pc), .err_count(err_count), .valid_count(valid_count),
        .err_pc(err_pc), .err_latched(err_latched), .halted(halted), .err_code(err_code),
        .err_tick(err_tick), .err_lane(err_lane));

    wire hit = en && ((d & k) == (m & k));
    always @* if (rst_n) begin
        assert (err_latched == 4'd0);
        if (!rx_empty[DST]) begin
            assert (rx_data[DST*8 +: 8] == (hit ? r : d));
            assert (edit_count == (hit ? 8'd1 : 8'd0));
        end
        assert (edit_count <= 8'd1);
    end
`ifdef REACH
    always @* if (rst_n) assert (rx_empty[DST]);   // must FAIL: the byte gets through
`endif
endmodule
`default_nettype wire

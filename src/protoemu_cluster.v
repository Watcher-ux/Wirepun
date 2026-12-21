// lab-b: NENG engines sharing ONE program memory with fixed turns.
// Every cycle the memory serves one engine (turn = cycle mod NENG) and
// registers the row into that engine's read register. An engine samples its
// read register FL = NENG + 1 cycles after its fetch starts, which always
// covers one full round of turns, so row timing never depends on what the
// other engines do (cycle-exact round trips stay possible).
// EXT_MEM = 0: the image is flip-flops in here (reference model, and the
//   testbench's lockstep twin). EXT_MEM = 1 (plan step B5/D1, phase 2 "one shared
//   program copy with fixed turns"): the image is ONE IHP RM_IHPSG13_1P_256x48
//   SRAM in the top. This module puts the address of the engine whose turn it is
//   on prog_addr; the SRAM latches that row at the same edge as the flop version's
//   read register, and its output holds it for one cycle. hold[e] keeps it after
//   that, and engine e sees the SRAM output directly in the cycle right after its
//   turn, so it gets the same row on the same cycles as before: FL stays NENG + 1,
//   no added cycle.
`default_nettype none

module protoemu_cluster #(
    parameter NENG    = 2,
    parameter DEPTH   = 64,          // rows (power of two, <= 256)
    parameter AW      = 6,           // log2(DEPTH)
    parameter FIFO_AW = 2,
    parameter EXT_MEM = 0,           // 1 = shared image outside (one SRAM macro)
    parameter PF      = 0,           // 1 = engines prefetch their next rows (fast test branch)
    parameter LB      = 0            // loop buffer rows per engine (0 = none)
) (
    input  wire                 clk,
    input  wire                 rst_n,
    // host write port to the shared image
    input  wire                 mem_we,
    input  wire [7:0]           mem_waddr,
    input  wire [47:0]          mem_wdata,
    // EXT_MEM = 1: address of the engine whose turn it is, and the SRAM's registered output
    output wire [7:0]           prog_addr,
    input  wire [47:0]          prog_data,
    // per-engine config, flattened (engine e at [e*W +: W])
    input  wire [NENG-1:0]      run,
    input  wire [NENG*2-1:0]    role,
    input  wire [NENG*16-1:0]   p0, p1, p2, wdt,
    input  wire [NENG*4-1:0]    od,
    input  wire [NENG*4-1:0]    inv,         // N15 lane polarity (push-pull lanes)
    input  wire [NENG*4-1:0]    nrzi,        // N16 NRZI data lanes (push-pull lanes)
    input  wire [NENG*2-1:0]    usbcfg,      // USB helpers per engine: {CRC16, bit stuffing}
    input  wire [NENG-1:0]      lsb_first,
    input  wire [NENG*8-1:0]    errvec, entry,
    // lanes
    input  wire [NENG*4-1:0]    lane_in,
    output wire [NENG*4-1:0]    lane_val, lane_oe,
    // N17 bridge (ported from lab-c): bridge[e] moves engine e's RX bytes into the TX
    // FIFO of engine (e+1) mod NENG, with no host in the loop
    input  wire [NENG-1:0]      bridge,
    // Interposer edit rule (idea 3): while edit_en, a bridged byte d with
    // (d & edit_k) == (edit_m & edit_k) is replaced by edit_r on its way through.
    input  wire                 edit_en,
    input  wire [7:0]           edit_m, edit_k, edit_r,
    input  wire                 edit_clr,    // clears edit_count
    output reg  [7:0]           edit_count,  // bytes replaced (saturates at 255)
    // FIFOs
    input  wire [NENG-1:0]      tx_wr,
    input  wire [7:0]           tx_data,
    output wire [NENG-1:0]      tx_full,
    input  wire [NENG-1:0]      rx_rd,
    output wire [NENG*8-1:0]    rx_data,
    output wire [NENG-1:0]      rx_empty,
    output wire [NENG*(FIFO_AW+1)-1:0] tx_level, rx_level,   // FIFO fill per engine
    // status
    output wire [NENG*8-1:0]    pc, err_count, valid_count, err_pc,
    output wire [NENG-1:0]      err_latched, halted,
    output wire [NENG*2-1:0]    err_code,
    output wire [NENG*16-1:0]   err_tick,
    output wire [NENG*3-1:0]    err_lane
);
    // fixed turns
    reg [3:0] turn;
    always @(posedge clk or negedge rst_n)
        if (!rst_n) turn <= 4'd0;
        else turn <= (turn == NENG - 1) ? 4'd0 : turn + 4'd1;

    // The memory serves the address each engine asks for (mem_addr): its pc while it
    // fetches, and with PF the rows it prefetches while it runs a row.
    wire [NENG*8-1:0] maddr;
    wire [7:0] addr_sel = maddr[turn*8 +: 8];
    assign prog_addr = addr_sel;
    wire [47:0] dreg [0:NENG-1];
    genvar k;
    generate if (EXT_MEM) begin : ext
        // The SRAM output (prog_data) is the row for the engine whose turn was last cycle.
        reg [3:0] last;
        always @(posedge clk or negedge rst_n)
            if (!rst_n) last <= 4'd0;
            else last <= turn;
        for (k = 0; k < NENG; k = k + 1) begin : hold
            reg [47:0] h;
            always @(posedge clk)
                if (last == k) h <= prog_data;
            assign dreg[k] = (last == k) ? prog_data : h;
        end
        wire _unused = &{1'b0, mem_we, mem_waddr, mem_wdata};
    end else begin : flops
        reg [47:0] mem [0:DEPTH-1];
        always @(posedge clk)
            if (mem_we) mem[mem_waddr[AW-1:0]] <= mem_wdata;
        wire [47:0] rd = mem[addr_sel[AW-1:0]];
        for (k = 0; k < NENG; k = k + 1) begin : rdreg
            reg [47:0] q;
            always @(posedge clk)
                if (turn == k) q <= rd;
            assign dreg[k] = q;
        end
        wire _unused = &{1'b0, prog_data};
    end endgenerate

    // N17 bridge: one byte per cycle from engine e's RX FIFO to the next engine's
    // TX FIFO when the source has a byte and the sink has room. Host accesses to
    // either FIFO take the cycle (the bridge waits), so nothing is lost or doubled.
    wire [NENG-1:0]   fwd, tx_wr_e, rx_rd_e;
    wire [NENG*8-1:0] tx_data_e;
    wire [NENG-1:0]   hit;           // hit[b]: the byte offered to engine b matches the edit rule
    genvar b;
    generate for (b = 0; b < NENG; b = b + 1) begin : br
        localparam integer NX = (b + 1) % NENG;          // sink of this engine's bytes
        localparam integer PV = (b + NENG - 1) % NENG;   // source feeding this engine
        assign fwd[b]           = bridge[b] && !rx_empty[b] && !tx_full[NX] && !tx_wr[NX] && !rx_rd[b];
        assign tx_wr_e[b]       = tx_wr[b] | fwd[PV];
        wire [7:0] src = rx_data[PV*8 +: 8];
        assign hit[b] = edit_en && ((src & edit_k) == (edit_m & edit_k));
        assign tx_data_e[b*8 +: 8] = fwd[PV] ? (hit[b] ? edit_r : src) : tx_data;
        assign rx_rd_e[b]       = rx_rd[b] | fwd[b];
    end endgenerate

    // edits made this cycle: a forwarded byte into engine b that hit the rule
    integer q;
    reg [7:0] nedit;
    always @* begin
        nedit = 8'd0;
        for (q = 0; q < NENG; q = q + 1)
            if (fwd[(q + NENG - 1) % NENG] && hit[q]) nedit = nedit + 8'd1;
    end
    always @(posedge clk or negedge rst_n)
        if (!rst_n) edit_count <= 8'd0;
        else if (edit_clr) edit_count <= 8'd0;
        else if (nedit != 8'd0) edit_count <= (edit_count > 8'd255 - nedit) ? 8'd255 : edit_count + nedit;

    genvar e;
    generate for (e = 0; e < NENG; e = e + 1) begin : eng
        protoemu_engine #(.FIFO_AW(FIFO_AW), .FL(NENG + 1), .PF(PF), .LB(LB)) u (
            .clk(clk), .rst_n(rst_n), .run(run[e]),
            .role(role[e*2 +: 2]), .p0(p0[e*16 +: 16]), .p1(p1[e*16 +: 16]), .p2(p2[e*16 +: 16]),
            .od(od[e*4 +: 4]), .inv(inv[e*4 +: 4]), .nrzi(nrzi[e*4 +: 4]), .usbcfg(usbcfg[e*2 +: 2]), .lsb_first(lsb_first[e]), .errvec(errvec[e*8 +: 8]),
            .entry(entry[e*8 +: 8]), .wdt(wdt[e*16 +: 16]),
            .mem_addr(maddr[e*8 +: 8]), .mem_dout(dreg[e]),
            .lane_in(lane_in[e*4 +: 4]), .lane_val(lane_val[e*4 +: 4]), .lane_oe(lane_oe[e*4 +: 4]),
            .tx_wr(tx_wr_e[e]), .tx_data(tx_data_e[e*8 +: 8]), .tx_full(tx_full[e]),
            .rx_rd(rx_rd_e[e]), .rx_data(rx_data[e*8 +: 8]), .rx_empty(rx_empty[e]),
            .tx_level(tx_level[e*(FIFO_AW+1) +: FIFO_AW+1]), .rx_level(rx_level[e*(FIFO_AW+1) +: FIFO_AW+1]),
            .pc(pc[e*8 +: 8]), .err_count(err_count[e*8 +: 8]), .valid_count(valid_count[e*8 +: 8]),
            .err_latched(err_latched[e]), .err_code(err_code[e*2 +: 2]), .err_pc(err_pc[e*8 +: 8]),
            .err_tick(err_tick[e*16 +: 16]), .err_lane(err_lane[e*3 +: 3]), .halted(halted[e]));
    end endgenerate

`ifdef FORMAL_CLUSTER
    // ---------------- formal properties (SymbiYosys, formal/cluster.sby) ----------------
    // Not built into the chip. P6 shared-memory fetch turns: the SRAM holds any word w at
    // any address a (anyconst); every other read returns anything. Engines run any program
    // with any config, started and stopped at will.
    reg f_past_valid = 1'b0;
    always @(posedge clk) f_past_valid <= 1'b1;
    (* anyconst *) reg [7:0]  f_a;
    (* anyconst *) reg [47:0] f_w;
    reg [7:0] f_addr_q;
    always @(posedge clk) f_addr_q <= prog_addr;
    always @* if (f_past_valid && EXT_MEM && f_addr_q == f_a) assume (prog_data == f_w);
    // address history: f_stable[k] = engine k's mem_addr has not changed for the last NENG + 1 cycles
    reg [NENG*8*NENG-1:0] f_hist = 0;          // pc of all engines, last NENG cycles
    reg [NENG:0] f_hv = 0;                    // history valid (out of reset that long)
    always @(posedge clk) begin
        f_hv   <= {f_hv[NENG-1:0], rst_n};
        f_hist <= {f_hist[NENG*8*(NENG-1)-1:0], maddr};
    end
    integer fk, fj;
    reg [NENG-1:0] f_stable;
    always @* begin
        for (fk = 0; fk < NENG; fk = fk + 1) begin
            f_stable[fk] = rst_n && (&f_hv);
            for (fj = 0; fj < NENG; fj = fj + 1)
                if (f_hist[fj*NENG*8 + fk*8 +: 8] != maddr[fk*8 +: 8]) f_stable[fk] = 1'b0;
        end
    end
    always @* if (rst_n) begin
        assert (turn < NENG);                 // the turn counter only names real engines
        // an engine whose pc held still for a whole round (NENG + 1 = FL cycles, the length
        // of a fetch) sees exactly the row stored at its pc: the turn it needed came round,
        // and the hold register kept the row; no other engine's read disturbed it
        for (fk = 0; fk < NENG; fk = fk + 1)
            if (EXT_MEM && f_stable[fk] && maddr[fk*8 +: 8] == f_a) assert (dreg[fk] == f_w);
    end
`endif
endmodule
`default_nettype wire

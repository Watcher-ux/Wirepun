// protoemu engine, lab-b variant (ISA v0.1 + obs=track / strategy N14).
// Cycle-exact against model/protoemu.py with fetch_latency=FL. In lab-b two
// engines share one program memory with fixed turns, so FL = engines + 1 = 3.
// Async active-low reset (rst_n); `run` low holds the engine in its reset state (FIFOs excepted)
// synchronously, so the host can stop and restart it.
//
// One engine = PC, current row register, timer, two shift registers (one per
// party), two loop counters, flag, TX/RX FIFOs, error latch, score counters.
// Lane outputs are (val, oe); open-drain lanes never drive high.
`default_nettype none

module protoemu_engine #(
    parameter FIFO_AW = 2,           // FIFO depth = 2**FIFO_AW
    parameter FL      = 2,           // fetch latency in cycles (>= 2)
    parameter PF      = 0,           // 1 = prefetch the next row(s) while a row runs (fast branch)
    parameter LB      = 0            // loop buffer: last LB rows fetched, kept in flops (0 = none)
) (
    input  wire        clk,
    input  wire        rst_n,
    input  wire        run,          // 0 = held in reset (synchronous)
    // configuration (host registers)
    input  wire [1:0]  role,         // 0 = A, 1 = B, 2 = MON
    input  wire [15:0] p0, p1, p2,   // period registers (>= 1); P3 is fixed at 1
    input  wire [3:0]  od,           // open-drain lanes
    input  wire [3:0]  inv,          // N15 lane polarity: push-pull lanes are inverted at the pin
                                     // (both directions); ignored on open-drain lanes
    input  wire [3:0]  nrzi,         // N16 line coding: D ops on these push-pull lanes are NRZI
                                     // (0 = transition, 1 = no transition, USB rule); constants
                                     // 0/1 stay raw line states (SE0, J, K)
    input  wire [1:0]  usbcfg,       // USB helpers: [0] bit stuffing on NRZI lanes, [1] CRC16
                                     // (else CRC5) for the row bits crc / crcout / crcchk
    input  wire        lsb_first,
    input  wire [7:0]  errvec,
    input  wire [7:0]  entry,
    input  wire [15:0] wdt,          // 0 = watchdog off
    // program memory read port (synchronous read, 1 cycle)
    output wire [7:0]  mem_addr,
    input  wire [47:0] mem_dout,     // one SRAM row: bits 0-40 used, 41-47 spare
    // lanes
    input  wire [3:0]  lane_in,      // physical pin levels after the pin map
    output wire [3:0]  lane_val,     // physical level (logical value ^ polarity)
    output wire [3:0]  lane_oe,
    // host FIFO ports
    input  wire        tx_wr,
    input  wire [7:0]  tx_data,
    output wire        tx_full,
    input  wire        rx_rd,
    output wire [7:0]  rx_data,
    output wire        rx_empty,
    output wire [FIFO_AW:0] tx_level,   // bytes waiting in the TX FIFO
    output wire [FIFO_AW:0] rx_level,   // bytes waiting in the RX FIFO
    // status
    output reg  [7:0]  pc,
    output reg  [7:0]  err_count,
    output reg  [7:0]  valid_count,
    output reg         err_latched,
    output reg  [1:0]  err_code,
    output reg  [7:0]  err_pc,
    output reg  [15:0] err_tick,
    output reg  [2:0]  err_lane,     // 7 = no lane
    output reg         halted
);
    localparam S_FETCH = 3'd0, S_SYNC = 3'd1, S_EXEC = 3'd2, S_END = 3'd3, S_HALT = 3'd4;
    localparam NOP = 2'd0, C0 = 2'd1, C1 = 2'd2, DAT = 2'd3;
    localparam K_NEXT = 4'd0, K_JMP = 4'd1, K_JNZ0 = 4'd2, K_JNZ1 = 4'd3, K_LDC0 = 4'd4,
               K_LDC1 = 4'd5, K_JF = 4'd6, K_JNF = 4'd7, K_HALT = 4'd8,
               K_PARO = 4'd9, K_PARE = 4'd10;   // this row's D lanes carry the odd / even parity bit

    reg [2:0]  state;
    reg [15:0] cnt;
    reg [47:0] row;
    reg [3:0]  s1, s2;
    reg [3:0]  lv;                   // logical lane values (lane_val before polarity)
    reg [3:0]  oe_q;                 // drive enables as the program last set them
    // An open-drain lane never drives high, even if the host sets its od bit while the
    // lane was driven high as push-pull (found by formal/engine.sby with od free).
    // For od lanes lane_val == lv, so this is one gate per lane after the flop.
    assign lane_oe = oe_q & ~(od & lv);
    wire [3:0] pol = inv & ~od;      // N15: effective polarity, push-pull lanes only
    assign lane_val = lv ^ pol;
    wire [3:0] nz = nrzi & ~od;      // N16: effective NRZI lanes, push-pull only
    reg  [3:0] nl;                   // N16: logical line level at this lane's last sample or drive
    reg [7:0]  sr_a, sr_b;
    reg        par_a, par_b;         // XOR of the bits shifted through sr_a / sr_b since the last clear
    reg        inbit_a, inbit_b;
    reg [7:0]  c0, c1;
    reg        flag;
    reg [15:0] tick;
    // USB helpers
    reg [2:0]  ones;                 // data 1s in a row on NRZI lanes (bit stuffing)
    reg [15:0] crc;                  // CRC5 in crc[4:0] or CRC16, MSB-first LFSR, reset to all ones
    reg        obit;                 // the observed data bit of this row (first D lane), from the sample

    // ---------------- fetch: prefetch and loop buffer (PF, LB; fast test branch) ----------------
    // The memory serves this engine the address on mem_addr once every FL - 1 cycles (its
    // turn), and mem_dout keeps the row of its last turn. So once mem_addr has held one
    // address for FL - 1 cycles, mem_dout is that address's row (dvalid). PF = 0 keeps the
    // original fetch: mem_addr = pc, and the row is taken FL - 1 cycles into S_FETCH.
    // PF = 1: while a row runs, mem_addr asks for the row that comes next: pc + 1 (or the
    // jump target of a jmp row) first, then, for a conditional row, the jump target. Each
    // lands in a buffer (bs, bt) when it is valid. At the row's end S_FETCH takes the next
    // row from the first place that has it: the current row again (a stuff slot, or a jump
    // to itself), the loop buffer, bs, bt, or mem_dout once valid.
    // Fixed timing: a row's successors are both in hand NBW cycles after the row starts
    // (one successor) or 2 NBW + 1 cycles (a conditional row: both ways), so S_FETCH waits
    // until the row is at least that old (age) and then takes 1 cycle. A row then lasts
    // max(dur, need) + 1 cycles, set by the row alone (not by the data or the branch taken):
    // with FL = 3, P + 1 for P >= 2 (one successor) and P + 1 for P >= 5 (conditional).
    // LB > 0: the last LB rows that came from the memory stay in flops (round robin), for
    // rows the prefetch did not ask for (an error's jump to errvec).
    localparam integer NBW = FL - 1;
    reg  [47:0] bs, bt;
    reg  [7:0]  bs_a, bt_a, ma_q, rpc;
    reg         bs_v, bt_v, rv;
    wire        in_row = (state == S_SYNC) || (state == S_EXEC) || (state == S_END);
    wire [3:0]  rc     = row[30:27];
    wire        p_cond = (rc == K_JNZ0) || (rc == K_JNZ1) || (rc == K_JF) || (rc == K_JNF);
    // rpc = address of the current row (pc moves to the next row at the row's end, so the
    // fetch decisions after it use rpc)
    wire [7:0]  pa0    = (rc == K_JMP) ? row[38:31] : rpc + 8'd1;  // first row to prefetch
    wire        pa1_v  = p_cond && (row[38:31] != rpc);             // a second one: the taken branch
    wire [7:0]  pa1    = row[38:31];
    reg  [2:0]  stab;                   // cycles (up to NBW) mem_addr has held ma_q, to last cycle
    reg  [3:0]  age;                    // cycles since the current row started (saturates)
    wire [3:0]  need = pa1_v ? (2 * NBW + 1) : NBW;
    wire        age_ok = (age >= need);
    assign mem_addr = (PF && in_row) ? ((bs_v && pa1_v) ? pa1 : pa0) : pc;
    wire        dvalid = (stab >= NBW);
    localparam integer LBN = (LB > 0) ? LB : 1;
    reg  [47:0] lb_d [0:LBN-1];
    reg  [7:0]  lb_a [0:LBN-1];
    reg  [LBN-1:0] lb_v;
    reg  [1:0]  lb_p;
    reg         lb_hit;
    reg  [47:0] lb_w;
    integer     li;
    always @* begin
        lb_hit = 1'b0; lb_w = 48'd0;
        for (li = 0; li < LBN; li = li + 1)
            if (LB > 0 && lb_v[li] && lb_a[li] == pc) begin lb_hit = 1'b1; lb_w = lb_d[li]; end
    end
    // where the next row comes from this S_FETCH cycle (f_take), and which word it is (fw)
    wire f_self = PF && rv && (pc == rpc);
    wire f_lb   = (LB > 0) && lb_hit;
    wire f_bs   = PF && bs_v && (bs_a == pc);
    wire f_bt   = PF && bt_v && (bt_a == pc);
    wire f_mem  = PF ? (dvalid && ma_q == pc) : (cnt == FL - 1);
    wire f_take = PF ? (age_ok && (f_self || f_lb || f_bs || f_bt || f_mem)) : f_mem;
    wire f_ins  = !f_self && !f_lb && (f_bs || f_bt || f_mem);   // a row new to the loop buffer
    wire [47:0] fw = f_self ? row : f_lb ? lb_w : f_bs ? bs : f_bt ? bt : mem_dout;
    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            ma_q <= 8'd0; stab <= 3'd0; age <= 4'd0; bs_v <= 1'b0; bt_v <= 1'b0; rv <= 1'b0; lb_v <= 0; lb_p <= 2'd0;
            bs_a <= 8'd0; bt_a <= 8'd0; rpc <= 8'd0;
        end else if (!run) begin
            ma_q <= mem_addr; stab <= 3'd0; age <= 4'd0; bs_v <= 1'b0; bt_v <= 1'b0; rv <= 1'b0; lb_v <= 0; lb_p <= 2'd0;
        end else begin
            ma_q <= mem_addr;
            stab <= (mem_addr != ma_q) ? 3'd1 : (stab >= NBW) ? stab : stab + 3'd1;
            age  <= (age == 4'hF) ? age : age + 4'd1;
            if (state == S_FETCH && f_take) begin
                bs_v <= 1'b0; bt_v <= 1'b0; rv <= 1'b1; rpc <= pc; age <= 4'd0;
                if (LB > 0 && f_ins) begin
                    lb_v[lb_p % LBN] <= 1'b1;
                    lb_p <= (lb_p == LBN - 1) ? 2'd0 : lb_p + 2'd1;
                end
            end else if (PF && in_row && dvalid) begin
                if (!bs_v && ma_q == pa0) begin bs_v <= 1'b1; bs_a <= pa0; end
                else if (bs_v && pa1_v && !bt_v && ma_q == pa1) begin bt_v <= 1'b1; bt_a <= pa1; end
            end
        end
    end
    // data of the buffers: no reset needed (guarded by the valid bits)
    always @(posedge clk) begin
        if (run && rst_n) begin
            if (state == S_FETCH && f_take) begin
                if (LB > 0 && f_ins) begin lb_d[lb_p % LBN] <= fw; lb_a[lb_p % LBN] <= pc; end
            end else if (PF && in_row && dvalid) begin
                if (!bs_v && ma_q == pa0) bs <= mem_dout;
                else if (bs_v && pa1_v && !bt_v && ma_q == pa1) bt <= mem_dout;
            end
        end
    end

    // ---------------- row decode ----------------
    function [1:0] op_of(input [47:0] w, input integer i); op_of = w[3*i +: 2]; endfunction
    function       own_of(input [47:0] w, input integer i); own_of = w[3*i + 2]; endfunction
    wire        r_shift  = row[12];
    wire [1:0]  r_slane  = row[14:13];
    wire [1:0]  r_sedge  = row[16:15];
    wire        r_town   = row[17];
    wire [1:0]  r_tsel   = row[19:18];
    wire [1:0]  r_omode  = row[21:20];
    wire [2:0]  r_fifo   = row[24:22];
    wire        r_soft   = row[25];
    wire        r_frame  = row[26];
    wire [3:0]  r_ctl    = row[30:27];
    wire [7:0]  r_tgt    = row[38:31];
    wire        r_nowdt  = row[39];
    wire        r_rb     = row[40];   // readback: also check the lanes this engine drives
    // USB helpers (Dec 20, spare row bits 41-45; rows that use them need host command 0x06)
    wire        r_crc    = row[41];   // this row's data bit also goes through the CRC
    wire        r_crcout = row[42];   // D lanes carry the CRC, MSB first, inverted (the sender shifts
                                      // it out; listeners feed what they receive through the LFSR)
    wire        r_crcclr = row[43];   // CRC = all ones at row end
    wire        r_crcchk = row[44];   // at row end a listener's CRC must hold the residual (error, or flag
                                      // if soft); the row's timing owner (the sender) skips it
    wire        r_sta    = row[45];   // also push SR_A to RX at row end (role != A), next to the fifo op
    wire        r_par    = (r_ctl == K_PARO) || (r_ctl == K_PARE);
    wire        pbit_a   = par_a ^ (r_ctl == K_PARO);   // parity bit: odd = ~XOR, even = XOR
    wire        pbit_b   = par_b ^ (r_ctl == K_PARO);
    // the bit an owned D lane sends in this row (parity rows send the parity bit)
    wire out_a = lsb_first ? sr_a[0] : sr_a[7];
    wire out_b = lsb_first ? sr_b[0] : sr_b[7];
    wire crc_msb = usbcfg[1] ? crc[15] : crc[4];
    wire dbit_a = r_par ? pbit_a : r_crcout ? ~crc_msb : out_a;
    wire dbit_b = r_par ? pbit_b : r_crcout ? ~crc_msb : out_b;

    function me(input [1:0] rl, input p); me = (rl == {1'b0, p}); endfunction

    // USB helpers: the row's first D lane (its data bit feeds the stuffing count and the
    // CRC), the NRZI lanes the row touches, and the stuff slot. After six data 1s on NRZI
    // lanes, the next row that touches an NRZI lane first runs once as a stuff slot: the
    // owner sends a 0 (a transition) on those lanes, observers check for one, and the row
    // then repeats with no side effects (no shift, FIFO, count, branch). Same row timing,
    // so no stall and no extra cycle.
    reg [1:0] fd;
    reg       fd_v;
    reg [3:0] nz_ops;
    integer   q;
    always @* begin
        fd = 2'd0; fd_v = 1'b0; nz_ops = 4'd0;
        for (q = 3; q >= 0; q = q - 1) begin
            if (op_of(row, q) == DAT) begin fd = q[1:0]; fd_v = 1'b1; end
            if (op_of(row, q) != NOP) nz_ops[q] = 1'b1;
        end
        nz_ops = nz_ops & nrzi & ~od;
    end
    wire stf = usbcfg[0] && (ones == 3'd6) && (nz_ops != 4'd0);

    wire        i_town     = me(role, r_town);
    wire        needs_sync = (r_sedge != 2'd0) && !i_town && (r_omode != 2'd3);
    wire        f_needs_sync = (fw[16:15] != 2'd0) && !me(role, fw[17]) &&
                               (fw[21:20] != 2'd3);
    wire [15:0] P = (r_tsel == 2'd0) ? p0 : (r_tsel == 2'd1) ? p1 : (r_tsel == 2'd2) ? p2 : 16'd1;
    wire [15:0] half = {1'b0, P[15:1]};
    wire        timed_obs = (r_omode != 2'd0);
    wire [15:0] dur = (i_town || r_omode == 2'd1 || r_omode == 2'd3) ? P :
                      (r_omode == 2'd2) ? half + 16'd1 : 16'd1;
    // obs=track (N14): observer re-centres on every sync edge during EXEC
    wire        tracks = (r_omode == 2'd3) && (r_sedge != 2'd0) && !i_town;
    wire        has_sample = i_town || timed_obs || needs_sync;
    wire [15:0] sample_at = (i_town || timed_obs) ? half : 16'd0;

    // ---------------- synchronizer view ----------------
    // cur = value the model calls s2 this cycle; prv = last cycle's.
    // N15: the synchronizer holds physical levels (reset to idle-high); the
    // program sees logical levels, so polarity is applied after it.
    wire [3:0] cur = s1 ^ pol;
    wire [3:0] prv = s2 ^ pol;
    wire [3:0] e_r = cur & ~prv;
    wire [3:0] e_f = ~cur & prv;
    // N16: NRZI view for D captures: 1 = no change since the last sample of the lane
    wire [3:0] dcur = (cur & ~nz) | (~(cur ^ nl) & nz);
    wire sync_hit = ((r_sedge == 2'd1 || r_sedge == 2'd3) && e_r[r_slane]) ||
                    ((r_sedge == 2'd2 || r_sedge == 2'd3) && e_f[r_slane]);

    // ---------------- exec this cycle ----------------
    wire exec_now = (state == S_EXEC) || (state == S_SYNC && sync_hit);
    wire trk_hit  = tracks && (state == S_EXEC) && (cnt != 16'd0) && sync_hit;
    wire trk_rst  = trk_hit && (cnt <= sample_at);
    wire trk_end  = trk_hit && (cnt >  sample_at);
    wire [15:0] ecnt = (state == S_SYNC || trk_rst) ? 16'd0 : cnt;
    wire do_drive  = exec_now && (ecnt == 16'd0);
    wire do_sample = exec_now && has_sample && !trk_end && (ecnt == sample_at);
    wire last      = exec_now && (trk_end || (ecnt + 16'd1 >= dur));

    // sampling: hard mismatch lane (lowest index), soft mismatch, captured bits
    reg        hard_mm, soft_mm, cap_a_v, cap_b_v, cap_a, cap_b, chk, exp_v;
    reg [2:0]  mm_lane;
    integer i;
    always @* begin
        hard_mm = 1'b0; soft_mm = 1'b0; mm_lane = 3'd7;
        cap_a_v = 1'b0; cap_b_v = 1'b0; cap_a = 1'b0; cap_b = 1'b0;
        for (i = 3; i >= 0; i = i - 1) begin
            chk = 1'b0; exp_v = 1'b0;
            if (stf && nz[i] && op_of(row, i) != NOP) begin
                // stuff slot: an observed NRZI lane must show a 0 (a transition)
                if (!me(role, own_of(row, i)) && dcur[i]) begin
                    if (r_soft) soft_mm = 1'b1;
                    else begin hard_mm = 1'b1; mm_lane = i[2:0]; end
                end
            end else if (op_of(row, i) == C0 || op_of(row, i) == C1) begin
                // the other party's constant, or our own with readback
                chk = !me(role, own_of(row, i)) || r_rb;
                exp_v = (op_of(row, i) == C1);
            end else if (op_of(row, i) == DAT && r_rb && me(role, own_of(row, i))) begin
                // readback of our own data bit (an NRZI lane carries the line level we set)
                chk = 1'b1;
                exp_v = nz[i] ? lv[i] : (own_of(row, i) ? dbit_b : dbit_a);
            end
            if (chk && cur[i] != exp_v) begin
                if (r_soft) soft_mm = 1'b1;
                else begin hard_mm = 1'b1; mm_lane = i[2:0]; end
            end
        end
        // parity rows: an observed D lane is checked against the parity bit
        if (r_par && !stf)
            for (i = 3; i >= 0; i = i - 1)
                if (op_of(row, i) == DAT && !me(role, own_of(row, i)) &&
                    dcur[i] != (own_of(row, i) ? pbit_b : pbit_a)) begin
                    if (r_soft) soft_mm = 1'b1;
                    else begin hard_mm = 1'b1; mm_lane = i[2:0]; end
                end
        // DAT captures: with two D lanes of one party (a USB pair) the lowest one is kept,
        // the same lane the CRC and the stuffing count use (fd), so the CRC covers what is stored
        for (i = 3; i >= 0; i = i - 1) begin
            if (op_of(row, i) == DAT && r_shift && !r_par && !stf && !me(role, own_of(row, i)) && !hard_mm) begin
                if (own_of(row, i) == 1'b0) begin cap_a_v = 1'b1; cap_a = dcur[i]; end
                else begin cap_b_v = 1'b1; cap_b = dcur[i]; end
            end
        end
    end
    wire sample_err = do_sample && hard_mm;
    wire inbit_a_eff = (do_sample && cap_a_v) ? cap_a : inbit_a;
    wire inbit_b_eff = (do_sample && cap_b_v) ? cap_b : inbit_b;
    wire flag_eff    = (do_sample && r_soft) ? soft_mm : flag;

    // which parties have a DAT lane in this row
    reg dat_a, dat_b;
    always @* begin
        dat_a = 1'b0; dat_b = 1'b0;
        for (i = 0; i < 4; i = i + 1)
            if (op_of(row, i) == DAT) begin
                if (own_of(row, i)) dat_b = 1'b1; else dat_a = 1'b1;
            end
    end

    // ---------------- FIFOs ----------------
    localparam DEPTH = (1 << FIFO_AW);
    reg [7:0] txm [0:DEPTH-1];
    reg [7:0] rxm [0:DEPTH-1];
    reg [FIFO_AW:0] tx_n, rx_n;
    reg [FIFO_AW-1:0] tx_rp, tx_wp, rx_rp, rx_wp;
    assign tx_full  = (tx_n == DEPTH);
    assign rx_empty = (rx_n == 0);
    assign tx_level = tx_n;
    assign rx_level = rx_n;
    assign rx_data  = rx_empty ? 8'd0 : rxm[rx_rp];   // a pop from an empty FIFO reads 0x00
    wire [7:0] tx_head = txm[tx_rp];

    // ---------------- END decisions ----------------
    wire end_now = (state == S_END) || (last && !sample_err);
    wire ld   = (r_fifo == 3'd1) || (r_fifo == 3'd2);
    wire ld_p = (r_fifo == 3'd2);
    wire st   = (r_fifo == 3'd3) || (r_fifo == 3'd4);
    wire st_p = (r_fifo == 3'd4);
    wire ld_me = ld && me(role, ld_p) && !stf;
    wire crc_err;                    // a hard CRC error at this row's end: no FIFO op (below)
    wire stall = end_now && ld_me && (tx_n == 0);
    wire st_do = end_now && !stall && !stf && !crc_err && st && !me(role, st_p);
    wire sta_do = end_now && !stall && !stf && !crc_err && r_sta && !st && !me(role, 1'b0);
    wire ovf   = (st_do || sta_do) && (rx_n == DEPTH);
    wire pop   = end_now && !stall && !crc_err && !ovf && ld_me;   // ovf (from sta) aborts the row
    wire push  = (st_do || sta_do) && !ovf;
    wire [7:0] push_val = (st_do && st_p) ? sr_b_sh : sr_a_sh;

    // USB helpers: the row's data bit (sent by us, or observed at the sample), stuffing
    // count and CRC at row end. A sample on the row's last clock (obs=half, or right after
    // an edge) isn't in obit yet, so take it directly, as inbit_*_eff does for the store.
    wire obit_eff = do_sample ? dcur[fd] : obit;
    wire rbit = me(role, own_of(row, fd)) ? (own_of(row, fd) ? dbit_b : dbit_a) : obit_eff;
    wire brow = fd_v && !stf && !r_par && (r_shift || r_crcout);
    wire [2:0] ones_nx = stf ? 3'd0 :
                         (brow && nz[fd]) ? (rbit ? ((ones == 3'd7) ? ones : ones + 3'd1) : 3'd0) :
                         (nz_ops != 4'd0) ? 3'd0 : ones;
    wire crc_fb = crc_msb ^ rbit;
    wire [15:0] crc_sh = usbcfg[1] ? ({crc[14:0], 1'b0} ^ (crc_fb ? 16'h8005 : 16'h0000))
                                   : {11'd0, {crc[3:0], 1'b0} ^ (crc_fb ? 5'h05 : 5'h00)};
    // sending the CRC (crcout, owner): the register just shifts out its own bits (inverted
    // on the lane); a listener feeds the bits it receives through the LFSR as usual and is
    // left with the residual if they were right
    wire crc_send = r_crcout && me(role, own_of(row, fd));
    wire [15:0] crc_out_sh = usbcfg[1] ? {crc[14:0], 1'b0} : {11'd0, crc[3:0], 1'b0};
    wire [15:0] crc_nx = r_crcclr ? 16'hFFFF :
                         (brow && crc_send) ? crc_out_sh :
                         (brow && (r_crc || r_crcout)) ? crc_sh : crc;
    wire crc_ok = usbcfg[1] ? (crc == 16'h800D) : (crc[4:0] == 5'h0C);   // USB residuals
    wire crc_bad = r_crcchk && !stf && !i_town && !crc_ok;   // listeners check, the sender doesn't
    assign crc_err = crc_bad && !r_soft;

    wire [7:0] c0_dec = c0 - 8'd1;
    wire [7:0] c1_dec = c1 - 8'd1;
    reg  [7:0] nxt;
    always @* begin
        nxt = pc + 8'd1;
        case (r_ctl)
            K_JMP:  nxt = r_tgt;
            K_JNZ0: if (c0_dec != 0) nxt = r_tgt;
            K_JNZ1: if (c1_dec != 0) nxt = r_tgt;
            K_JF:   if (flag_eff) nxt = r_tgt;
            K_JNF:  if (!flag_eff) nxt = r_tgt;
            default: ;
        endcase
    end

    function [7:0] sh(input [7:0] v, input b, input lsb);
        sh = lsb ? {b, v[7:1]} : {v[6:0], b};
    endfunction
    wire sh_a = r_shift && dat_a && !r_par && !stf;   // a parity row (or a stuff slot) never shifts
    wire sh_b = r_shift && dat_b && !r_par && !stf;
    wire [7:0] sr_a_sh = sh_a ? sh(sr_a, me(role, 1'b0) ? 1'b0 : inbit_a_eff, lsb_first) : sr_a;
    wire [7:0] sr_b_sh = sh_b ? sh(sr_b, me(role, 1'b1) ? 1'b0 : inbit_b_eff, lsb_first) : sr_b;
    // parity: every bit that leaves (owner) or enters (observer) a shift register is
    // XORed in; cleared by an ldc row, a load into that register or an error (a parity
    // row never shifts, so the bit can span several rows)
    wire par_clr = !stf && ((r_ctl == K_LDC0) || (r_ctl == K_LDC1));
    wire par_a_nx = (par_clr || (pop && !ld_p)) ? 1'b0 :
                    sh_a ? par_a ^ (me(role, 1'b0) ? out_a : inbit_a_eff) : par_a;
    wire par_b_nx = (par_clr || (pop &&  ld_p)) ? 1'b0 :
                    sh_b ? par_b ^ (me(role, 1'b1) ? out_b : inbit_b_eff) : par_b;

    wire sync_to = (state == S_SYNC) && !sync_hit && (wdt != 16'd0) && !r_nowdt &&
                   (cnt + 16'd1 >= wdt);

    task automatic raise(input [1:0] code, input [2:0] lane);
        begin
            if (!err_latched) begin
                err_latched <= 1'b1; err_code <= code; err_pc <= pc;
                err_tick <= tick; err_lane <= lane;
            end
            if (err_count != 8'hFF) err_count <= err_count + 8'd1;
            pc <= errvec; state <= S_FETCH; cnt <= 16'd0; par_a <= 1'b0; par_b <= 1'b0;
            ones <= 3'd0;
        end
    endtask

    // drive values for cycle 0 of EXEC (combinational, so no loop variable
    // lives in a clocked block)
    reg [3:0] drv_val, drv_oe;
    integer d;
    always @* begin
        drv_val = lv; drv_oe = oe_q;
        for (d = 0; d < 4; d = d + 1) begin
            if (op_of(row, d) != NOP) begin
                if (me(role, own_of(row, d))) begin
                    if (od[d]) begin
                        drv_val[d] = 1'b0;
                        drv_oe[d]  = (op_of(row, d) == C0) ||
                                     (op_of(row, d) == DAT && !(own_of(row, d) ? dbit_b : dbit_a));
                    end else begin
                        drv_val[d] = (op_of(row, d) == C1) ||
                                     (op_of(row, d) == DAT && (own_of(row, d) ? dbit_b : dbit_a));
                        // N16: an NRZI data bit is a transition (0) or a hold (1)
                        if (op_of(row, d) == DAT && nz[d])
                            drv_val[d] = (own_of(row, d) ? dbit_b : dbit_a) ? lv[d] : ~lv[d];
                        // stuff slot: a 0 (transition) on every NRZI lane the row touches
                        if (stf && nz[d]) drv_val[d] = ~lv[d];
                        drv_oe[d]  = 1'b1;
                    end
                end else
                    drv_oe[d] = 1'b0;
            end
        end
    end

    // N16: lanes this row observes (other party's op) take the sampled level
    reg [3:0] obs_m;
    always @* begin
        obs_m = 4'd0;
        for (d = 0; d < 4; d = d + 1)
            if (op_of(row, d) != NOP && !me(role, own_of(row, d))) obs_m[d] = 1'b1;
    end
    wire [3:0] own_m = drv_oe & ~obs_m;   // lanes this engine drives in this row
    wire [3:0] nl_drv = do_drive  ? ((nl & ~own_m) | (drv_val & own_m)) : nl;
    wire [3:0] nl_nxt = do_sample ? ((nl_drv & ~obs_m) | (cur & obs_m)) : nl_drv;

    // FIFO storage: no reset needed (pointers and counts are reset)
    always @(posedge clk) begin
        if (tx_wr && !tx_full) txm[tx_wp] <= tx_data;
        if (push) rxm[rx_wp] <= push_val;
    end

    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            state <= S_FETCH; cnt <= 0; pc <= 8'd0; row <= 0;  // entry is loaded while run=0 (no async load of a variable)
            s1 <= 4'hF; s2 <= 4'hF; lv <= 4'hF; oe_q <= 4'h0; nl <= 4'hF; par_a <= 1'b0; par_b <= 1'b0;
            sr_a <= 0; sr_b <= 0; inbit_a <= 0; inbit_b <= 0; c0 <= 0; c1 <= 0; flag <= 0;
            ones <= 3'd0; crc <= 16'hFFFF; obit <= 1'b0;
            err_count <= 0; valid_count <= 0; err_latched <= 0; err_code <= 0; err_pc <= 0;
            err_tick <= 0; err_lane <= 3'd7; halted <= 0; tick <= 0;
            tx_n <= 0; rx_n <= 0; tx_rp <= 0; tx_wp <= 0; rx_rp <= 0; rx_wp <= 0;
        end else if (!run) begin
            state <= S_FETCH; cnt <= 0; pc <= entry; row <= 0;
            s1 <= 4'hF; s2 <= 4'hF; lv <= 4'hF; oe_q <= 4'h0; nl <= 4'hF; par_a <= 1'b0; par_b <= 1'b0;
            sr_a <= 0; sr_b <= 0; inbit_a <= 0; inbit_b <= 0; c0 <= 0; c1 <= 0; flag <= 0;
            ones <= 3'd0; crc <= 16'hFFFF; obit <= 1'b0;
            err_count <= 0; valid_count <= 0; err_latched <= 0; err_code <= 0; err_pc <= 0;
            err_tick <= 0; err_lane <= 3'd7; halted <= 0; tick <= 0;
            // FIFOs keep their contents while stopped: the host can preload TX
            if (tx_wr && !tx_full) tx_wp <= tx_wp + 1'b1;
            if (rx_rd && !rx_empty) rx_rp <= rx_rp + 1'b1;
            tx_n <= tx_n + (tx_wr && !tx_full);
            rx_n <= rx_n - (rx_rd && !rx_empty);
        end else begin
            tick <= tick + 16'd1;
            s1 <= lane_in; s2 <= s1;

            // host side of the FIFOs (count updates merged below)
            if (tx_wr && !tx_full) tx_wp <= tx_wp + 1'b1;
            if (rx_rd && !rx_empty) rx_rp <= rx_rp + 1'b1;
            tx_n <= tx_n + (tx_wr && !tx_full) - pop;
            rx_n <= rx_n + push - (rx_rd && !rx_empty);

            // drives (cycle 0 of EXEC), applied even if this cycle errors
            if (do_drive) begin
                lv <= drv_val;
                oe_q     <= drv_oe;
            end
            // N16 line level per lane: drivers take what they drive, observers what they sample
            nl <= nl_nxt;
            if (do_sample && cap_a_v) inbit_a <= cap_a;
            if (do_sample && cap_b_v) inbit_b <= cap_b;
            if (do_sample && r_soft)  flag <= soft_mm;
            if (do_sample) obit <= dcur[fd];

            case (state)
                S_HALT: ;
                S_FETCH: begin
                    if (f_take) begin
                        row <= fw; cnt <= 0;
                        state <= f_needs_sync ? S_SYNC : S_EXEC;
                    end else
                        cnt <= cnt + 16'd1;
                end
                default: begin
                    if (state == S_SYNC && !sync_hit) begin
                        if (sync_to) raise(2'd2, {1'b0, r_slane});
                        else cnt <= cnt + 16'd1;
                    end else if (sample_err) begin
                        raise(2'd1, mm_lane);
                    end else if (exec_now && !last) begin
                        state <= S_EXEC; cnt <= ecnt + 16'd1;
                    end else if (end_now) begin
                        if (stall) begin
                            state <= S_END;
                        end else if (ovf) begin
                            raise(2'd3, 3'd7);
                        end else if (crc_err) begin
                            raise(2'd1, 3'd7);
                        end else if (stf) begin
                            // stuff slot done: the same row again, now for real
                            ones <= 3'd0; state <= S_FETCH; cnt <= 0;
                        end else begin
                            ones <= ones_nx;
                            crc <= crc_nx;
                            if (r_crcchk && r_soft) flag <= crc_bad;
                            sr_a <= sr_a_sh;
                            sr_b <= sr_b_sh;
                            par_a <= par_a_nx;
                            par_b <= par_b_nx;
                            if (pop) begin
                                if (ld_p) sr_b <= tx_head; else sr_a <= tx_head;
                                tx_rp <= tx_rp + 1'b1;
                            end
                            if (push) rx_wp <= rx_wp + 1'b1;
                            if (r_frame && valid_count != 8'hFF) valid_count <= valid_count + 8'd1;
                            if (r_ctl == K_JNZ0) c0 <= c0_dec;
                            if (r_ctl == K_JNZ1) c1 <= c1_dec;
                            if (r_ctl == K_LDC0) c0 <= r_tgt;
                            if (r_ctl == K_LDC1) c1 <= r_tgt;
                            if (r_ctl == K_HALT) begin
                                state <= S_HALT; halted <= 1'b1;
                            end else begin
                                pc <= nxt; state <= S_FETCH; cnt <= 0;
                            end
                        end
                    end
                end
            endcase
        end
    end

`ifdef FORMAL_ENGINE
    // ---------------- formal properties (SymbiYosys, formal/engine.sby) ----------------
    // Not built into the chip: only read with `read_verilog -formal -DFORMAL`.
    // The harness (formal/fv_engine.v) gives any program rows on mem_dout and keeps the
    // host registers constant while the engine runs, as the register map intends.
    reg f_past_valid = 1'b0;
    always @(posedge clk) f_past_valid <= 1'b1;
    reg f_run_q = 1'b0;                       // run was high last cycle
    always @(posedge clk) f_run_q <= run && rst_n;
    // the current row has been driven (cycle 0 of EXEC is behind us)
    wire f_driven = (state == S_EXEC && cnt != 16'd0) || state == S_END || state == S_HALT;
    reg f_all_mine;
    integer fm;
    always @* begin
        f_all_mine = 1'b1;
        for (fm = 0; fm < 4; fm = fm + 1)
            if (op_of(row, fm) != NOP && !me(role, own_of(row, fm))) f_all_mine = 1'b0;
    end
    integer f;
    always @* begin
        if (rst_n) begin
            // P2 own lanes only: once a row is driven, every lane that the other party owns
            // in that row is released (an engine never drives a lane it doesn't own)
            for (f = 0; f < 4; f = f + 1)
                if (f_driven && op_of(row, f) != NOP && !me(role, own_of(row, f)))
                    assert (!oe_q[f]);      // oe_q: the stronger, inductive form
            // P8 readback only when asked: with row bit 40 (rb) clear, a lane this engine
            // owns is never checked, so a row whose lanes are all ours (or unused) can't
            // fault, whatever the pins do (exactly the behaviour before readback existed)
            if (!r_rb && !r_par && f_all_mine) assert (!hard_mm && !soft_mm);
            // ... and with rb set, an owned lane we released high that reads back low is
            // always caught (the arbitration / clock-stretch / collision signal); in a USB
            // stuff slot an NRZI lane carries the stuffed transition, not the constant
            for (f = 0; f < 4; f = f + 1)
                if (r_rb && op_of(row, f) == C1 && me(role, own_of(row, f)) && !cur[f] && !(stf && nz[f]))
                    assert (hard_mm || soft_mm);
            // P2 a MON engine never drives anything
            if (role == 2'd2 || role == 2'd3) assert (oe_q == 4'd0);
            // P2 open-drain lanes never drive high, even with od rewritten at any time (the
            // harness leaves od free every cycle); lane_oe <= oe_q, so the lines above cover it too
            assert ((lane_oe & od & lane_val) == 4'd0);
            // P4 an engine that is stopped holds a clean state: lanes released, nothing latched
            if (!f_run_q) begin
                assert (oe_q == 4'd0 && state == S_FETCH && cnt == 16'd0);
                assert (!err_latched && !halted && err_count == 8'd0 && valid_count == 8'd0);
            end
            // P5 row timing: a fetch takes at most FL cycles (with PF: at most 2 FL - 1, the
            // wait for a conditional row's second successor), an EXEC never runs past its
            // duration, and a SYNC wait never outlives the watchdog
            if (state == S_FETCH) assert (cnt < (PF ? 2 * FL - 1 : FL));
            if (state == S_EXEC)  assert (cnt < dur || dur == 16'd0);
            if (state == S_SYNC && wdt != 16'd0 && !r_nowdt) assert (cnt < wdt);
            assert (state <= S_HALT);
            // P13 USB bit stuffing (Dec 20): with stuffing on, the 1s counter never passes six,
            // because the next row that touches an NRZI lane after six 1s is a stuff slot, in
            // which the owner drives a transition on every NRZI lane of the row and does no
            // FIFO operation; so the line never holds one level for seven bit rows
            if (usbcfg[0]) assert (ones <= 3'd6);
            if (stf && do_drive)
                for (f = 0; f < 4; f = f + 1)
                    if (nz[f] && op_of(row, f) != NOP && me(role, own_of(row, f)) && !od[f])
                        assert (drv_val[f] != lv[f]);
            if (stf) assert (!push && !pop);
            // P7 FIFO bookkeeping: counts never exceed the depth and match the pointers
            assert (tx_n <= DEPTH && rx_n <= DEPTH);
            assert (tx_wp - tx_rp == tx_n[FIFO_AW-1:0]);
            assert (rx_wp - rx_rp == rx_n[FIFO_AW-1:0]);
        end
    end
    // P7 FIFO order and no corruption: watch one slot of each FIFO (any slot: anyconst).
    // A byte written there stays unchanged until it is popped, writes into a full FIFO
    // change nothing, and the host only ever reads a slot that holds a written byte.
    (* anyconst *) reg [FIFO_AW-1:0] f_slot;
    reg f_tx_v = 1'b0, f_rx_v = 1'b0;
    reg [7:0] f_tx_val, f_rx_val;
    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            f_tx_v <= 1'b0; f_rx_v <= 1'b0;
        end else begin
            if (tx_wr && !tx_full && tx_wp == f_slot) begin f_tx_v <= 1'b1; f_tx_val <= tx_data; end
            else if (run && pop && tx_rp == f_slot) f_tx_v <= 1'b0;
            if (run && push && rx_wp == f_slot) begin f_rx_v <= 1'b1; f_rx_val <= push_val; end
            else if (rx_rd && !rx_empty && rx_rp == f_slot) f_rx_v <= 1'b0;
        end
    end
    wire [FIFO_AW-1:0] f_tx_off = f_slot - tx_rp;   // slot's place in the queue
    wire [FIFO_AW-1:0] f_rx_off = f_slot - rx_rp;
    always @* if (rst_n) begin
        if (f_tx_v) assert (txm[f_slot] == f_tx_val);
        if (f_rx_v) assert (rxm[f_slot] == f_rx_val);
        // the slot is live exactly when it lies between the read and write pointers
        assert (f_tx_v == ({1'b0, f_tx_off} < tx_n));
        assert (f_rx_v == ({1'b0, f_rx_off} < rx_n));
    end
    // reachability (formal/engine.sby cover): the proofs above are not vacuous
    always @(posedge clk) if (f_past_valid && rst_n && run) begin
        cover (lane_oe != 4'd0 && f_driven);       // a row drives a lane
        cover (push);                              // a byte reaches the RX FIFO
        cover (state == S_SYNC && sync_hit);       // a listener locks on an edge
        cover (trk_rst);                           // obs=track re-centres
        cover (sync_to);                           // the watchdog fires
        cover (halted);
        cover (crc_err);                           // a USB CRC check fails
        // (a stuff slot needs six bit rows first, past the cover depth; the selfcheck and
        // cocotb USB tests reach it, and P13 is proved by induction from any state)
    end
`endif
endmodule
`default_nettype wire

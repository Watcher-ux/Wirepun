// SPDX-FileCopyrightText: © 2026 Ansh Choubey
// SPDX-License-Identifier: Apache-2.0
// P14 identify soundness (formal/identify.sby): the part of "never confidently wrong"
// that lives in the chip. The 4-engine core (src/protoemu_hcore.v, FL = 3) runs the exact program image that
// driver/identify.py loads for its scoring rounds (formal/identify.mem, written from the
// driver by gen_identify_mem.py: the quiet copies of its listener programs). Engines are
// passive listeners (role MON), set up as identify sets them up. A free traffic source
// drives the lines with one true protocol and any data.
//
// The proof is one frame long and covers any number of frames by induction. "Ready"
// means the right listener has sat on the row that waits for a frame to begin (UART
// start bit, SPI CS falling, I2C START) for at least W cycles. The source may start its
// frame at any moment the listener is ready (any idle gap, any phase of the fetch
// turns). Proved (bmc): during the frame the listener whose guess matches the true
// protocol never raises an error and never drives; when the frame ends it has counted it
// and is ready again, so the next frame starts from the same state, however soon it
// follows (back to back included). Shown (tie task, a witness that must be found): a
// listener whose guess is wrong can also decode the same traffic with no error, so the
// host must report a tie as ambiguous instead of picking one (identify.py does).
//
// The FIFOs are 2 bytes deep here (FIFO_AW = 1), not the chip's 16: the scoring copies
// have no FIFO operations, so the depth can't change what they do, and the small FIFOs
// keep the proof fast.
//
// Scope: the listener starts while the line is idle (identify settles before it counts,
// and every protocol here idles between transfers: UART high, SPI CS high, I2C bus free),
// and the traffic runs at the bit time / clock the probe measured, in whole chip clocks.
//
// One harness, three traffic kinds (one per sby task): UART (`IDF_UART`: engine 0 runs
// uart 8N1, engine 1 uart 8E1; traffic 8N1 or 8E1, one frame, any byte),
// SPI (`IDF_SPI`: engines 0-3 run the mode 0-3 listeners; traffic in any of the four
// modes, one CS frame, any byte) and I2C (`IDF_I2C`: engine 0 runs i2c_sniff; one
// transaction: START, a byte, ACK or NACK, an optional repeated START, a second byte,
// ACK or NACK, STOP).
`default_nettype none
module fv_identify (input wire clk);
    localparam NENG = 4, FL = 1;                // prefetch: a row lasts P + 1 (P >= 5 for every row kind)
    // image bases from gen_identify_mem.py (checked by `make identify-check`)
    localparam [7:0] B_UART = 0, B_8E1 = 4, B_SPI0 = 9, B_SPI1 = 14, B_I2C = 19;
    reg [47:0] rom [0:255];
    initial $readmemh("identify.mem", rom);

    reg [11:0] step = 0;
    always @(posedge clk) if (step != 12'hFFF) step <= step + 1'b1;
    wire rst_n = (step != 0);

    // two blocks, one image each (both hold the same rows here)
    wire [15:0] prog_addr;
    reg [95:0] prog_data = 0;
    always @(posedge clk) prog_data <= {rom[prog_addr[15:8]], rom[prog_addr[7:0]]};

    (* anyconst *) wire [7:0] b0, b1;          // the traffic's data bytes, any values
    (* anyseq *) wire go;                       // the source may start a frame any time
    reg [1:0] nf = 0;                           // frames the source has finished
    wire [7:0] cur = b0;
`ifdef MUT_W
    localparam [3:0] W = 0;                     // bite check: a frame may start any time
`else
    localparam [3:0] W = 1;                     // cycles on the waiting row = ready (1 is enough; W = 0 fails, MUT_W)
`endif
    localparam [7:0] G = 2;                     // idle cycles after a frame (UART, SPI); 2 is the smallest the check can state (G = 1 is vacuous)
    reg [3:0] at = 0;                           // (set below per traffic kind: rdy_pc)
    wire ready = (at >= W);
    // A frame may start on any of the 4 cycles from readiness on, one for each phase of
    // the 4 fetch turns. Waiting longer changes nothing else that matters: on a waiting
    // row (nowdt) the engine only counts the wait for a watchdog that is off there.
    wire may_start = (at >= W) && (at <= W + 4'd3);

`ifdef IDF_UART
    // ---------------- UART: a frame is start, 8 data bits LSB first, [even parity], stop
    (* anyconst *) wire even;                   // true framing: 0 = 8N1, 1 = 8E1
    (* anyconst *) wire [15:0] P;               // listeners' P0; a bit is P + FL clocks
    always @* assume (P >= 16'd5 && P <= 16'd7);   // P >= 5, where every row lasts exactly P + 1
    wire [15:0] T = P + FL;
    reg busy = 0; reg [3:0] bitn = 0; reg [15:0] tc = 0;
    wire [10:0] frame = even ? {1'b1, ^cur, cur, 1'b0} : {2'b11, cur, 1'b0};
    wire [3:0] nbits = even ? 4'd11 : 4'd10;
    wire line = busy ? frame[bitn] : 1'b1;
    always @(posedge clk) begin
        if (!busy) begin
            if (go && may_start && nf == 0) begin busy <= 1; bitn <= 0; tc <= 0; end
        end else if (tc == T - 1) begin
            tc <= 0;
            if (bitn == nbits - 1) begin busy <= 0; nf <= nf + 1'b1; end
            else bitn <= bitn + 1'b1;
        end else tc <= tc + 1'b1;
    end
`ifdef TIE
    wire [NENG-1:0] run = (step >= 2) ? 4'b0011 : 4'b0000;      // both framings
`else
    wire [NENG-1:0] run = (step >= 2) ? (even ? 4'b0010 : 4'b0001) : 4'b0000;   // the true one
`endif
    wire [NENG*2-1:0] role = {2'd2, 2'd2, 2'd2, 2'd2};
`ifdef MUT_P
    wire [NENG*16-1:0] p0 = {16'd4, 16'd4, P + 16'd1, P + 16'd1};  // bite check: bit time off by one
`else
    wire [NENG*16-1:0] p0 = {16'd4, 16'd4, P, P};
`endif
    wire [NENG*8-1:0] entry = {8'd0, 8'd0, B_8E1, B_UART};
    wire [NENG*8-1:0] errvec = {8'd0, 8'd0, B_8E1, B_UART};   // both programs: .errvec idle
    wire [15:0] od = 16'd0, inv = 16'd0;
    wire [3:0] lsb = 4'b0011;
    wire [NENG*4-1:0] lane_in = {4'hF, 4'hF, 3'h7, line, 3'h7, line};
    wire [1:0] right = even ? 2'd1 : 2'd0;      // the engine whose guess is true
    wire [1:0] wrong = even ? 2'd0 : 2'd1;
    wire [7:0] rdy_pc = (even ? B_8E1 : B_UART) + 8'd1;     // row `start`
    wire infl = busy;
`endif

`ifdef IDF_SPI
    // ---------------- SPI: CS low, 8 SCK cycles MSB first, CS high; any of modes 0-3
    (* anyconst *) wire [1:0] mode;             // true mode: {CPOL, CPHA}
    (* anyconst *) wire [15:0] H;               // SCK half period in clocks
    always @* assume (H >= 16'd10 && H <= 16'd12);
    wire cpol = mode[1], cpha = mode[0];
    // phases: 0 = CS just fell (setup), 1..16 = SCK half periods, 17 = CS high (hold)
    reg busy = 0; reg [4:0] ph = 0; reg [15:0] tc = 0;
    wire lead = busy && ph >= 1 && ph <= 16 && ph[0];          // first half of each cycle
    wire sck = cpol ^ lead;
    // bit k (0 = MSB) is valid from phase 2k (CPHA 0: before the leading edge) or from
    // phase 2k+1 (CPHA 1: changes on the leading edge), held for two phases
    wire [4:0] pidx = cpha ? (ph == 0 ? 5'd0 : ph - 1'b1) : ph;
    wire [2:0] bk = (pidx >= 5'd16) ? 3'd7 : pidx[3:1];
    wire mosi = busy ? cur[7 - bk] : 1'b1;
    wire cs = !(busy && ph <= 16);
    always @(posedge clk) begin
        if (!busy) begin
            if (go && may_start && nf == 0) begin busy <= 1; ph <= 0; tc <= 0; end
        end else if (tc == H - 1) begin
            tc <= 0;
            if (ph == 17) begin busy <= 0; nf <= nf + 1'b1; end
            else ph <= ph + 1'b1;
        end else tc <= tc + 1'b1;
    end
    // the proof runs the true listener only (the engines don't touch each other: P6); the
    // tie task runs the true one and its clock-phase twin
`ifdef TIE
    wire [NENG-1:0] run = (step >= 2) ? (cpol ? 4'b1100 : 4'b0011) : 4'b0000;
`else
    wire [NENG-1:0] run = (step >= 2) ? (4'b0001 << mode) : 4'b0000;
`endif
    wire [NENG*2-1:0] role = {2'd2, 2'd2, 2'd2, 2'd2};
    wire [NENG*16-1:0] p0 = {4{16'd4}};          // identify: edge-timed listeners, P0 = 4
    // engine m listens for mode m: CPHA 1 -> spi_mosi1, CPOL 1 -> SCK lane inverted
    wire [NENG*8-1:0] entry = {B_SPI1, B_SPI0, B_SPI1, B_SPI0};
    wire [NENG*8-1:0] errvec = entry;            // both programs: .errvec idle
    wire [15:0] od = 16'd0, inv = 16'h2200;
    wire [3:0] lsb = 4'b0000;
    wire [3:0] lanes = {1'b1, mosi, sck, cs};
    wire [NENG*4-1:0] lane_in = {4{lanes}};
    wire [1:0] right = mode;
    wire [1:0] wrong = mode ^ 2'b01;             // same CPOL, other CPHA
    wire [7:0] rdy_pc = (cpha ? B_SPI1 : B_SPI0) + 8'd1;    // row `sel`
    wire infl = busy;
`endif

`ifdef IDF_I2C
    // ---------------- I2C, in segments (one sby task each, `I2C_SEG`), chained by the same
    // readiness argument. S0 = bus free, the sniffer waiting for a START (row `start`);
    // S1 = just after a byte's ACK clock (SCL low), the sniffer waiting for SCL to rise
    // (row `first`). Segment 0: S0 -> START, a byte -> S1. Segment 1: S1 -> a byte -> S1.
    // Segment 2: S1 -> repeated START, a byte -> S1. Segment 3: S1 -> STOP, bus free for
    // 60 cycles -> S0, one frame counted.
    // A segment from S1 starts the sniffer at its `byte` row (entry register), with SCL low
    // and SDA at the previous byte's ACK bit. Each segment must end with the sniffer ready
    // for the next one before the bus could move: at S1, 2 QL - 1 cycles after the SCL
    // fall (the next SCL rise comes 2 QL after it); at S0, when the bus-free time is over.
    // Every byte, ACK or NACK, any value.
    localparam integer SEGM = `I2C_SEG;
    localparam [7:0] R_START = B_I2C + 8'd1, R_BYTE = B_I2C + 8'd3, R_FIRST = B_I2C + 8'd4;
    // SCL low 2 x QL = 40 cycles, high QH = 20 cycles (1 MHz; I2C at 400 kHz keeps SCL
    // low 1.3 us = 78 cycles and high 0.6 us = 36 at 60 MHz, so this is faster than the
    // spec); the same QH before a STOP and after a START; around a repeated START SCL
    // stays high QS = 10 cycles before and after SDA falls (prefetch: 10 passes, 9 fails, and
    // the sniffer must reach its repeated-START row, saw_sr below; an earlier build with FL 3: 16 passed,
    // 15 failed, where the sniffer took the repeated START for a data bit; main, FL 5,
    // needed about 25, so it used 36 = 0.6 us, the 400 kHz minimum);
    // bus free time after a STOP 60 cycles (1 us; I2C asks 1.3 us at 400 kHz)
    localparam [5:0] QL = 6'd20, QH = 6'd20, QS = 6'd10;
    localparam [5:0] BUF = 6'd60;
    (* anyconst *) wire a_prev;                 // SDA left by the byte before (segments 1-3)
    (* anyconst *) wire a_this;                 // this segment's ACK (0) or NACK (1)
    localparam S_WAIT = 0, S_START = 1, S_SR = 2, S_BYTE = 3, S_STOP = 4, S_BUF = 5, S_END = 6;
    reg [2:0] seg = S_WAIT; reg [3:0] bi = 0; reg [1:0] qt = 0; reg [5:0] tc = 0;
    reg [5:0] bf = 0;
    reg scl_r = 1, sda_r = 1, started = 0;
    wire scl = started ? scl_r : (SEGM == 0);
    wire sda = started ? sda_r : (SEGM == 0 ? 1'b1 : a_prev);
    // step lengths: QL while SCL is low (SDA set-up, then the rise), QH while SCL is high
    wire hi_step = (seg == S_START && qt == 1) || (seg == S_BYTE && qt == 2) ||
                   (seg == S_STOP && qt == 2);
    wire sr_step = (seg == S_SR && qt >= 2);
    wire [5:0] dur = sr_step ? QS : hi_step ? QH : QL;
    always @(posedge clk) begin
        if (seg == S_WAIT) begin
            scl_r <= scl; sda_r <= sda;
            if (go && may_start) begin
                started <= 1'b1; qt <= 0; tc <= 0; bi <= 0;
                seg <= (SEGM == 0) ? S_START : (SEGM == 2) ? S_SR : (SEGM == 3) ? S_STOP : S_BYTE;
            end
        end else if (seg == S_BUF) begin
            if (bf == BUF - 1) begin seg <= S_END; nf <= 1; end
            bf <= bf + 1'b1;
        end else if (seg == S_END) begin
        end else if (tc != dur - 1) tc <= tc + 1'b1;
        else begin
            tc <= 0; qt <= qt + 1'b1;
            case (seg)
            S_START: begin            // SDA falls (SCL high), then SCL falls
                if (qt == 0) sda_r <= 0;
                else begin scl_r <= 0; seg <= S_BYTE; qt <= 0; end
            end
            S_SR: begin               // SDA up (SCL low), SCL up, SDA falls, SCL falls
                if (qt == 0) sda_r <= 1;
                else if (qt == 1) scl_r <= 1;
                else if (qt == 2) sda_r <= 0;
                else begin scl_r <= 0; seg <= S_BYTE; qt <= 0; end
            end
            S_BYTE: begin             // SDA = bit (SCL low), SCL up, SCL down
                if (qt == 0) sda_r <= (bi < 8) ? b0[7 - bi[2:0]] : a_this;
                else if (qt == 1) scl_r <= 1;
                else begin
                    scl_r <= 0; qt <= 0;
                    if (bi == 8) begin seg <= S_END; nf <= 1; end
                    else bi <= bi + 1'b1;
                end
            end
            S_STOP: begin             // SDA low (SCL low), SCL up, SDA rises
                if (qt == 0) sda_r <= 0;
                else if (qt == 1) scl_r <= 1;
                else begin sda_r <= 1; seg <= S_BUF; bf <= 0; end
            end
            default: ;
            endcase
        end
    end
    wire [NENG-1:0] run = (step >= 2) ? 4'b0001 : 4'b0000;
    wire [NENG*2-1:0] role = {2'd2, 2'd2, 2'd2, 2'd2};
    wire [NENG*16-1:0] p0 = {4{16'd4}};
    wire [NENG*8-1:0] entry = {8'd0, 8'd0, 8'd0, (SEGM == 0) ? B_I2C : R_BYTE};
    wire [NENG*8-1:0] errvec = {8'd0, 8'd0, 8'd0, B_I2C + 8'd16};   // .errvec resync
    wire [15:0] od = 16'h3333, inv = 16'd0;
    wire [3:0] lsb = 4'b0000;
    wire [NENG*4-1:0] lane_in = {4'hF, 4'hF, 4'hF, 2'b11, sda, scl};
    wire [1:0] right = 2'd0, wrong = 2'd1;     // (no tie task for I2C: one listener)
    wire [7:0] rdy_pc = (SEGM == 0) ? R_START : R_FIRST;     // where the segment starts
    wire [7:0] end_pc = (SEGM == 3) ? R_START : R_FIRST;     // where it must end
    wire infl = (seg != S_WAIT && seg != S_END);
`endif

    wire [NENG*4-1:0] lane_val, lane_oe;
    wire [NENG-1:0] tx_full, rx_empty, err_latched, halted;
    wire [NENG*8-1:0] rx_data, pc, err_count, valid_count, err_pc;
    wire [NENG*2-1:0] err_code; wire [NENG*16-1:0] err_tick; wire [NENG*3-1:0] err_lane;
    wire [7:0] edit_count;
    protoemu_hcore #(.DEPTH(256), .AW(8), .FIFO_AW(1), .EXT_MEM(1)) cl (
        .clk(clk), .rst_n(rst_n), .mem_we(2'b0), .mem_waddr(8'd0), .mem_wdata(48'd0),
        .prog_addr(prog_addr), .prog_data(prog_data),
        .run(run), .role(role), .p0(p0), .p1({4{16'd1}}), .p2({4{16'd1}}), .wdt({4{16'd0}}),
        .od(od), .inv(inv), .nrzi(16'd0), .usbcfg(8'd0), .lsb_first(lsb), .errvec(errvec),
        .entry(entry), .lane_in(lane_in), .lane_val(lane_val), .lane_oe(lane_oe),
        .bridge(4'd0), .edit_en(1'b0), .edit_m(8'd0), .edit_k(8'd0), .edit_r(8'd0),
        .edit_clr(1'b0), .edit_count(edit_count),
        .tx_wr(4'd0), .tx_data(8'd0), .tx_full(tx_full), .rx_rd(4'd0), .rx_data(rx_data),
        .rx_empty(rx_empty), .pc(pc), .err_count(err_count), .valid_count(valid_count),
        .err_pc(err_pc), .err_latched(err_latched), .halted(halted), .err_code(err_code),
        .err_tick(err_tick), .err_lane(err_lane));

    wire [7:0] r_err = err_count[right*8 +: 8], r_val = valid_count[right*8 +: 8];
    always @(posedge clk) at <= (pc[right*8 +: 8] != rdy_pc) ? 4'd0 : (at == W + 4'd4 ? at : at + 1'b1);
    // fend: the first cycle after the frame, when a next frame could already begin
    reg seen = 0;
    reg [7:0] after = 0;                        // cycles since then
    wire fend = (nf == 1) && !infl && !seen;
    always @(posedge clk) begin
        if (fend) seen <= 1'b1;
        if (fend || seen) after <= (after == 8'hFF) ? after : after + 1'b1;
    end
    // listeners never drive (P2 proves this for any program; checked here too)
    always @* if (rst_n) assert (lane_oe == 0);

`ifdef IDF_I2C
    // ready at the row the segment must end on: W cycles there
    reg [3:0] at2 = 0;
    always @(posedge clk) at2 <= (pc[7:0] != end_pc) ? 4'd0 : (at2 >= W ? at2 : at2 + 1'b1);
    wire [7:0] chk = (SEGM == 3) ? 8'd1 : {2'd0, QL} * 8'd2 - 8'd2;  // when to check (cycles after fend)
    wire done = seen && after == chk;
    // segment 2: the sniffer must take the repeated START as one (its row 11, `jmp byte`
    // after SDA fell with SCL high), not miss the short SCL pulse or count it as a data bit
    reg saw_sr = 0;
    always @(posedge clk) if (pc[7:0] == B_I2C + 8'd11) saw_sr <= 1'b1;
`ifndef REACH
    always @* if (rst_n) begin
        assert (!err_latched[0] && r_err == 0);
        assert (r_val <= ((SEGM == 3) ? 8'd1 : 8'd0));
        if (done) assert (at2 >= W && r_val == ((SEGM == 3) ? 8'd1 : 8'd0) && (SEGM != 2 || saw_sr));
    end
`else
    always @* if (rst_n) assert (!(done && at2 >= W && (SEGM != 2 || saw_sr)));   // must FAIL: the check is reached
`endif
`else
`ifndef TIE
`ifndef REACH
    // the right guess: no error ever; by the end of the frame it has counted it once, and it
    // is ready for the next one G cycles later (a next frame may begin after G idle cycles)
    always @* if (rst_n) begin
        assert (!err_latched[right] && r_err == 0);
        assert (r_val <= nf + infl);            // it may count a frame just before the end
        if (fend) assert (r_val == 8'd1);
        if (seen && after == G - 1) assert (ready);   // re-armed before the next frame can begin
    end
`endif
`endif
`ifdef REACH
    // non-vacuity: must FAIL (a frame is sent and the proof's end-of-frame check is reached)
    always @* if (rst_n) assert (!(seen && after == G - 1 && r_val == 8'd1 && ready));
`endif
`ifdef TIE
    // a tie exists: must FAIL (the wrong guess also decodes the frame with no error)
    always @* if (rst_n) assert (!(after >= 8'd40 && valid_count[wrong*8 +: 8] == 8'd1 &&
                                   err_count[wrong*8 +: 8] == 8'd0));
`endif
`endif
endmodule
`default_nettype wire

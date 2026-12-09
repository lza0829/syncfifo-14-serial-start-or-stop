`timescale 1ns/1ps
`include "../rtl/fifo_params.vh"

// Serial commit-policy differential testbench.
//
// One fixed bit fixture (data/fixtures/serial_slots.hex) is poured twice in a
// row (no reset between pours) into queue A through serial_fifo_top. The
// COMMIT_MODE plusarg selects the commit authority:
//   +COMMIT_MODE=0 -> serial_start_commit (起始提交)
//   +COMMIT_MODE=1 -> serial_stop_commit  (结束提交)
// Queue B is a plain sync_fifo driven ONLY by its parallel whole-word port;
// its results must be identical under both authorities (isolation check).
//
// The monitor emits machine-parseable SER_* marker lines and dumps a VCD so
// the authoritative start/stop event and every enqueue beat are marked on the
// waveform. harness/serial_check.py is the independent scoreboard/oracle.
module tb_serial_commit;
    localparam integer DATA_W = `FIFO_DATA_W;
    localparam integer DEPTH  = `FIFO_DEPTH;
    localparam integer ADDR_W = `FIFO_ADDR_W;
    localparam integer M      = 68;   // slots per pour (mirrors serial_model)
    localparam integer POURS = 2;

    reg                  clk;
    reg                  rst_n;

    // Serial front-end stimulus (driven on negedge, sampled at posedge).
    reg                  ser_bit;
    reg                  ser_tick;
    reg                  start_evt;
    reg                  stop_evt;

    // Queue A external read port.
    reg                  a_rd_en;
    wire [DATA_W-1:0]    a_rd_data;
    wire                 a_full;
    wire                 a_empty;
    wire                 a_af;
    wire                 a_ae;
    wire [ADDR_W:0]      a_level;
    wire [DATA_W-1:0]    a_ser_word;
    wire                 a_ser_commit;
    wire                 a_mark_start;
    wire                 a_mark_stop;
    wire                 a_enq_beat;

    // Queue B: parallel-only.
    reg                  b_wr_en;
    reg [DATA_W-1:0]     b_wr_data;
    reg                  b_rd_en;
    wire [DATA_W-1:0]    b_rd_data;
    wire                 b_full;
    wire                 b_empty;
    wire                 b_af;
    wire                 b_ae;
    wire [ADDR_W:0]      b_level;

    integer              authority;
    wire                 authority_sel = authority[0];
    integer              errors;

    reg [7:0]            slot_mem [0:255];
    reg [7:0]            code;
    integer              k;
    integer              mc;

    // Scoreboards / captured traces.
    reg [DATA_W-1:0]     qb_exp [0:255];
    integer              qb_head;
    integer              qb_tail;
    reg [DATA_W-1:0]     qb_saw;
    reg [DATA_W-1:0]     a_saw;
    reg [DATA_W-1:0]     qa_exp [0:31];
    integer              qa_commit_n;

    // Cycle stamps (edge counts) for marker lines.
    integer              cyc;
    integer              enq_cyc;
    integer              mslot;
    integer              crec;

    serial_fifo_top #(
        .DATA_W(DATA_W),
        .DEPTH(DEPTH),
        .ADDR_W(ADDR_W),
        .AF_LEVEL(`FIFO_AF_LEVEL),
        .AE_LEVEL(`FIFO_AE_LEVEL)
    ) u_a (
        .clk(clk),
        .rst_n(rst_n),
        .authority(authority_sel),
        .ser_bit(ser_bit),
        .ser_tick(ser_tick),
        .start_evt(start_evt),
        .stop_evt(stop_evt),
        .ser_word(a_ser_word),
        .ser_commit(a_ser_commit),
        .mark_start(a_mark_start),
        .mark_stop(a_mark_stop),
        .enq_beat(a_enq_beat),
        .rd_en(a_rd_en),
        .rd_data(a_rd_data),
        .full(a_full),
        .empty(a_empty),
        .almost_full(a_af),
        .almost_empty(a_ae),
        .level(a_level)
    );

    sync_fifo #(
        .DATA_W(DATA_W),
        .DEPTH(DEPTH),
        .ADDR_W(ADDR_W),
        .AF_LEVEL(`FIFO_AF_LEVEL),
        .AE_LEVEL(`FIFO_AE_LEVEL)
    ) u_b (
        .clk(clk),
        .rst_n(rst_n),
        .wr_en(b_wr_en),
        .wr_data(b_wr_data),
        .rd_en(b_rd_en),
        .rd_data(b_rd_data),
        .full(b_full),
        .empty(b_empty),
        .almost_full(b_af),
        .almost_empty(b_ae),
        .level(b_level)
    );

    initial clk = 1'b0;
    always #5 clk = ~clk;

    initial cyc = 0;
    always @(posedge clk) cyc = cyc + 1;

    // ---- Active-region monitor: log the accepted FIFO enqueue beat. ----
    // a_enq_beat is high during the commit-pulse cycle; the posedge at which
    // this monitor fires is the edge the FIFO captures the word on.
    integer enq_rec;
    initial begin
        enq_cyc = 0;
        enq_rec = 0;
    end
    always @(posedge clk) begin
        enq_cyc = enq_cyc + 1;
        if (a_enq_beat === 1'b1) begin
            $display("SER_QA_ENQ mode=%0d rec=%0d cycle=%0d word=%02h",
                     authority, enq_rec, enq_cyc, a_ser_word);
            enq_rec = enq_rec + 1;
        end
    end

    // ---- Post-edge monitor: slot/event/commit markers + QA capture. ----
    initial mslot = 0;
    initial crec = 0;
    always @(posedge clk) begin
        #1;
        if (ser_tick === 1'b1) begin
            $display("SER_SLOT mode=%0d pour=%0d slot=%0d local=%0d cycle=%0d bit=%0b start=%0b stop=%0b",
                     authority, mslot / M, mslot, mslot % M, cyc,
                     ser_bit, start_evt, stop_evt);
            if (start_evt === 1'b1)
                $display("SER_EVENT mode=%0d kind=START pour=%0d slot=%0d cycle=%0d",
                         authority, mslot / M, mslot, cyc);
            if (stop_evt === 1'b1)
                $display("SER_EVENT mode=%0d kind=STOP pour=%0d slot=%0d cycle=%0d",
                         authority, mslot / M, mslot, cyc);
            if (a_ser_commit === 1'b1) begin
                $display("SER_COMMIT mode=%0d pour=%0d rec=%0d slot=%0d cycle=%0d word=%02h authority=%0d",
                         authority, mslot / M, crec, mslot, cyc, a_ser_word, authority);
                qa_exp[crec] = a_ser_word;
                crec = crec + 1;
                qa_commit_n = crec;
            end
            mslot = mslot + 1;
        end
    end

    // ---- Queue B parallel tasks (the untouched whole-word port). ----
    task automatic push_b(input [DATA_W-1:0] d);
        begin
            @(posedge clk); #1;
            if (b_full) begin
                $display("FAIL QB unexpected full data=%02h level=%0d", d, b_level);
                errors = errors + 1;
            end else begin
                b_wr_en = 1'b1;
                b_wr_data = d;
                @(posedge clk); #1;
                b_wr_en = 1'b0;
                qb_exp[qb_tail] = d;
                qb_tail = qb_tail + 1;
            end
        end
    endtask

    task automatic pop_b_check(input integer rec);
        begin
            @(posedge clk); #1;
            if (b_empty) begin
                $display("FAIL QB empty at rec=%0d level=%0d", rec, b_level);
                errors = errors + 1;
            end else begin
                qb_saw = b_rd_data;
                b_rd_en = 1'b1;
                @(posedge clk); #1;
                b_rd_en = 1'b0;
                $display("SER_QB_POP mode=%0d rec=%0d word=%02h", authority, rec, qb_saw);
                if (qb_saw !== qb_exp[qb_head]) begin
                    $display("FAIL QB mismatch rec=%0d got=%02h exp=%02h",
                             qb_head, qb_saw, qb_exp[qb_head]);
                    errors = errors + 1;
                end
                qb_head = qb_head + 1;
            end
        end
    endtask

    task automatic pop_a_check(input integer rec);
        begin
            @(posedge clk); #1;
            if (a_empty) begin
                $display("FAIL QA empty at rec=%0d level=%0d", rec, a_level);
                errors = errors + 1;
            end else begin
                // Capture the current FIFO head BEFORE the pop edge advances rptr.
                a_saw = a_rd_data;
                a_rd_en = 1'b1;
                @(posedge clk); #1;
                a_rd_en = 1'b0;
                $display("SER_QA_POP mode=%0d rec=%0d word=%02h", authority, rec, a_saw);
                if (a_saw !== qa_exp[rec]) begin
                    $display("FAIL QA mismatch rec=%0d got=%02h exp=%02h",
                             rec, a_saw, qa_exp[rec]);
                    errors = errors + 1;
                end
            end
        end
    endtask

    initial begin
        errors = 0;
        qb_head = 0;
        qb_tail = 0;
        qa_commit_n = 0;
        crec = 0;
        mslot = 0;
        enq_rec = 0;

        authority = 0;
        if (!$value$plusargs("COMMIT_MODE=%d", authority))
            if (!$value$plusargs("AUTHORITY=%d", authority))
                authority = 0;

        if (authority == 0)
            $dumpfile("data/runs/serial_start.vcd");
        else
            $dumpfile("data/runs/serial_stop.vcd");
        $dumpvars(0, tb_serial_commit);

        $readmemh("data/fixtures/serial_slots.hex", slot_mem);

        // Defaults / reset.
        rst_n = 1'b0;
        ser_bit = 1'b0;
        ser_tick = 1'b0;
        start_evt = 1'b0;
        stop_evt = 1'b0;
        a_rd_en = 1'b0;
        b_wr_en = 1'b0;
        b_wr_data = {DATA_W{1'b0}};
        b_rd_en = 1'b0;
        repeat (4) @(posedge clk);
        #1;
        rst_n = 1'b1;
        repeat (2) @(posedge clk);
        #1;

        if (authority == 0)
            $display("SER_POLICY mode=0 name=serial_start_commit discipline=START_COMMIT");
        else
            $display("SER_POLICY mode=1 name=serial_stop_commit discipline=STOP_COMMIT");
        $display("SER_INFO mode=%0d slots_per_pour=%0d pours=%0d fixture=data/fixtures/serial_slots.hex",
                 authority, M, POURS);

        // ---- Queue B: fixed parallel-port exercise, identical for both modes.
        for (k = 0; k < 6; k = k + 1)
            push_b(8'hB0 + k[7:0]);
        for (k = 0; k < 6; k = k + 1)
            pop_b_check(k);
        $display("SER_QB_DONE mode=%0d writes=6 pops=6 level=%0d", authority, b_level);

        // ---- Queue A: pour the same fixed bit stream twice, back-to-back.
        $display("SER_POUR_BEGIN mode=%0d total_slots=%0d", authority, M * POURS);
        for (k = 0; k < M * POURS; k = k + 1) begin
            @(negedge clk);
            mc = k % M;
            code = slot_mem[mc];
            ser_bit   = code[0];
            stop_evt  = code[1];
            start_evt = code[2];
            ser_tick  = 1'b1;
            if (mc == 0)
                $display("SER_POUR_SLICE mode=%0d pour=%0d global_slot=%0d",
                         authority, k / M, k);
        end
        @(negedge clk);
        ser_tick  = 1'b0;
        start_evt = 1'b0;
        stop_evt  = 1'b0;
        ser_bit   = 1'b0;
        repeat (2) @(posedge clk);
        #1;

        // ---- Drain queue A (16 boundary words: 8 per pour). ----
        for (k = 0; k < qa_commit_n; k = k + 1)
            pop_a_check(k);
        @(posedge clk); #1;
        if (!a_empty) begin
            $display("FAIL QA not empty after drain level=%0d", a_level);
            errors = errors + 1;
        end

        if (errors == 0) begin
            if (authority == 0)
                $display("SERIAL_TB_PASS COMMIT_MODE=0 POLICY=serial_start_commit commits=%0d qa_pops=%0d qb_pops=6",
                         qa_commit_n, qa_commit_n);
            else
                $display("SERIAL_TB_PASS COMMIT_MODE=1 POLICY=serial_stop_commit commits=%0d qa_pops=%0d qb_pops=6",
                         qa_commit_n, qa_commit_n);
        end else
            $display("SERIAL_TB_FAIL errors=%0d COMMIT_MODE=%0d", errors, authority);
        $finish;
    end
endmodule

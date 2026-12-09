`timescale 1ns/1ps
`include "../rtl/fifo_params.vh"

module tb_sync_fifo;
    localparam integer DATA_W = `FIFO_DATA_W;
    localparam integer DEPTH  = `FIFO_DEPTH;
    localparam integer ADDR_W = `FIFO_ADDR_W;
    localparam integer AF_LVL = `FIFO_AF_LEVEL;
    localparam integer AE_LVL = `FIFO_AE_LEVEL;

    reg                  clk;
    reg                  rst_n;
    reg                  wr_en;
    reg  [DATA_W-1:0]    wr_data;
    reg                  rd_en;
    wire [DATA_W-1:0]    rd_data;
    wire                 full;
    wire                 empty;
    wire                 almost_full;
    wire                 almost_empty;
    wire [ADDR_W:0]      level;

    integer i;
    integer errors;
    integer scenario;
    reg [DATA_W-1:0] expect_q [0:2047];
    integer q_head;
    integer q_tail;
    integer q_count;
    reg [DATA_W-1:0] saw;
    integer level_marks_ok;

    sync_fifo #(
        .DATA_W(DATA_W),
        .DEPTH(DEPTH),
        .ADDR_W(ADDR_W),
        .AF_LEVEL(AF_LVL),
        .AE_LEVEL(AE_LVL)
    ) dut (
        .clk(clk),
        .rst_n(rst_n),
        .wr_en(wr_en),
        .wr_data(wr_data),
        .rd_en(rd_en),
        .rd_data(rd_data),
        .full(full),
        .empty(empty),
        .almost_full(almost_full),
        .almost_empty(almost_empty),
        .level(level)
    );

    initial clk = 1'b0;
    always #5 clk = ~clk;

    task automatic clear_scoreboard;
        begin
            q_head = 0;
            q_tail = 0;
            q_count = 0;
        end
    endtask

    task automatic push_byte(input [DATA_W-1:0] d);
        begin
            @(posedge clk);
            #1;
            if (full) begin
                wr_en = 1'b0;
            end else begin
                wr_en   = 1'b1;
                wr_data = d;
                @(posedge clk);
                #1;
                wr_en = 1'b0;
                expect_q[q_tail] = d;
                q_tail = q_tail + 1;
                q_count = q_count + 1;
            end
        end
    endtask

    task automatic pop_check;
        begin
            @(posedge clk);
            #1;
            if (empty) begin
                rd_en = 1'b0;
            end else begin
                saw = rd_data;
                rd_en = 1'b1;
                @(posedge clk);
                #1;
                rd_en = 1'b0;
                if (saw !== expect_q[q_head]) begin
                    $display("FAIL mismatch got=%h exp=%h", saw, expect_q[q_head]);
                    errors = errors + 1;
                end
                q_head = q_head + 1;
                q_count = q_count - 1;
            end
        end
    endtask

    task automatic both_cycle(input [DATA_W-1:0] d);
        begin
            @(posedge clk);
            #1;
            wr_data = d;
            wr_en = ~full;
            rd_en = ~empty;
            if (wr_en) begin
                expect_q[q_tail] = d;
                q_tail = q_tail + 1;
                q_count = q_count + 1;
            end
            if (rd_en) begin
                saw = rd_data;
                if (saw !== expect_q[q_head]) begin
                    $display("FAIL both mismatch got=%h exp=%h", saw, expect_q[q_head]);
                    errors = errors + 1;
                end
                q_head = q_head + 1;
                q_count = q_count - 1;
            end
            @(posedge clk);
            #1;
            wr_en = 1'b0;
            rd_en = 1'b0;
        end
    endtask

    initial begin
        errors = 0;
        scenario = 0;
        level_marks_ok = 1;
        wr_en = 0;
        rd_en = 0;
        wr_data = 0;
        clear_scoreboard();
        rst_n = 0;
        repeat (4) @(posedge clk);
        rst_n = 1;
        @(posedge clk);

        // 1) fill then drain
        scenario = 1;
        for (i = 0; i < DEPTH; i = i + 1)
            push_byte(i[DATA_W-1:0] ^ 8'hA5);
        @(posedge clk); #1;
        if (!full) begin
            $display("FAIL expected full level=%0d", level);
            errors = errors + 1;
        end
        for (i = 0; i < DEPTH; i = i + 1)
            pop_check();
        @(posedge clk); #1;
        if (!empty) begin
            $display("FAIL expected empty level=%0d", level);
            errors = errors + 1;
        end

        // 2) alternating write/read
        scenario = 2;
        for (i = 0; i < 20; i = i + 1) begin
            push_byte(i[7:0] + 8'h11);
            pop_check();
        end

        // 3) empty pop / full push must not drift
        scenario = 3;
        @(posedge clk);
        rd_en = 1'b1;
        @(posedge clk);
        rd_en = 1'b0;
        #1;
        if (!empty || level != 0) begin
            $display("FAIL empty pop drifted level=%0d", level);
            errors = errors + 1;
        end
        for (i = 0; i < DEPTH; i = i + 1)
            push_byte(8'h5A);
        @(posedge clk); #1;
        wr_en = 1'b1;
        wr_data = 8'hFF;
        @(posedge clk);
        wr_en = 1'b0;
        #1;
        if (!full || level != DEPTH) begin
            $display("FAIL full push drifted level=%0d", level);
            errors = errors + 1;
        end
        for (i = 0; i < DEPTH; i = i + 1)
            pop_check();

        // 4) mid-stream reset clears occupancy
        scenario = 4;
        for (i = 0; i < 7; i = i + 1)
            push_byte(8'h30 + i[7:0]);
        @(posedge clk); #1;
        rst_n = 0;
        @(posedge clk); #1;
        rst_n = 1;
        clear_scoreboard();
        @(posedge clk); #1;
        if (!empty || level != 0 || almost_full) begin
            $display("FAIL mid reset level=%0d empty=%b af=%b", level, empty, almost_full);
            errors = errors + 1;
        end

        // 5) almost-full / almost-empty thresholds
        scenario = 5;
        for (i = 0; i < AE_LVL; i = i + 1)
            push_byte(8'h40 + i[7:0]);
        @(posedge clk); #1;
        if (!almost_empty) begin
            $display("FAIL expected almost_empty at level=%0d", level);
            errors = errors + 1;
            level_marks_ok = 0;
        end
        for (i = AE_LVL; i < AF_LVL; i = i + 1)
            push_byte(8'h50 + i[7:0]);
        @(posedge clk); #1;
        if (!almost_full || almost_empty) begin
            $display("FAIL AF/AE lamps level=%0d af=%b ae=%b", level, almost_full, almost_empty);
            errors = errors + 1;
            level_marks_ok = 0;
        end
        for (i = 0; i < AF_LVL; i = i + 1)
            pop_check();

        // 6) simultaneous push+pop keeps order
        scenario = 6;
        for (i = 0; i < 4; i = i + 1)
            push_byte(8'h80 + i[7:0]);
        for (i = 0; i < 12; i = i + 1)
            both_cycle(8'h90 + i[7:0]);
        while (q_count > 0)
            pop_check();
        @(posedge clk); #1;
        if (!empty) begin
            $display("FAIL both-cycle drain level=%0d", level);
            errors = errors + 1;
        end

        if (errors == 0) begin
            $display("TB_PASS scenarios=6");
            $display("LEVEL_MARKS_OK=%0d", level_marks_ok);
        end else begin
            $display("TB_FAIL errors=%0d", errors);
            $display("LEVEL_MARKS_OK=%0d", level_marks_ok);
        end
        $finish;
    end
endmodule

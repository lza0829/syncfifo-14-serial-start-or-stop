`timescale 1ns/1ps
`include "../rtl/fifo_params.vh"

// Focused occupancy-lamp walk: step level 0..DEPTH and check lamp truth table.
module tb_level_marks;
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
    integer exp_af;
    integer exp_ae;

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

    initial begin
        errors = 0;
        wr_en = 0;
        rd_en = 0;
        wr_data = 0;
        rst_n = 0;
        repeat (3) @(posedge clk);
        rst_n = 1;
        @(posedge clk);

        for (i = 0; i <= DEPTH; i = i + 1) begin
            @(posedge clk); #1;
            exp_af = (level >= AF_LVL);
            exp_ae = (level <= AE_LVL);
            if ((almost_full !== 1'b1 && exp_af != 0) ||
                (almost_full !== 1'b0 && exp_af == 0) ||
                (almost_empty !== 1'b1 && exp_ae != 0) ||
                (almost_empty !== 1'b0 && exp_ae == 0)) begin
                $display("FAIL lamps level=%0d af=%b/%0d ae=%b/%0d",
                         level, almost_full, exp_af, almost_empty, exp_ae);
                errors = errors + 1;
            end
            if (i == 0 && !empty) begin
                $display("FAIL empty lamp at 0");
                errors = errors + 1;
            end
            if (i == DEPTH && !full) begin
                $display("FAIL full lamp at DEPTH");
                errors = errors + 1;
            end
            if (i < DEPTH) begin
                wr_en = 1'b1;
                wr_data = i[7:0] ^ 8'h3C;
                @(posedge clk);
                wr_en = 1'b0;
            end
        end

        if (errors == 0)
            $display("MARKS_PASS steps=%0d", DEPTH + 1);
        else
            $display("MARKS_FAIL errors=%0d", errors);
        $finish;
    end
endmodule

// Serial-port queue top: serial commit packer drives the existing synchronous
// FIFO (queue A) through its unchanged parallel whole-word write port.
//
// The parallel FIFO datapath itself is untouched; this wrapper only adds the
// serial window/authority front-end and exposes the actual enqueue beat
// (the FIFO write-enable qualified by !full) for waveform annotation.
`include "fifo_params.vh"

module serial_fifo_top #(
    parameter integer DATA_W   = `FIFO_DATA_W,
    parameter integer DEPTH    = `FIFO_DEPTH,
    parameter integer ADDR_W   = `FIFO_ADDR_W,
    parameter integer AF_LEVEL = `FIFO_AF_LEVEL,
    parameter integer AE_LEVEL = `FIFO_AE_LEVEL
) (
    input  wire                 clk,
    input  wire                 rst_n,
    input  wire                 authority,   // 0=start commit, 1=stop commit
    input  wire                 ser_bit,
    input  wire                 ser_tick,
    input  wire                 start_evt,
    input  wire                 stop_evt,
    output wire [DATA_W-1:0]    ser_word,    // last committed boundary word
    output wire                 ser_commit, // one-cycle authority commit pulse
    output wire                 mark_start,  // start event mark
    output wire                 mark_stop,   // stop event mark
    output wire                 enq_beat,    // actual FIFO enqueue beat (we)
    input  wire                 rd_en,
    output wire [DATA_W-1:0]    rd_data,
    output wire                 full,
    output wire                 empty,
    output wire                 almost_full,
    output wire                 almost_empty,
    output wire [ADDR_W:0]      level
);

    wire [DATA_W-1:0] commit_word;
    wire              commit_pulse;

    serial_commit_rx #(
        .DATA_W(DATA_W)
    ) u_rx (
        .clk        (clk),
        .rst_n      (rst_n),
        .authority  (authority),
        .ser_bit    (ser_bit),
        .ser_tick   (ser_tick),
        .start_evt  (start_evt),
        .stop_evt   (stop_evt),
        .rx_word    (commit_word),
        .rx_commit  (commit_pulse),
        .mark_start (mark_start),
        .mark_stop  (mark_stop),
        .pack_cnt   (),
        .pack_shift ()
    );

    sync_fifo #(
        .DATA_W(DATA_W),
        .DEPTH(DEPTH),
        .ADDR_W(ADDR_W),
        .AF_LEVEL(AF_LEVEL),
        .AE_LEVEL(AE_LEVEL)
    ) u_q (
        .clk           (clk),
        .rst_n         (rst_n),
        .wr_en         (commit_pulse),
        .wr_data       (commit_word),
        .rd_en         (rd_en),
        .rd_data       (rd_data),
        .full          (full),
        .empty         (empty),
        .almost_full   (almost_full),
        .almost_empty  (almost_empty),
        .level         (level)
    );

    assign ser_word   = commit_word;
    assign ser_commit = commit_pulse;
    // sync_fifo gates its internal write with its not-full pointer; this is
    // exactly the accepted enqueue beat visible on the waveform.
    assign enq_beat   = commit_pulse & ~full;

endmodule

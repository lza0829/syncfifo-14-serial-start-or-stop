// Serial bit-window byte assembler with a selectable commit authority.
//
// authority = 0 : START_COMMIT (起始提交)
//   A start event anchors an 8-bit window built from the eight slots that
//   FOLLOW the start slot. The word is committed on the edge that samples the
//   eighth post-start bit. A stop event has no authority over this ledger and
//   must never amend the committed word. When the eighth bit of one window
//   lands on the same slot as the next start marker (back-to-back windows),
//   the old account is closed with the bit sampled on that edge before the
//   new window is re-anchored.
//
// authority = 1 : STOP_COMMIT (结束提交)
//   Every tick shifts the current bit through an 8-deep rolling window. Only
//   a stop event commits the eight slots preceding the stop slot (the shift
//   register value BEFORE this edge's shift). A start event never commits.
//
// All state is clocked; rx_commit is a one-cycle registered pulse. The module
// is written inferring flip-flops only (no latches).
module serial_commit_rx #(
    parameter integer DATA_W = 8
) (
    input  wire                  clk,
    input  wire                  rst_n,
    input  wire                  authority,   // 0 = start commit, 1 = stop commit
    input  wire                  ser_bit,
    input  wire                  ser_tick,
    input  wire                  start_evt,
    input  wire                  stop_evt,
    output reg  [DATA_W-1:0]     rx_word,
    output reg                   rx_commit,
    output wire                  mark_start,  // qualified start event (wave mark)
    output wire                  mark_stop,   // qualified stop event (wave mark)
    output reg  [3:0]            pack_cnt,
    output reg  [DATA_W-1:0]     pack_shift   // live assembly window (wave mark)
);

    wire start_q = ser_tick & start_evt;
    wire stop_q  = ser_tick & stop_evt;

    assign mark_start = start_q;
    assign mark_stop  = stop_q;

    // LSB-first shift: feeding b0..b7 in order yields {b7,...,b0}, i.e. the
    // first received bit lands at word bit 0.
    function [DATA_W-1:0] shift_lsb;
        input [DATA_W-1:0] acc;
        input              b;
        begin
            shift_lsb = {b, acc[DATA_W-1:1]};
        end
    endfunction

    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            pack_shift <= {DATA_W{1'b0}};
            pack_cnt   <= 4'd0;
            rx_word    <= {DATA_W{1'b0}};
            rx_commit  <= 1'b0;
        end else begin
            rx_commit <= 1'b0;  // default keeps the commit pulse exactly one cycle
            // The window advances only on an actual bit-slot tick; idle cycles
            // (e.g. while the parallel queue B is exercised) must not shift or
            // count bits.
            if (ser_tick) begin
                if (authority == 1'b0) begin : g_start_authority
                    if (start_evt) begin
                        // The start event establishes the new window anchor.
                        if (pack_cnt == 4'd7) begin
                            // The previous window's eighth bit is this same slot:
                            // close the old account using the bit sampled now.
                            rx_word   <= shift_lsb(pack_shift, ser_bit);
                            rx_commit <= 1'b1;
                        end
                        pack_shift <= {DATA_W{1'b0}};
                        pack_cnt   <= 4'd0;
                    end else if (pack_cnt < 4'd8) begin
                        pack_shift <= shift_lsb(pack_shift, ser_bit);
                        if (pack_cnt == 4'd7) begin
                            // This edge samples the eighth post-start bit.
                            pack_cnt  <= 4'd8;
                            rx_word   <= shift_lsb(pack_shift, ser_bit);
                            rx_commit <= 1'b1;
                        end else begin
                            pack_cnt  <= pack_cnt + 4'd1;
                        end
                    end
                end else begin : g_stop_authority
                    // Rolling last-eight-slot window, shifted on every bit tick.
                    pack_shift <= shift_lsb(pack_shift, ser_bit);
                    if (stop_evt) begin
                        // pack_shift still holds slots [stop-8 .. stop-1] because
                        // the shift above takes effect only after this edge.
                        rx_word   <= pack_shift;
                        rx_commit <= 1'b1;
                    end
                end
            end
        end
    end

endmodule

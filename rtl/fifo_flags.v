// Occupancy lamps: full / empty / almost-full / almost-empty from live level.
module fifo_flags #(
    parameter integer ADDR_W   = 4,
    parameter integer DEPTH    = 16,
    parameter integer AF_LEVEL = 12,
    parameter integer AE_LEVEL = 4
) (
    input  wire [ADDR_W:0] level,
    output wire            full,
    output wire            empty,
    output wire            almost_full,
    output wire            almost_empty
);
    assign full         = (level == DEPTH[ADDR_W:0]);
    assign empty        = (level == {(ADDR_W+1){1'b0}});
    assign almost_full  = (level >= AF_LEVEL[ADDR_W:0]);
    assign almost_empty = (level <= AE_LEVEL[ADDR_W:0]);
endmodule

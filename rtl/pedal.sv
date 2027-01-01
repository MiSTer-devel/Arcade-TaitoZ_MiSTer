// A pedal from 0, released, to 255. The games have a switch for it, or a potentiometer
// that the board turns into 8 positions in Gray code.
module pedal(
    input             clk,

    input       [7:0] level,

    output reg        pressed,
    output      [2:0] position      // Gray code from 000 to 100
);

wire [2:0] step = level[7:5];
assign position = step ^ { 1'b0, step[2:1] };

// The switch closes at about a third of the way and opens a bit below that
always_ff @(posedge clk) pressed <= level >= (pressed ? 8'd52 : 8'd80);

endmodule

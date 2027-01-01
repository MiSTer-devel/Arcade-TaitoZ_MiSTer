// Vibration for the motors of a gamepad.
//
// S.C.I., Double Axle and Battle Shark have an output for a motor in the wheel or grip. S.C.I. has it on for only
// 2 frames at a time, which is too short for the motor of a gamepad to start.
//
// Chase H.Q. has no such output. With the setting for the deluxe cabinet it tells the motor board what happens to the
// car, and that board moves the seat. The strengths and times here are made up, as that program is not known.
module rumble(
    input             clk,
    input             reset,
    input             frame,            // Once per frame

    input             vibration,

    input             motor_write,      // One clock for each write to the motor board
    input       [8:0] motor_addr,       // Of words
    input       [7:0] motor_data,

    output reg  [7:0] level_large,
    output reg  [7:0] level_small
);

localparam bit [8:0] MOTOR_SPEED_LOW = 9'h008, MOTOR_SPEED_HIGH = 9'h009, MOTOR_EVENT = 9'h010;

reg [2:0] vibration_time;
reg [1:0] rough_time;       // The game sends the kind of ground in every frame
reg [4:0] hit_time;
reg [7:0] speed_low, speed_high;

always_ff @(posedge clk) begin
    if (frame) begin
        if (vibration_time != 0) vibration_time <= vibration_time - 3'd1;
        if (rough_time != 0) rough_time <= rough_time - 2'd1;
        if (hit_time != 0) hit_time <= hit_time - 5'd1;
    end

    if (vibration) vibration_time <= 3'd6;

    if (motor_write) begin
        case (motor_addr)
            MOTOR_SPEED_LOW:  speed_low <= motor_data;
            MOTOR_SPEED_HIGH: speed_high <= motor_data;
            MOTOR_EVENT: begin
                case (motor_data)
                    8'h05, 8'h09: if (hit_time < 5'd12) hit_time <= 5'd12;  // Bump
                    8'h07, 8'h0c, 8'h0d, 8'h0e: rough_time <= 2'd3;         // Off the road
                    8'h08: rough_time <= 2'd0;                              // On the road
                    8'h0a: hit_time <= 5'd30;                               // Crash
                    default: ;
                endcase
            end
            default: ;
        endcase
    end

    { level_large, level_small } <= 16'h0000;
    if (vibration_time != 0 || hit_time != 0) { level_large, level_small } <= 16'hffff;
    else if (rough_time != 0 && { speed_high, speed_low } != 0) { level_large, level_small } <= 16'h3070;

    if (reset) begin
        vibration_time <= 3'd0;
        rough_time <= 2'd0;
        hit_time <= 5'd0;
        speed_low <= 8'd0;
        speed_high <= 8'd0;
        { level_large, level_small } <= 16'h0000;
    end
end

endmodule

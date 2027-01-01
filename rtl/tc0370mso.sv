// TC0370MSO: reads the sprite list, and shares the sprite RAM with the CPU
//
// Everything that the CPU can notice is here, with the timing of an S.C.I. board. The drawing has its own
// time, see sprite_draw.sv. It gets each sprite when this chip is done with it. What was measured is in
// "Sprite RAM sharing with the TC0370MSO" and "The order in which the TC0370MSO reads the list" of
// docs/discoveries.md:
//
// - While SEL is high the RAM is the chip's, and while it is low the CPU's. A line of 424 pixels has 172
//   times where it is high, each for one pixel. It never depends on the sprites or the CPU.
// - In each of these slots the chip reads the next word of a sprite. It reads the 4 words again and again,
//   once for each line of the sprite's height and at least 4 times, and then goes to the next sprite. Only
//   the first reading is used.
// - The lines are drawn from the last one up. A sprite that is not finished at the end of the time for a
//   list has only its lower part.
// - Sprite 511 is read again until the time is over.
//
// With big = 1 it is used for the TC0020VAR of Chase H.Q., which has 256 sprites that are 32, 64 or 128 pixels wide and
// up to 128 lines high. A Chase H.Q. board draws as many pixels in a line as S.C.I., so a line of a sprite takes half
// a reading, one or two here, and the time is that of at least 4 lines. How the CPU gets to the RAM is taken from
// S.C.I. See "Chase H.Q." in docs/discoveries.md.

module TC0370MSO #(parameter SS_IDX=-1) (
    input             clk,
    input             ce_pixel,
    input             reset,

    input             run,          // 0: the list stops where it is
    input             big,          // TC0020VAR

    input       [8:0] pixel,        // From HSYNC, 0-423
    input             start_line,   // A list starts in this line, for each line of 424 pixels
    input             stop_line,    // and the time for it ends in this one

    // RAM
    output            SEL,
    output     [10:0] RA,           // The sprite and the word of it
    input      [15:0] RDin,

    // A sprite that was read. lines is how many of its lines are drawn, from the last one
    output reg        sprite_valid,
    output reg [63:0] sprite_data,  // The first word is in the low bits
    output reg  [7:0] sprite_lines,

    ssbus_if.slave    ssbus
);

// High for one pixel and low for one, but in 320 pixels of the line every 4th one is missing
assign SEL = ~pixel[0] & ~(pixel >= 9'd60 && pixel <= 9'd372 && pixel[2:0] == 3'd4);

// The first slot of a list is the one of the next pixel, and the last one before the end is the one before it
wire  [8:0] last_pixel = big ? 9'd355 : 9'd19;

reg         active;
reg         first;          // The first reading of this sprite
reg   [8:0] sprite;
reg   [1:0] word;
reg   [8:0] readings;       // done of this sprite
reg  [63:0] data;
reg         last_again;     // The last sprite was already read in this list

assign RA = { sprite, word };

wire  [7:0] height = { 1'b0, data[15] & big, data[14:9] } + 8'd1;
wire        wide = big & data[22];                  // 128 pixels, two readings for a line
wire        narrow = big & ~data[22] & ~data[21];   // 32 pixels, two lines for a reading
wire  [8:0] readings_next = readings + 9'd1;
wire  [7:0] height_4 = height < 8'd4 ? 8'd4 : height;
wire  [8:0] needed = wide ? { height_4, 1'b0 } : narrow ? { 2'd0, height_4[7:1] } + { 8'd0, height_4[0] } : { 1'b0, height_4 };
wire  [1:0] last_word = narrow & height_4[0] & readings_next == needed ? 2'd1 : 2'd3;   // Only half of the last reading
wire  [8:0] last_sprite = big ? 9'd255 : 9'd511;

wire  [9:0] lines_read = wide ? { 2'd0, readings[8:1] } : narrow ? { readings, word[1] } : { 1'b0, readings };
wire  [7:0] lines_done = lines_read < { 2'd0, height } ? lines_read[7:0] : height;

wire [85:0] ss_restored;
wire        ss_wr;

always_ff @(posedge clk) begin
    sprite_valid <= 0;

    if (ce_pixel & run) begin
        if (SEL) begin
            word <= word + 2'd1;

            if (active) begin
                if (first) data[word * 16 +: 16] <= RDin;

                if (word == last_word) begin
                    word <= 2'd0;
                    first <= 0;
                    readings <= readings_next;

                    if (readings_next == needed) begin
                        // To draw the last sprite again makes no difference if it did not change
                        sprite_valid <= ~(last_again && data == sprite_data);
                        sprite_data <= data;
                        sprite_lines <= height;

                        first <= 1;
                        readings <= 9'd0;
                        if (sprite == last_sprite) last_again <= 1;
                        else sprite <= sprite + 9'd1;
                    end
                end
            end
        end

        if (pixel == last_pixel && stop_line && active) begin
            active <= 0;
            if (~first) begin
                sprite_valid <= ~(last_again && data == sprite_data);
                sprite_data <= data;
                sprite_lines <= lines_done;
            end
        end

        if (pixel == last_pixel && start_line) begin
            active <= 1;
            first <= 1;
            sprite <= 9'd0;
            word <= 2'd0;       // It is 0 here anyway, because a line has 43 readings of 4 words
            readings <= 9'd0;
            last_again <= 0;
        end
    end

    if (ss_wr) { readings[8:7], data, readings[6:0], word, sprite, first, active } <= ss_restored;

    if (reset) begin
        active <= 0;
        first <= 1;
        sprite <= 9'd0;
        word <= 2'd0;
        readings <= 9'd0;
        last_again <= 0;
    end
end

auto_save_adaptor #(.N_BITS(86), .SS_IDX(SS_IDX)) regs_ss(
    .clk,
    .ssbus,
    .bits_in({ readings[8:7], data, readings[6:0], word, sprite, first, active }),
    .bits_out(ss_restored),
    .bits_wr(ss_wr)
);

endmodule

`default_nettype none

// Tiny programmable pin engine: 32 instructions, held in flip-flops for now
//   SET: bit15=0, bits14:11 = value for uo_out[3:0], bits10:0 = extra wait cycles
//   JMP:  bits15:13=100, bits12:10=000, bits4:0 = target address
//         bit9=1: jump only if ui pin bits7:5 equals bit8
//         bit9=0, bit8=1: jump only if the last WAIT timed out
//   TIMEOUT: bits15:13=100, bits12:10=001, bit9=1, bits8:0 = limit for every
//         later WAIT, in units of 64 cycles (0 = wait for ever)
//   LOOP: bits15:13=100, bit12=1, bits11:8 = count-1, bit5 = outer counter,
//         bits4:0 = target address
//   PULL: bits15:13=100, bits12:10=001, bit9=0: wait for a new transmit
//         byte; uo[4] is high while waiting
//   PIN:  bits15:13=100, bit12=0, bit11=1, bits10:9 = pin, bit8 = level,
//         bits7:0 = extra cycles (changes one output, leaves the others)
//   OUT:  bits15:13=111, bit12 = msb first, bits11:10 = pin,
//         bits9:0 = extra cycles (sends the next bit of the transmit byte)
//   WAIT: bits15:13=101, bit12 = level, bits11:3 = extra cycles, bits2:0 = ui pin
//   IN:   bits15:13=110, bits12:3 = extra cycles, bits2:0 = ui pin
//         (shifts the pin into the receive byte; uio[7] high = msb first)
//
// Open-drain mode (uio[6] high), for buses such as I2C:
//   outputs 0 and 1 also control uio[4] (SDA) and uio[5] (SCL): 0 pulls the
//   line low, 1 releases it. Inputs 0 and 1 then read uio[4] and uio[5].
module tt_um_kanishka200518_protocol (
    input  wire [7:0] ui_in,    // program byte when stopped, inputs when running
    output wire [7:0] uo_out,   // protocol outputs
    input  wire [7:0] uio_in,   // [3:0] control, [5:4] open-drain lines, [7:6] modes
    output wire [7:0] uio_out,
    output wire [7:0] uio_oe,
    input  wire       ena,
    input  wire       clk,
    input  wire       rst_n
);
  reg [15:0] mem [0:31];
  reg [5:0]  waddr;      // byte address while loading
  reg [7:0]  low_byte;
  reg [4:0]  pc;
  reg [10:0] wait_cnt;
  reg [3:0]  pins;
  reg [2:0]  wr_sync;
  reg [1:0]  run_sync;

  reg [7:0]  in_meta;    // two-stage synchroniser for the input pins
  reg [7:0]  in_sync;
  reg [7:0]  rx;         // received byte
  reg [7:0]  tx;         // transmit byte, rotates as it is sent
  reg [3:0]  loop_cnt;
  reg [3:0]  outer_cnt;  // second counter, so loops can nest once
  reg [7:0]  tx_buf;     // next byte from the host
  reg        tx_full;    // tx_buf has not been pulled yet
  reg [1:0]  od;         // open-drain lines, 1 = released
  reg [8:0]  limit;      // WAIT time limit, in units of 64 cycles
  reg [14:0] waited;     // cycles spent in the current WAIT
  reg        timed_out;  // the last WAIT gave up

  wire        wr_edge = wr_sync[1] & ~wr_sync[2];
  wire        run     = run_sync[1];
  wire [15:0] instr   = mem[pc];

  wire is_pull = instr[15:13] == 3'b100 && instr[12:9] == 4'b0010;
  wire need_byte = run && wait_cnt == 0 && is_pull && !tx_full;
  wire [3:0] count = instr[5] ? outer_cnt : loop_cnt;
  wire       expired = limit != 0 && waited == {limit, 6'b0} - 15'd1;
  wire       take_jump = instr[9] ? in_sync[instr[7:5]] == instr[8]
                                  : !instr[8] || timed_out;

  always @(posedge clk) begin
    if (!rst_n) begin
      waddr    <= 0;
      low_byte <= 0;
      pc       <= 0;
      wait_cnt <= 0;
      pins     <= 0;
      wr_sync  <= 0;
      run_sync <= 0;
      in_meta  <= 0;
      in_sync  <= 0;
      rx       <= 0;
      tx       <= 0;
      loop_cnt <= 0;
      od       <= 2'b11;
      outer_cnt <= 0;
      tx_buf   <= 0;
      tx_full  <= 0;
      limit    <= 0;
      waited   <= 0;
      timed_out <= 0;
    end else begin
      in_meta  <= uio_in[6] ? {ui_in[7:2], uio_in[5:4]} : ui_in;
      in_sync  <= in_meta;
      wr_sync  <= {wr_sync[1:0], uio_in[0]};
      run_sync <= {run_sync[0], uio_in[1]};
      if (!run) begin
        pc       <= 0;
        wait_cnt <= 0;
        pins     <= 0;
        loop_cnt <= 0;
        outer_cnt <= 0;
        od       <= 2'b11;
        limit    <= 0;
        waited   <= 0;
        timed_out <= 0;
        if (wr_edge && uio_in[3]) begin
          tx <= ui_in;
        end else if (wr_edge) begin
          if (!waddr[0]) low_byte <= ui_in;
          else mem[waddr[5:1]] <= {ui_in, low_byte};
          waddr <= waddr + 1'b1;
        end
      end else begin
        waddr <= 0;
        if (wait_cnt != 0) begin
          wait_cnt <= wait_cnt - 1'b1;
        end else if (!instr[15]) begin          // SET
          pins     <= instr[14:11];
          od       <= instr[12:11];
          wait_cnt <= instr[10:0];
          pc       <= pc + 1'b1;
        end else begin
          case (instr[14:13])
            2'b01: begin                        // WAIT
              if (in_sync[instr[2:0]] == instr[12]) begin
                wait_cnt  <= {2'b0, instr[11:3]};
                pc        <= pc + 1'b1;
                waited    <= 0;
                timed_out <= 0;
              end else if (expired) begin
                pc        <= pc + 1'b1;
                waited    <= 0;
                timed_out <= 1'b1;
              end else begin
                waited    <= waited + 1'b1;
              end
            end
            2'b10: begin                        // IN
              rx       <= uio_in[7] ? {rx[6:0], in_sync[instr[2:0]]}
                                    : {in_sync[instr[2:0]], rx[7:1]};
              wait_cnt <= {1'b0, instr[12:3]};
              pc       <= pc + 1'b1;
            end
            2'b11: begin                        // OUT
              pins[instr[11:10]] <= instr[12] ? tx[7] : tx[0];
              if (!instr[11]) od[instr[10]] <= instr[12] ? tx[7] : tx[0];
              tx       <= instr[12] ? {tx[6:0], tx[7]} : {tx[0], tx[7:1]};
              wait_cnt <= {1'b0, instr[9:0]};
              pc       <= pc + 1'b1;
            end
            default: begin
              if (instr[12]) begin              // LOOP
                if (count != instr[11:8]) begin
                  if (instr[5]) outer_cnt <= count + 1'b1;
                  else          loop_cnt  <= count + 1'b1;
                  pc <= instr[4:0];
                end else begin
                  if (instr[5]) outer_cnt <= 0;
                  else          loop_cnt  <= 0;
                  pc <= pc + 1'b1;
                end
              end else if (instr[11]) begin     // PIN
                pins[instr[10:9]] <= instr[8];
                if (!instr[10]) od[instr[9]] <= instr[8];
                wait_cnt <= {3'b0, instr[7:0]};
                pc       <= pc + 1'b1;
              end else if (instr[10]) begin
                if (instr[9]) begin             // TIMEOUT
                  limit <= instr[8:0];
                  pc    <= pc + 1'b1;
                end else if (tx_full) begin     // PULL
                  tx      <= tx_buf;
                  tx_full <= 0;
                  pc      <= pc + 1'b1;
                end
              end else begin                    // JMP
                pc <= take_jump ? instr[4:0] : pc + 1'b1;
              end
            end
          endcase
        end
      end
      // the host may hand over a byte at any time, running or stopped
      if (wr_edge && uio_in[3]) begin
        tx_buf  <= ui_in;
        tx_full <= 1'b1;
      end
    end
  end

  assign uo_out  = uio_in[2] ? rx : {3'b0, need_byte, pins};
  assign uio_out = 8'b0;
  // only ever pull low (uio_out is 0); external resistors pull the lines high
  assign uio_oe  = {2'b0, {2{uio_in[6] & run}} & ~od, 4'b0};

  wire _unused = &{ena, 1'b0};
endmodule

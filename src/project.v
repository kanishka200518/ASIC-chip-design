`default_nettype none

// Protocol emulator: two programmable pin engines, linked on chip.
//
// Each engine has its own 32-instruction program, counters, shift registers
// and 4-byte receive FIFO. Both see the same inputs.
//
//   SET: bit15=0, bits14:11 = value for outputs 3:0, bits10:0 = extra cycles
//   JMP:  bits15:13=100, bits12:10=000, bits4:0 = target address
//         bit9=1: jump only if input bits7:5 equals bit8
//         bit9=0, bit8=1: jump only if the last WAIT timed out
//   TIMEOUT: bits15:9=1000_011, bits8:0 = WAIT limit in units of 64 cycles
//   PULL: 16'h8400  wait for a transmit byte from the host
//   PULL LINK: 16'h8480  wait for a byte pushed by the OTHER engine
//   PUSH: 16'h8500  put the received byte into this engine's FIFO
//   LOOP: bits15:13=100, bit12=1, bits11:8 = count-1, bit5 = outer counter,
//         bits4:0 = target address
//   PIN:  bits15:11=10001, bits10:9 = pin, bit8 = level, bits7:0 = extra cycles
//   OUT:  bits15:13=111, bit12 = msb first, bits11:10 = pin, bits9:0 = cycles
//   WAIT: bits15:13=101, bit12 = level, bits11:3 = cycles, bits2:0 = input
//   IN:   bits15:13=110, bits12:3 = cycles, bits2:0 = input
//
// Output sharing: engine B owns an output once it has driven it (SET drives
// all four). Engine A has the rest. Open-drain lines are wired-AND.
// Engine B stays stopped until something is loaded into its program.
module tt_um_kanishka200518_protocol (
    input  wire [7:0] ui_in,    // program byte when stopped, inputs when running
    output wire [7:0] uo_out,   // protocol outputs and status
    input  wire [7:0] uio_in,   // [3:0] control, [5:4] open-drain lines, [7:6] modes
    output wire [7:0] uio_out,
    output wire [7:0] uio_oe,
    input  wire       ena,
    input  wire       clk,
    input  wire       rst_n
);
  reg [15:0] mem_a [0:31];
  reg [15:0] mem_b [0:31];
  reg [6:0]  waddr;      // byte address while loading: bit 6 picks engine B
  reg [7:0]  low_byte;
  reg        b_en;       // engine B has a program
  reg [2:0]  wr_sync;
  reg [1:0]  run_sync;
  reg [7:0]  in_meta;    // two-stage synchroniser for the input pins
  reg [7:0]  in_sync;
  reg [7:0]  tx_buf;     // next byte from the host
  reg        tx_full;    // tx_buf has not been pulled yet
  reg [2:0]  rd_bit;     // next bit of the FIFO head for the host
  reg        overrun;    // a byte was dropped because a FIFO was full

  wire wr_edge = wr_sync[1] & ~wr_sync[2];
  wire run     = run_sync[1];
  wire load_tx = wr_edge & uio_in[3];

  wire [4:0] pc_a, pc_b;
  wire [3:0] pins_a, pins_b, claim_a, claim_b;
  wire [1:0] od_a, od_b;
  wire [7:0] rx_a, rx_b, head_a, head_b;
  wire       want_a, want_b, push_a, push_b, link_a, link_b;
  wire       valid_a, valid_b, drop_a, drop_b;

  // engine A is served first if both want the host byte
  wire take_a = want_a & tx_full;
  wire take_b = want_b & tx_full & ~take_a;

  pin_engine a (
      .clk(clk), .rst_n(rst_n), .run(run), .in_sync(in_sync), .msb_first(uio_in[7]),
      .instr(mem_a[pc_a]), .pc(pc_a),
      .load_tx(load_tx), .load_data(ui_in), .host_data(tx_buf), .host_ok(take_a),
      .host_want(want_a), .link_valid(valid_b), .link_data(head_b), .link_pop(link_a),
      .push(push_a), .rx(rx_a), .pins(pins_a), .od(od_a), .claim(claim_a));

  pin_engine b (
      .clk(clk), .rst_n(rst_n), .run(run & b_en), .in_sync(in_sync), .msb_first(uio_in[7]),
      .instr(mem_b[pc_b]), .pc(pc_b),
      .load_tx(load_tx), .load_data(ui_in), .host_data(tx_buf), .host_ok(take_b),
      .host_want(want_b), .link_valid(valid_a), .link_data(head_a), .link_pop(link_b),
      .push(push_b), .rx(rx_b), .pins(pins_b), .od(od_b), .claim(claim_b));

  // while running, a strobe with uio[3] low steps through FIFO A, bit by bit
  wire host_step = run & wr_edge & ~uio_in[3] & valid_a;
  wire pop_a     = (host_step & rd_bit == 3'd7) | link_b;

  byte_fifo fifo_a (.clk(clk), .rst_n(rst_n), .push(push_a), .din(rx_a),
                    .pop(pop_a), .head(head_a), .valid(valid_a), .dropped(drop_a));
  byte_fifo fifo_b (.clk(clk), .rst_n(rst_n), .push(push_b), .din(rx_b),
                    .pop(link_a), .head(head_b), .valid(valid_b), .dropped(drop_b));

  always @(posedge clk) begin
    if (!rst_n) begin
      waddr    <= 0;
      low_byte <= 0;
      b_en     <= 0;
      wr_sync  <= 0;
      run_sync <= 0;
      in_meta  <= 0;
      in_sync  <= 0;
      tx_buf   <= 0;
      tx_full  <= 0;
      rd_bit   <= 0;
      overrun  <= 0;
    end else begin
      in_meta  <= uio_in[6] ? {ui_in[7:2], uio_in[5:4]} : ui_in;
      in_sync  <= in_meta;
      wr_sync  <= {wr_sync[1:0], uio_in[0]};
      run_sync <= {run_sync[0], uio_in[1]};

      if (run) begin
        waddr <= 0;
      end else if (wr_edge && !uio_in[3]) begin
        if (!waddr[0]) low_byte <= ui_in;
        else if (waddr[6]) begin
          mem_b[waddr[5:1]] <= {ui_in, low_byte};
          b_en <= 1'b1;
        end else mem_a[waddr[5:1]] <= {ui_in, low_byte};
        waddr <= waddr + 1'b1;
      end

      // the host may hand over a byte at any time, running or stopped
      if (load_tx) begin
        tx_buf  <= ui_in;
        tx_full <= 1'b1;
      end else if (take_a || take_b) begin
        tx_full <= 1'b0;
      end

      if (pop_a)          rd_bit <= 0;
      else if (host_step) rd_bit <= rd_bit + 1'b1;

      if (!run)                  overrun <= 0;
      else if (drop_a || drop_b) overrun <= 1'b1;
    end
  end

  wire [3:0] pins = (pins_a & ~claim_b) | (pins_b & claim_b);
  wire [1:0] od   = od_a & od_b;
  wire       need_byte = (want_a | want_b) & ~tx_full;
  wire       rx_bit    = valid_a & head_a[rd_bit];

  assign uo_out  = uio_in[2] ? (valid_a ? head_a : rx_a)
                             : {overrun, rx_bit, valid_a, need_byte, pins};
  assign uio_out = 8'b0;
  // only ever pull low (uio_out is 0); external resistors pull the lines high
  assign uio_oe  = {2'b0, {2{uio_in[6] & run}} & ~od, 4'b0};

`ifdef FORMAL
  reg past_valid = 0;
  always @(posedge clk) begin
    past_valid <= 1;
    if (!past_valid) assume (!rst_n);
    // engine B never leaves address 0 without a program
    else if ($past(!rst_n || !b_en)) assert (pc_b == 0);
  end
`endif

  wire _unused = &{ena, claim_a, 1'b0};
endmodule


// Four bytes, oldest first. A push into a full FIFO is dropped.
module byte_fifo (
    input  wire       clk,
    input  wire       rst_n,
    input  wire       push,
    input  wire [7:0] din,
    input  wire       pop,
    output wire [7:0] head,
    output wire       valid,
    output wire       dropped
);
  reg [7:0] data [0:3];
  reg [2:0] count;

  wire       do_pop  = pop && count != 0;
  wire       do_push = push && (count != 3'd4 || do_pop);
  wire [2:0] slot    = count - {2'b0, do_pop};

  assign head    = data[0];
  assign valid   = count != 0;
  assign dropped = push & ~do_push;

  integer i;
  always @(posedge clk) begin
    if (!rst_n) begin
      count <= 0;
      for (i = 0; i < 4; i = i + 1) data[i] <= 0;
    end else begin
      if (do_pop) for (i = 0; i < 3; i = i + 1) data[i] <= data[i+1];
      if (do_push) data[slot[1:0]] <= din;
      count <= slot + {2'b0, do_push};
    end
  end

`ifdef FORMAL
  reg past_valid = 0;
  always @(posedge clk) begin
    past_valid <= 1;
    if (!past_valid) assume (!rst_n);
    else assert (count <= 4);
  end
`endif
endmodule


// One engine: runs one instruction at a time with exact timing.
module pin_engine (
    input  wire        clk,
    input  wire        rst_n,
    input  wire        run,
    input  wire [7:0]  in_sync,
    input  wire        msb_first,
    input  wire [15:0] instr,
    output reg  [4:0]  pc,
    input  wire        load_tx,
    input  wire [7:0]  load_data,
    input  wire [7:0]  host_data,
    input  wire        host_ok,     // the host byte is ours this cycle
    output wire        host_want,   // waiting at a PULL
    input  wire        link_valid,
    input  wire [7:0]  link_data,
    output wire        link_pop,
    output wire        push,
    output reg  [7:0]  rx,          // received byte
    output reg  [3:0]  pins,
    output reg  [1:0]  od,          // open-drain lines, 1 = released
    output reg  [3:0]  claim        // outputs this engine has driven
);
  reg [10:0] wait_cnt;
  reg [7:0]  tx;         // transmit byte, rotates as it is sent
  reg [3:0]  loop_cnt;
  reg [3:0]  outer_cnt;  // second counter, so loops can nest once
  reg [8:0]  limit;      // WAIT time limit, in units of 64 cycles
  reg [14:0] waited;     // cycles spent in the current WAIT
  reg        timed_out;  // the last WAIT gave up

  wire exec      = run && wait_cnt == 0;
  wire is_stream = instr[15:9] == 7'b1000_010;   // PULL, PULL LINK, PUSH
  assign push      = exec && is_stream && instr[8];
  assign host_want = exec && is_stream && !instr[8] && !instr[7];
  assign link_pop  = exec && is_stream && !instr[8] && instr[7] && link_valid;

  wire [3:0] count = instr[5] ? outer_cnt : loop_cnt;
  wire       expired = limit != 0 && waited == {limit, 6'b0} - 15'd1;
  wire       take_jump = instr[9] ? in_sync[instr[7:5]] == instr[8]
                                  : !instr[8] || timed_out;

  always @(posedge clk) begin
    if (!rst_n) begin
      pc        <= 0;
      wait_cnt  <= 0;
      pins      <= 0;
      claim     <= 0;
      rx        <= 0;
      tx        <= 0;
      loop_cnt  <= 0;
      outer_cnt <= 0;
      od        <= 2'b11;
      limit     <= 0;
      waited    <= 0;
      timed_out <= 0;
    end else if (!run) begin
      pc        <= 0;
      wait_cnt  <= 0;
      pins      <= 0;
      claim     <= 0;
      loop_cnt  <= 0;
      outer_cnt <= 0;
      od        <= 2'b11;
      limit     <= 0;
      waited    <= 0;
      timed_out <= 0;
      if (load_tx) tx <= load_data;
    end else if (wait_cnt != 0) begin
      wait_cnt <= wait_cnt - 1'b1;
    end else if (!instr[15]) begin          // SET
      pins     <= instr[14:11];
      od       <= instr[12:11];
      claim    <= 4'b1111;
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
          rx       <= msb_first ? {rx[6:0], in_sync[instr[2:0]]}
                                : {in_sync[instr[2:0]], rx[7:1]};
          wait_cnt <= {1'b0, instr[12:3]};
          pc       <= pc + 1'b1;
        end
        2'b11: begin                        // OUT
          pins[instr[11:10]]  <= instr[12] ? tx[7] : tx[0];
          claim[instr[11:10]] <= 1'b1;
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
            pins[instr[10:9]]  <= instr[8];
            claim[instr[10:9]] <= 1'b1;
            if (!instr[10]) od[instr[9]] <= instr[8];
            wait_cnt <= {3'b0, instr[7:0]};
            pc       <= pc + 1'b1;
          end else if (instr[10]) begin
            if (instr[9]) begin             // TIMEOUT
              limit <= instr[8:0];
              pc    <= pc + 1'b1;
            end else if (instr[8]) begin    // PUSH
              pc    <= pc + 1'b1;
            end else if (instr[7]) begin    // PULL LINK
              if (link_valid) begin
                tx <= link_data;
                pc <= pc + 1'b1;
              end
            end else if (host_ok) begin     // PULL
              tx <= host_data;
              pc <= pc + 1'b1;
            end
          end else begin                    // JMP
            pc <= take_jump ? instr[4:0] : pc + 1'b1;
          end
        end
      endcase
    end
  end

`ifdef FORMAL
  reg past_valid = 0;
  always @(posedge clk) begin
    past_valid <= 1;
    if (!past_valid) assume (!rst_n);
    // an engine in a delay stays on the same instruction and counts down by one
    else if ($past(rst_n && run && wait_cnt != 0))
      assert (pc == $past(pc) && wait_cnt == $past(wait_cnt) - 11'd1);
  end
`endif
endmodule

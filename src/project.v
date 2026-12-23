`default_nettype none

// Tiny programmable pin engine: 16 instructions, held in flip-flops for now
//   SET: bit15=0, bits14:11 = value for uo_out[3:0], bits10:0 = extra wait cycles
//   JMP: bit15=1, bits3:0 = target address
module tt_um_example (
    input  wire [7:0] ui_in,    // program byte
    output wire [7:0] uo_out,   // protocol outputs
    input  wire [7:0] uio_in,   // [0] = write strobe, [1] = run
    output wire [7:0] uio_out,
    output wire [7:0] uio_oe,
    input  wire       ena,
    input  wire       clk,
    input  wire       rst_n
);
  reg [15:0] mem [0:15];
  reg [4:0]  waddr;      // byte address while loading
  reg [7:0]  low_byte;
  reg [3:0]  pc;
  reg [10:0] wait_cnt;
  reg [3:0]  pins;
  reg [2:0]  wr_sync;
  reg [1:0]  run_sync;

  wire        wr_edge = wr_sync[1] & ~wr_sync[2];
  wire        run     = run_sync[1];
  wire [15:0] instr   = mem[pc];

  always @(posedge clk) begin
    if (!rst_n) begin
      waddr    <= 0;
      low_byte <= 0;
      pc       <= 0;
      wait_cnt <= 0;
      pins     <= 0;
      wr_sync  <= 0;
      run_sync <= 0;
    end else begin
      wr_sync  <= {wr_sync[1:0], uio_in[0]};
      run_sync <= {run_sync[0], uio_in[1]};
      if (!run) begin
        pc       <= 0;
        wait_cnt <= 0;
        pins     <= 0;
        if (wr_edge) begin
          if (!waddr[0]) low_byte <= ui_in;
          else mem[waddr[4:1]] <= {ui_in, low_byte};
          waddr <= waddr + 1'b1;
        end
      end else begin
        waddr <= 0;
        if (wait_cnt != 0) begin
          wait_cnt <= wait_cnt - 1'b1;
        end else if (instr[15]) begin
          pc <= instr[3:0];
        end else begin
          pins     <= instr[14:11];
          wait_cnt <= instr[10:0];
          pc       <= pc + 1'b1;
        end
      end
    end
  end

  assign uo_out  = {4'b0, pins};
  assign uio_out = 8'b0;
  assign uio_oe  = 8'b0;

  wire _unused = &{ena, uio_in[7:2], 1'b0};
endmodule

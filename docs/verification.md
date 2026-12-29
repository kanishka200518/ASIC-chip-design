# Verification

## Directed tests (`test/test.py`)

16 cocotb tests run the protocol programs against small models of the other device and check the bits and, where it matters, the cycle counts. They include a UART sender about 3% fast and slow, I2C devices that do and do not acknowledge, and a ping with and without a reply.

## Random tests (`test/test_random.py`)

`tools/sim.py` is a cycle-accurate Python reference model. The test loads 150 programs of random instructions, drives random inputs for 400 cycles each, and compares the outputs and open-drain controls on every cycle. It fails if any instruction kind, or a wait timeout, never occurs.

Longer runs outside CI, with 2400 programs and two other seeds, found no mismatch. In an earlier version, two bugs planted in a copy of the hardware were detected as a mismatch.

Limits: the model was written to match the Verilog, by the same author. It finds differences between the two, not a shared wrong idea. There is no formal verification.

## Built circuit

The GitHub flow reruns the tests on the gate-level netlist (`gl_test`) and runs Tiny Tapeout's precheck.

## Timing and area

Measured on the 8x4 build before branching and timeouts were added:

| Item | Result |
|---|---|
| Clock target | 60 MHz |
| Worst setup slack | +5.94 ns |
| Worst hold slack | +0.12 ns |
| Core area used | about 6% |
| Flip-flops | 607 |

These are tool estimates, not silicon measurements.

## Lessons

- The official CMOS5L SRAM example failed its power-connectivity check with the tool version used, so program memory is built from flip-flops.
- Random testing showed that inputs changing too often never let a wait time out. Some runs now keep inputs still.

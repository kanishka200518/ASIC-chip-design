# Verification

## Directed tests (`test/test.py`, `test/test_engines.py`)

21 cocotb tests run protocol programs against small models of the other device. Five cover the new features: FIFO order and overflow, full-duplex UART, the UART to SPI bridge, I2C clock stretching and 1-Wire presence.

## Random tests (`test/test_random.py`)

`tools/sim.py` is a cycle-accurate Python reference model. The test loads 150 programs of random instructions, with and without engine B, and compares the outputs and open-drain controls on every cycle. It fails if any instruction kind, a wait timeout or a FIFO overflow never occurs. Two further runs of 800 programs each found no mismatch.

## Planted bugs

Six bugs were put into copies of the hardware one at a time (host byte priority, push into a full FIFO, output ownership, serial read length, open-drain combining, link waiting). The tests caught all six.

## Formal proofs (`formal/run.ys`)

Proven by induction with Yosys:

- An engine in a delay stays on the same instruction and counts down by one.
- Engine B stays at address 0 while it has no program.
- Neither FIFO holds more than 4 bytes.

Run with `yosys formal/run.ys`. These cover three properties, not the whole design.

## Limits

The model and the Verilog have the same author, so they could share a wrong idea.

## Timing and area

Not yet measured for this version. Check the GDS workflow reports: clock target 60 MHz.

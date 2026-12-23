## How it works

A small programmable pin engine with 16 instructions. SET drives four output pins and waits a chosen number of cycles. JMP jumps to another instruction.

## How to test

Reset the chip with run low. For each instruction, send the low byte and then the high byte on ui[7:0], pulsing the write strobe (uio[0]) for each byte. Then set run (uio[1]) high and watch uo[3:0].

## External hardware

A logic analyzer or oscilloscope (optional).

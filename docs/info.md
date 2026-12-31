## How it works

Two programmable pin engines that imitate serial protocols. Each holds 32 instructions, loaded after the chip is made, so a new protocol is a new program. Each has exact timing and a 4-byte receive FIFO, and one can pass bytes to the other (`push`, then `pull link`). Open-drain mode supports buses such as I2C and 1-Wire.

## How to test

1. Reset with run (`uio[1]`) low.
2. For each instruction, put the low byte and then the high byte on `ui`, pulsing the write strobe (`uio[0]`) for each. Words 0 to 31 are engine A, words 32 to 63 are engine B (optional).
3. To set the transmit byte, hold `uio[3]` high and pulse the strobe.
4. Choose modes: `uio[6]` for open drain, `uio[7]` for receiving msb first.
5. Set run high. Outputs appear on `uo[3:0]`.
6. To send more bytes, use `pull` in the program. While `uo[4]` is high, put the next byte on `ui` and pulse the strobe with `uio[3]` high.
7. To read received bytes, wait for `uo[5]` high. `uo[6]` shows one bit, least significant first. Pulse the strobe with `uio[3]` low to step to the next bit; after 8 pulses the byte is removed. `uo[7]` means a byte was lost because a FIFO was full.
8. Alternatively, set `uio[2]` high to see the oldest byte on `uo[7:0]` (this replaces the protocol outputs while it is high).

## External hardware

A logic analyzer or oscilloscope. I2C needs pull-up resistors to 3.3 V on `uio[4]` and `uio[5]`.

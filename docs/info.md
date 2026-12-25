## How it works

A small programmable pin engine that imitates serial protocols. It holds 16 instructions, loaded after the chip is made, so a new protocol is a new program.

Instructions: `set`, `pin`, `out`, `in`, `wait`, `jmp` and `loop`. Each one has exact, predictable timing. There is one transmit byte and one received byte. Open-drain mode supports buses such as I2C. An assembler (`tools/asm.py`) and example programs (`programs/`) are included.

## How to test

1. Reset with run (`uio[1]`) low.
2. For each instruction, put the low byte and then the high byte on `ui`, pulsing the write strobe (`uio[0]`) for each.
3. To set the transmit byte, hold `uio[3]` high and pulse the strobe.
4. Choose modes: `uio[6]` for open drain, `uio[7]` for receiving msb first.
5. Set run high. Outputs appear on `uo[3:0]`. Set `uio[2]` high to read the received byte on `uo` (this replaces the protocol outputs while it is high).

## External hardware

A logic analyzer or oscilloscope. I2C needs pull-up resistors to 3.3 V on `uio[4]` and `uio[5]`.

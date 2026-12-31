# Full-duplex UART, engine B: send host bytes on uo[2], 521 cycles per bit.
        pin 2, high          # line idle
again:  pull
        pin 2, low, 255      # start bit: 256 + 256 + 9 = 521
        pin 2, low, 255
        pin 2, low, 8
bit:    out 2, 519
        loop bit, 8
        pin 2, high, 255     # stop bit
        pin 2, high, 255
        pin 2, high, 8
        jmp again

# UART 8N1, 521 cycles per bit: send one byte after another as the host supplies them
        set 1, 520       # idle
again:  pull             # wait for the next byte
        set 0, 520       # start bit
bit:    out 0, 519
        loop bit, 8
        set 1, 520       # stop bit
        jmp again

# Send whatever is in the transmit byte on uo[0], 8N1, 521 cycles per bit
again:  set 1, 520       # idle
        set 0, 520       # start bit
bit:    out 0, 519       # one data bit (the loop adds 1 cycle)
        loop bit, 8
        set 1, 520       # stop bit
        jmp again

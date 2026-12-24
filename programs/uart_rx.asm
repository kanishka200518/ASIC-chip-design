# Receive UART bytes on ui[0], 8N1, 521 cycles per bit
again:  wait 0 high   # line idle
        wait 0 low    # start bit
        set 0, 779    # move to the middle of data bit 0
        in 0, 520
        in 0, 520
        in 0, 520
        in 0, 520
        in 0, 520
        in 0, 520
        in 0, 520
        in 0, 520
        jmp again

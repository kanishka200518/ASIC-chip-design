# Send "K" (0x4B) on uo[0], 8N1, 521 cycles per bit (about 115200 baud at 60 MHz)
again:  set 1, 520    # idle
        set 0, 520    # start bit
        set 1, 520    # data bit 0
        set 1, 520
        set 0, 520
        set 1, 520
        set 0, 520
        set 0, 520
        set 1, 520
        set 0, 520    # data bit 7
        set 1, 520    # stop bit
        jmp again

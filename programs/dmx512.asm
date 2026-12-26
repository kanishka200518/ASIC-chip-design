# DMX512 lighting on uo[0], at 60 MHz: 250 kbaud, 8 data bits, 2 stop bits
# Sends a break, then 4 slots (start code and 3 channels), then repeats.
again:  set 0, 2047           # break: more than 100 us low
        set 0, 2047
        set 0, 2047
        set 1, 719            # mark after break, 12 us
slot:   pull
        set 0, 239            # start bit, 4 us
bit:    out 0, 238            # data bit (the loop adds 1 cycle)
        loop bit, 8
        set 1, 479            # two stop bits
        loop slot, 4, outer
        jmp again

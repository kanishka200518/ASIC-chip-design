# PS/2 keyboard receive: ui[0]=clock, ui[1]=data. The keyboard drives the clock.
# Leave uio[7] low (lsb first). Parity is not checked.
again:  wait 0 high
        wait 0 low            # start bit
        wait 0 high
bit:    wait 0 low            # data is valid while the clock is low
        in 1
        wait 0 high
        loop bit, 8
        wait 0 low            # parity
        wait 0 high
        wait 0 low            # stop
        wait 0 high
        jmp again

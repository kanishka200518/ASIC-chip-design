# UART to SPI bridge, engine A: receive on ui[0]. No host needed once running.
again:  wait 0 high
        wait 0 low
        set 0, 779
        in 0, 520
        in 0, 520
        in 0, 520
        in 0, 520
        in 0, 520
        in 0, 520
        in 0, 520
        in 0
        push
        jmp again

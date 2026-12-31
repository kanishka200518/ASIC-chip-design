# Full-duplex UART, engine A: receive on uio[4] (set uio[6] high), 521 cycles per bit.
# Load with duplex_tx.asm. Uses no outputs, so ui stays free for host bytes.
again:  wait 0 high          # line idle
        wait 0 low, 511      # start bit
        in 0, 266            # spare read: brings us to the middle of data bit 0
        in 0, 520
        in 0, 520
        in 0, 520
        in 0, 520
        in 0, 520
        in 0, 520
        in 0, 520
        in 0
        push                 # byte goes to the receive FIFO
        jmp again

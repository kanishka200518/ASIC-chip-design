# SPI mode 0 send, MSB first: uo[0]=MOSI, uo[1]=SCK, uo[2]=CS (active low)
        set 4, 4         # CS high, clock low
        pin 2, low, 4    # select the device
bit:    out 0, 2, m# SPI mode 0 send, MSB first: uo[0]=MOSI, uo[1]=SCK, uo[2]=CS (active low)
        set 4, 4         # CS high, clock low
        pin 2, low, 4    # select the device
bit:    out 0, 2, msb    # put data on MOSI
        pin 1, high, 3   # device reads on this edge
        pin 1, low
        loop bit, 8
        pin 2, high      # release the device
done:   jmp donesb    # put data on MOSI
        pin 1, high, 3   # device reads on this edge
        pin 1, low
        loop bit, 8
        pin 2, high      # release the device
done:   jmp done

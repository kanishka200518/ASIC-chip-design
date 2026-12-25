# SPI mode 0, MSB first, send and receive: uo[0]=MOSI, uo[1]=SCK, uo[2]=CS, ui[0]=MISO
# Set uio[7] high so the received byte is also MSB first.
        set 4, 4         # CS high, clock low
        pin 2, low, 4    # select the device
bit:    out 0, 2, msb
        pin 1, high      # rising edge
        in 0, 2          # read MISO
        pin 1, low
        loop bit, 8
        pin 2, high      # release the device
done:   jmp done

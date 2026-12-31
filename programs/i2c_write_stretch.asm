# I2C: send one byte and read the ACK, waiting whenever the device holds SCL low.
# Set uio[6] high. Bit 7 of the received byte is 0 if the device answered.
        set 3, 300
        pin 0, low, 255      # START
        pin 1, low, 150
bit:    out 0, 220, msb
        pin 1, high
        wait 1 high, 255     # clock stretching
        pin 1, low, 150
        loop bit, 8
        pin 0, high, 150
        pin 1, high
        wait 1 high, 150
        in 0, 150            # ACK
        pin 1, low, 150
        pin 0, low, 150
        pin 1, high
        wait 1 high, 255
        pin 0, high          # STOP
done:   jmp done

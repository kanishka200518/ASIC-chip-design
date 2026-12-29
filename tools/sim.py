"""Cycle-accurate model of the pin engine, written to match src/project.v.

    m = Model()
    m.step(ui_in, uio_in)            # one rising clock edge
    uo, oe = m.outputs(uio_in)       # pins after that edge
"""


class Model:
    def __init__(self):
        self.mem = [0] * 32
        self.executed = set()        # instruction kinds run so far
        self.reset()

    def reset(self):                 # rst_n low: everything except the memory
        self.waddr = self.low = self.pc = self.wait = self.pins = 0
        self.wr_sync = self.run_sync = self.in_meta = self.in_sync = 0
        self.rx = self.tx = self.tx_buf = self.tx_full = 0
        self.count = [0, 0]          # inner and outer loop counters
        self.od = 3
        self.limit = self.waited = self.timed_out = 0

    @property
    def run(self):
        return self.run_sync >> 1 & 1

    def step(self, ui, uio):
        wr_edge = (self.wr_sync >> 1 & 1) and not self.wr_sync >> 2 & 1
        run, in_sync = self.run, self.in_sync
        load_tx = wr_edge and uio & 8

        # input synchronisers (use the old values above, like hardware)
        self.in_sync = self.in_meta
        self.in_meta = (ui & 0xFC) | (uio >> 4 & 3) if uio & 0x40 else ui
        self.wr_sync = (self.wr_sync << 1 | (uio & 1)) & 7
        self.run_sync = (self.run_sync << 1 | (uio >> 1 & 1)) & 3

        if not run:
            self.pc = self.wait = self.pins = 0
            self.count, self.od = [0, 0], 3
            self.limit = self.waited = self.timed_out = 0
            if load_tx:
                self.tx = ui
            elif wr_edge:
                if not self.waddr & 1:
                    self.low = ui
                else:
                    self.mem[self.waddr >> 1] = ui << 8 | self.low
                self.waddr = (self.waddr + 1) & 63
        else:
            self.waddr = 0
            if self.wait:
                self.wait -= 1
            else:
                self._execute(self.mem[self.pc], in_sync, uio)

        if load_tx:
            self.tx_buf, self.tx_full = ui, 1

    def _next(self, kind, delay=0):
        self.executed.add(kind)
        self.wait = delay
        self.pc = (self.pc + 1) & 31

    def _drive(self, pin, level):
        self.pins = self.pins & ~(1 << pin) | level << pin
        if pin < 2:
            self.od = self.od & ~(1 << pin) | level << pin

    def _execute(self, i, in_sync, uio):
        if not i & 0x8000:                               # SET
            self.pins, self.od = i >> 11 & 15, i >> 11 & 3
            return self._next("set", i & 0x7FF)
        op = i >> 13 & 3
        if op == 1:                                      # WAIT
            if in_sync >> (i & 7) & 1 == i >> 12 & 1:
                self._next("wait", i >> 3 & 0x1FF)
                self.waited = self.timed_out = 0
            elif self.limit and self.waited == self.limit * 64 - 1:
                self._next("expired")
                self.waited, self.timed_out = 0, 1
            else:
                self.waited += 1
        elif op == 2:                                    # IN
            bit = in_sync >> (i & 7) & 1
            if uio & 0x80:
                self.rx = (self.rx << 1 | bit) & 0xFF
            else:
                self.rx = bit << 7 | self.rx >> 1
            self._next("in", i >> 3 & 0x3FF)
        elif op == 3:                                    # OUT
            if i & 0x1000:
                bit, self.tx = self.tx >> 7, (self.tx << 1 | self.tx >> 7) & 0xFF
            else:
                bit, self.tx = self.tx & 1, (self.tx & 1) << 7 | self.tx >> 1
            self._drive(i >> 10 & 3, bit)
            self._next("out", i & 0x3FF)
        elif i & 0x1000:                                 # LOOP
            which = i >> 5 & 1
            self.executed.add("loop")
            if self.count[which] != i >> 8 & 15:
                self.count[which] = (self.count[which] + 1) & 15
                self.pc = i & 31
            else:
                self.count[which] = 0
                self.pc = (self.pc + 1) & 31
        elif i & 0x0800:                                 # PIN
            self._drive(i >> 9 & 3, i >> 8 & 1)
            self._next("pin", i & 0xFF)
        elif i & 0x0400:
            if i & 0x0200:                               # TIMEOUT
                self.limit = i & 0x1FF
                self._next("timeout")
            elif self.tx_full:                           # PULL
                self.tx, self.tx_full = self.tx_buf, 0
                self._next("pull")
        else:                                            # JMP
            if i & 0x0200:
                kind, take = "jpin", in_sync >> (i >> 5 & 7) & 1 == i >> 8 & 1
            elif i & 0x0100:
                kind, take = "jtimeout", self.timed_out
            else:
                kind, take = "jmp", 1
            self.executed.add(kind)
            self.pc = i & 31 if take else (self.pc + 1) & 31

    def outputs(self, uio):
        i = self.mem[self.pc]
        waiting = (self.run and self.wait == 0 and not self.tx_full
                   and i >> 13 == 4 and i >> 9 & 15 == 2)
        uo = self.rx if uio & 4 else int(waiting) << 4 | self.pins
        oe = (~self.od & 3) << 4 if uio & 0x40 and self.run else 0
        return uo, oe

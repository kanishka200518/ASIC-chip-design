"""Cycle-accurate model of the chip, written to match src/project.v.

    m = Model()
    m.step(ui_in, uio_in)            # one rising clock edge
    uo, oe = m.outputs(uio_in)       # pins after that edge
"""


class Engine:
    def __init__(self, executed):
        self.mem = [0] * 32
        self.executed = executed     # instruction kinds run so far
        self.rx = self.tx = 0
        self.stop()

    def reset(self):                 # rst_n low
        self.rx = self.tx = 0
        self.stop()

    def stop(self):                  # run low: rx and tx are kept
        self.pc = self.wait = self.pins = self.claim = 0
        self.count = [0, 0]          # inner and outer loop counters
        self.od = 3
        self.limit = self.waited = self.timed_out = 0

    def stream(self, run):
        """'push', 'host', 'link' or None: what the engine is doing now."""
        i = self.mem[self.pc]
        if not run or self.wait or i >> 9 != 0b1000010:
            return None
        return "push" if i & 0x100 else "link" if i & 0x80 else "host"

    def _next(self, kind, delay=0):
        self.executed.add(kind)
        self.wait = delay
        self.pc = (self.pc + 1) & 31

    def _drive(self, pin, level):
        self.pins = self.pins & ~(1 << pin) | level << pin
        self.claim |= 1 << pin
        if pin < 2:
            self.od = self.od & ~(1 << pin) | level << pin

    def execute(self, in_sync, msb, link, host):
        """link and host are the byte on offer, or None."""
        if self.wait:
            self.wait -= 1
            return
        i = self.mem[self.pc]
        if not i & 0x8000:                               # SET
            self.pins, self.od, self.claim = i >> 11 & 15, i >> 11 & 3, 15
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
            if msb:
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
            elif i & 0x0100:                             # PUSH
                self._next("push")
            elif i & 0x0080:                             # PULL LINK
                if link is not None:
                    self.tx = link
                    self._next("link")
            elif host is not None:                       # PULL
                self.tx = host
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


class Model:
    def __init__(self):
        self.executed = set()
        self.a, self.b = Engine(self.executed), Engine(self.executed)
        self.reset()

    def reset(self):                 # everything except the program memories
        self.waddr = self.low = self.b_en = 0
        self.wr_sync = self.run_sync = self.in_meta = self.in_sync = 0
        self.tx_buf = self.tx_full = self.rd_bit = self.overrun = 0
        self.fifo = [[], []]         # bytes pushed by engine A, engine B
        self.a.reset()
        self.b.reset()

    @property
    def run(self):
        return self.run_sync >> 1 & 1

    @property
    def pc(self):
        return self.a.pc, self.b.pc

    def step(self, ui, uio):
        wr_edge = (self.wr_sync >> 1 & 1) and not self.wr_sync >> 2 & 1
        run, in_sync = self.run, self.in_sync
        run_b = run and self.b_en
        load_tx = wr_edge and uio & 8
        a, b = self.a, self.b
        fa, fb = self.fifo

        # decide everything from the state before the clock edge
        sa, sb = a.stream(run), b.stream(run_b)
        push_a, push_b = sa == "push", sb == "push"
        data_a, data_b = a.rx, b.rx
        head_a = fa[0] if fa else None
        head_b = fb[0] if fb else None
        take_a = sa == "host" and self.tx_full
        take_b = sb == "host" and self.tx_full and not take_a
        step = run and wr_edge and not uio & 8 and bool(fa)
        pop_a = (step and self.rd_bit == 7) or (sb == "link" and bool(fa))
        pop_b = sa == "link" and bool(fb)

        # input synchronisers
        self.in_sync = self.in_meta
        self.in_meta = (ui & 0xFC) | (uio >> 4 & 3) if uio & 0x40 else ui
        self.wr_sync = (self.wr_sync << 1 | (uio & 1)) & 7
        self.run_sync = (self.run_sync << 1 | (uio >> 1 & 1)) & 3

        # program loading
        if run:
            self.waddr = 0
        elif wr_edge and not uio & 8:
            if not self.waddr & 1:
                self.low = ui
            else:
                engine = b if self.waddr & 64 else a
                engine.mem[self.waddr >> 1 & 31] = ui << 8 | self.low
                self.b_en |= self.waddr >> 6
            self.waddr = (self.waddr + 1) & 127

        for engine, on, link, take in ((a, run, head_b, take_a),
                                       (b, run_b, head_a, take_b)):
            if on:
                engine.execute(in_sync, uio & 0x80, link,
                               self.tx_buf if take else None)
            else:
                engine.stop()
                if load_tx:
                    engine.tx = ui

        if load_tx:
            self.tx_buf, self.tx_full = ui, 1
        elif take_a or take_b:
            self.tx_full = 0

        dropped = False
        for fifo, push, data, pop in ((fa, push_a, data_a, pop_a),
                                      (fb, push_b, data_b, pop_b)):
            if pop:
                fifo.pop(0)
            if push:
                if len(fifo) < 4:
                    fifo.append(data)
                    self.executed.add("push")
                else:
                    dropped = True
                    self.executed.add("overrun")
        if pop_a:
            self.rd_bit = 0
        elif step:
            self.rd_bit += 1
        if not run:
            self.overrun = 0
        elif dropped:
            self.overrun = 1

    def outputs(self, uio):
        fa = self.fifo[0]
        want = (self.a.stream(self.run) == "host"
                or self.b.stream(self.run and self.b_en) == "host")
        need = int(want and not self.tx_full)
        pins = self.a.pins & ~self.b.claim | self.b.pins & self.b.claim
        rx_bit = fa[0] >> self.rd_bit & 1 if fa else 0
        uo = (self.overrun << 7 | rx_bit << 6 | bool(fa) << 5 | need << 4 | pins)
        if uio & 4:
            uo = fa[0] if fa else self.a.rx
        od = self.a.od & self.b.od
        oe = (~od & 3) << 4 if uio & 0x40 and self.run else 0
        return uo, oe

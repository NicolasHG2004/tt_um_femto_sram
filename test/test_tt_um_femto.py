import cocotb
from cocotb.clock import Clock
from cocotb.triggers import ClockCycles, FallingEdge, First, RisingEdge

# Programa de prueba para FemtoRV32 con banco de registros en OpenRAM 32x32:
# 1. addi x1, x0, 0x2A          (x1 = 0x2A en regfile_sram[1])
# 2. addi x2, x0, 0x21          (x2 = 0x21 en regfile_sram[2])
# 3. add  x3, x1, x2            (lee rs1/rs2 desde OpenRAM -> x3 = 0x4B = 'K')
# 4. slli x7, x3, 2             (prueba WAIT_ALU_OR_MEM -> x7 = 0x12C)
# 5. lui  x6, 0x12345; addi x6, x6, 0x64B  (x6 = 0x1234564B en regfile_sram[6] / debug_x6)
# 6. lui  x4, 0x00400           (x4 = 0x00400000, base UART)
# 7. sb   x3, 8(x4)             (transmite 'K' [0x4B] por UART)
# 8. li   x5, 0x08; sb x5, 16(x4); sb x0, 16(x4)  (dispara y limpia TX UART)
# 9. loop: j loop
PROGRAM = bytes([
    0x13, 0x00, 0x00, 0x00,  # 0x00: nop
    0x93, 0x00, 0xA0, 0x02,  # 0x04: addi x1, x0, 0x2A
    0x13, 0x01, 0x10, 0x02,  # 0x08: addi x2, x0, 0x21
    0xB3, 0x81, 0x20, 0x00,  # 0x0C: add  x3, x1, x2   (x3 = 0x4B = 'K')
    0x93, 0x93, 0x21, 0x00,  # 0x10: slli x7, x3, 2    (x7 = 0x12C)
    0x37, 0x53, 0x34, 0x12,  # 0x14: lui  x6, 0x12345
    0x13, 0x03, 0xB3, 0x64,  # 0x18: addi x6, x6, 0x64B (x6 = 0x1234564B)
    0x37, 0x02, 0x40, 0x00,  # 0x1C: lui  x4, 0x00400
    0x23, 0x04, 0x32, 0x00,  # 0x20: sb   x3, 8(x4)    (carga 'K' [0x4B] a UART)
    0x93, 0x02, 0x80, 0x00,  # 0x24: li   x5, 0x08
    0x23, 0x08, 0x52, 0x00,  # 0x28: sb   x5, 16(x4)   (tx_wr = 1)
    0x23, 0x08, 0x02, 0x00,  # 0x2C: sb   x0, 16(x4)   (tx_wr = 0)
    0x6F, 0x00, 0x00, 0x00,  # 0x30: j loop
])


class SpiFlash:
    def __init__(self, dut, contents):
        self.dut = dut
        self.contents = contents
        self.reads = []

    def read_byte(self, address):
        if address < len(self.contents):
            return self.contents[address]
        return 0

    async def run(self):
        self.dut.flash_miso.value = 0

        while True:
            await FallingEdge(self.dut.flash_cs_n)
            request = 0

            for _ in range(32):
                await RisingEdge(self.dut.flash_clk)
                request = (request << 1) | int(self.dut.flash_mosi.value)

            command = (request >> 24) & 0xFF
            address = request & 0xFFFFFF
            assert command == 0x03, f"Comando SPI inesperado: 0x{command:02x}"
            self.reads.append((command, address))

            while not int(self.dut.flash_cs_n.value):
                value = self.read_byte(address)
                address += 1

                for bit in range(7, -1, -1):
                    await First(
                        FallingEdge(self.dut.flash_clk),
                        RisingEdge(self.dut.flash_cs_n),
                    )
                    if int(self.dut.flash_cs_n.value):
                        self.dut.flash_miso.value = 0
                        break
                    self.dut.flash_miso.value = (value >> bit) & 1
                else:
                    continue
                break


async def uart_rx_monitor(dut, received_bytes, clks_per_bit=208):
    """Decodifica tramas UART 8N1 en dut.uart_tx (uart.v cuenta 13 ciclos * 16 = 208 ciclos/bit)."""
    while True:
        await FallingEdge(dut.uart_tx)
        await ClockCycles(dut.clk, clks_per_bit // 2)
        if int(dut.uart_tx.value) != 0:
            continue

        byte_val = 0
        for bit_idx in range(8):
            await ClockCycles(dut.clk, clks_per_bit)
            byte_val |= (int(dut.uart_tx.value) & 1) << bit_idx

        await ClockCycles(dut.clk, clks_per_bit)
        received_bytes.append(byte_val)
        char_repr = chr(byte_val) if 32 <= byte_val < 127 else f"\\x{byte_val:02x}"
        dut._log.info(f"[UART RX] Byte recibido en pin uart_tx: 0x{byte_val:02X} ('{char_repr}')")


@cocotb.test()
async def test_openram_regfile_and_uart(dut):
    """Prueba sencilla (compatible con RTL y gate-level netlist): ejecuta desde SPI Flash y valida 'K' por UART."""
    dut.rst_n.value = 0
    dut.uart_rx.value = 1
    dut.ram_miso.value = 0
    dut.flash_miso.value = 0

    clock = Clock(dut.clk, 37038, unit="ps")  # ~27 MHz
    cocotb.start_soon(clock.start())

    flash = SpiFlash(dut, PROGRAM)
    cocotb.start_soon(flash.run())

    uart_bytes = []
    cocotb.start_soon(uart_rx_monitor(dut, uart_bytes))

    await ClockCycles(dut.clk, 8)
    dut.rst_n.value = 1

    for _ in range(30000):
        await RisingEdge(dut.clk)
        if len(uart_bytes) >= 1:
            break
    else:
        raise AssertionError(f"Timeout esperando UART; bytes recibidos={uart_bytes}")

    assert flash.reads, "El controlador no inició ninguna lectura SPI"
    assert uart_bytes[0] == 0x4B, (
        f"Se esperaba 'K' (0x4B) por UART, se recibió: {uart_bytes}"
    )
    dut._log.info("Prueba OpenRAM + UART completada con éxito (0x4B = 'K').")

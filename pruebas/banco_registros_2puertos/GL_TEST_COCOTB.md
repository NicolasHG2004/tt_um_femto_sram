# Documentación: Simulación Gate-Level (`GL_TEST`) con Cocotb

## 1. Objetivo
Validar el comportamiento funcional del procesador **FemtoRV32** (con banco de registros en macro OpenRAM `sky130_sram_32x32`) **después de síntesis y Place & Route (PnR)**, simulando el netlist de puertas lógicas generado por OpenLane/LibreLane en GitHub Actions mediante **Cocotb** e **Icarus Verilog**.

---

## 2. Adaptaciones necesarias para `GL_TEST`

En simulación RTL es común inspeccionar señales internas de la CPU (como `PC`, `instr` o `regfile_sram.mem`). Sin embargo, en el netlist post-layout (`tt_um_femto.pnl.v`) la jerarquía interna cambia por optimizaciones de síntesis, inserción de buffers de reloj (CTS) y celdas de relleno. Para que la prueba funcione tanto en RTL como en *gate-level*:

1. **Wrapper `test/tt_um_femto_cocotb.v`**:
   - Se eliminaron todas las conexiones a señales internas jerárquicas (`debug_x6`, `debug_pc`, `debug_flash_rdata`, `debug_flash_raw`, `debug_instr`), dejando únicamente los pines externos del módulo `tt_um_femto`.
   - Se habilitó el bloque condicional `` `ifdef GL_TEST `` para conectar los pines de alimentación `.VPWR(VPWR)` y `.VGND(VGND)` del netlist físico.
   - Como en el netlist post-PnR `VPWR` y `VGND` están declarados como puertos `inout`, Icarus Verilog requiere señales tipo `wire` (`wire VPWR = 1'b1; wire VGND = 1'b0;`) en lugar de literales constantes (`1'b1` / `1'b0`).

2. **Testbench `test/test_tt_um_femto.py`**:
   - Se eliminaron las lecturas directas a la memoria interna (`read_sram32`) y a `debug_pc`/`debug_x6`.
   - El test `test_openram_regfile_and_uart` carga un programa RV32I en el modelo conductual de memoria Flash SPI (`SpiFlash`), espera la ejecución del procesador y valida la salida serial por el pin `uart_tx` (`uo_out[7]`) mediante un receptor UART 8N1.
   - La recepción correcta del carácter `'K'` (`0x4B`, resultado de `0x2A + 0x21`) confirma de extremo a extremo que el *fetch* por SPI Flash, la decodificación, las lecturas/escrituras en la SRAM OpenRAM, la ALU y el periférico UART operan correctamente en el netlist físico.

---

## 3. Obtención del netlist post-PnR desde GitHub Actions

1. En el repositorio `tt_um_femto_sram`, abrir la pestaña **Actions** y entrar al *run* del flujo **`gds`**.
2. Al final de la página, en la sección **Artifacts**, descargar el archivo `GDS_logs.zip`.
3. Descomprimir el artefacto y copiar el netlist final (etapa `52-openroad-fillinsertion`) hacia la carpeta `test/` como `gate_level_netlist.v`:

```bash
mkdir -p /tmp/gds_art
unzip ~/Descargas/GDS_logs.zip -d /tmp/gds_art
cp /tmp/gds_art/runs/wokwi/52-openroad-fillinsertion/tt_um_femto.pnl.v \
   /home/nicolas/Escritorio/nuevaVersion/tt_um_femto_sram/test/gate_level_netlist.v
```

---

## 4. Configuración del entorno y ejecución

En caso de no tener `cocotb` instalado globalmente en el `PATH`, se crea un entorno virtual temporal en `/tmp/cocotb_venv` y se ejecuta `make` en modo *gate-level* (`GATES=yes`) indicando `PDK_ROOT` para resolver las primitivas de `sky130_fd_sc_hd`:

```bash
cd /home/nicolas/Escritorio/nuevaVersion/tt_um_femto_sram/test

# 1. Preparar entorno virtual con cocotb (solo la primera vez)
python3 -m venv /tmp/cocotb_venv
source /tmp/cocotb_venv/bin/activate
pip install cocotb pytest

# 2. Ejecutar simulación gate-level con Icarus Verilog + Cocotb
PDK_ROOT=/home/nicolas/.volare make -B GATES=yes \
  TOPLEVEL=tt_um_femto_cocotb \
  COCOTB_TEST_MODULES=test_tt_um_femto \
  VERILOG_SOURCES="/home/nicolas/.volare/sky130A/libs.ref/sky130_fd_sc_hd/verilog/primitives.v /home/nicolas/.volare/sky130A/libs.ref/sky130_fd_sc_hd/verilog/sky130_fd_sc_hd.v /tmp/gds_art/src/macros/sky130_sram_32x32.v $PWD/gate_level_netlist.v $PWD/tt_um_femto_cocotb.v"
```

### Notas sobre los parámetros usados
- `GATES=yes`: activa las macros `-DGL_TEST -DFUNCTIONAL -DUSE_POWER_PINS -DSIM -DUNIT_DELAY=#1`.
- `PDK_ROOT=/home/nicolas/.volare`: apunta al PDK `sky130A` donde residen `primitives.v` y `sky130_fd_sc_hd.v`.
- `TOPLEVEL=tt_um_femto_cocotb` y `COCOTB_TEST_MODULES=test_tt_um_femto`: reemplazan la plantilla por defecto (`tb.v` / `tt_um_example`).
- `sky130_sram_32x32.v`: provee el modelo conductual de la macro OpenRAM instanciada como caja negra en el netlist.

---

## 5. Resultados observados

La simulación compiló y ejecutó sin errores:
- Lecturas y escrituras verificadas en `tt_um_femto_cocotb.dut.femto0.CPU.regfile_sram`.
- Recepción UART confirmada:
  `154855.88ns INFO cocotb.tt_um_femto_cocotb [UART RX] Byte recibido en pin uart_tx: 0x4B ('K')`
- Resumen final de Cocotb:
  `TESTS=1 PASS=1 FAIL=0 SKIP=0` (tiempo simulado: `154,892.92 ns`, tiempo real: `1.27 s`).

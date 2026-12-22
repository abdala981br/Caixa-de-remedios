import time
import struct
import bluetooth
from machine import Pin, RTC, Timer, time_pulse_us

# pinos
led = Pin(4, Pin.OUT)
led.value(0)

TRIG = Pin(5, Pin.OUT)
ECHO = Pin(18, Pin.IN)  # com divisor de tensao pra nao queimar o esp

MOTOR_PINS = [
    Pin(14, Pin.OUT),
    Pin(27, Pin.OUT),
    Pin(26, Pin.OUT),
    Pin(25, Pin.OUT),
]

SEQ_MOTOR = [
    [1, 0, 0, 0],
    [0, 1, 0, 0],
    [0, 0, 1, 0],
    [0, 0, 0, 1],
]

TOTAL_PASSOS = 642
PASSOS_RAMPA = 200
DELAY_INICIAL = 0.006
DELAY_FINAL = 0.002

# variaveis do sistema
rtc = RTC()
caixa_aberta = False
alarme_tocando = False
alarmes = []  # ex: ["08:00", "20:30"]

alarme_ignorado_minuto = None
aviso_enviado_minuto = None

timer_led = Timer(0)
led_piscando = False

# config do bluetooth (uart)
_UART_UUID = bluetooth.UUID("6E400001-B5A3-F393-E0A9-E50E24DCCA9E")
_UART_TX = (
    bluetooth.UUID("6E400003-B5A3-F393-E0A9-E50E24DCCA9E"),
    bluetooth.FLAG_NOTIFY,
)
_UART_RX = (
    bluetooth.UUID("6E400002-B5A3-F393-E0A9-E50E24DCCA9E"),
    bluetooth.FLAG_WRITE | bluetooth.FLAG_WRITE_NO_RESPONSE,
)
_UART_SERVICE = (_UART_UUID, (_UART_TX, _UART_RX))


class BluetoothESP32:
    def __init__(self, nome="Caixa-ESP32"):
        self._ble = bluetooth.BLE()
        self._ble.active(True)
        self._ble.irq(self._irq)
        ((self._handle_tx, self._handle_rx),) = self._ble.gatts_register_services((_UART_SERVICE,))
        self._connections = set()
        self._callback_rx = None
        self._nome = nome
        self._anunciar()

    def _irq(self, event, data):
        if event == 1:  # conectou
            conn_handle, _, _ = data
            self._connections.add(conn_handle)
            print("[BLE] Smartphone conectado.")
        elif event == 2:  # desconectou, volta a anunciar
            conn_handle, _, _ = data
            self._connections.discard(conn_handle)
            print("[BLE] Smartphone desconectado. Reanunciando...")
            self._anunciar()
        elif event == 3:  # chegou msg do celular
            conn_handle, value_handle = data
            if value_handle == self._handle_rx and self._callback_rx:
                raw_data = self._ble.gatts_read(value_handle)
                try:
                    msg = raw_data.decode("utf-8").strip()
                    self._callback_rx(msg)
                except Exception as e:
                    print("[BLE] Erro ao decodificar comando:", e)

    def _anunciar(self, interval_us=500000):
        nome_bytes = self._nome.encode("utf-8")
        payload = bytearray(b"\x02\x01\x06")
        payload += struct.pack("BB", len(nome_bytes) + 1, 0x09) + nome_bytes
        self._ble.gap_advertise(interval_us, adv_data=payload)
        print("[BLE] Anunciando como:", self._nome)

    def ao_receber(self, callback):
        self._callback_rx = callback

    def enviar(self, texto):
        msg = (texto + "\n").encode("utf-8")
        for conn_handle in self._connections:
            try:
                self._ble.gatts_notify(conn_handle, self._handle_tx, msg)
            except Exception as e:
                print("[BLE] Erro ao notificar:", e)


ble = BluetoothESP32("Caixa-ESP32")


def notificar_tudo(mensagem):
    print(f"[SISTEMA] {mensagem}")
    ble.enviar(mensagem)


# funcoes do led
def _alternar_led(t):
    led.value(not led.value())


def iniciar_pisca_led(periodo_ms=500):
    global led_piscando
    timer_led.deinit()
    timer_led.init(period=periodo_ms, mode=Timer.PERIODIC, callback=_alternar_led)
    led_piscando = True


def parar_pisca_led(estado_final=0):
    global led_piscando
    timer_led.deinit()
    led.value(estado_final)
    led_piscando = False


# motor
def desligar_bobinas():
    for pin in MOTOR_PINS:
        pin.value(0)


def mover_motor(abrir=True):
    direcao = 1 if abrir else -1  # se rodar ao contrario é só inverter aqui
    idx = 0

    for passo in range(TOTAL_PASSOS):
        # começa mais devagar pra nao dar tranco
        if passo < PASSOS_RAMPA:
            delay = DELAY_INICIAL - (DELAY_INICIAL - DELAY_FINAL) * (passo / PASSOS_RAMPA)
        else:
            delay = DELAY_FINAL

        bobinas = SEQ_MOTOR[idx]
        for i in range(4):
            MOTOR_PINS[i].value(bobinas[i])

        idx = (idx + direcao) % 4
        time.sleep(delay)

    desligar_bobinas()


def abrir_caixa(origem="Sistema"):
    global caixa_aberta, alarme_tocando
    if caixa_aberta:
        return
    notificar_tudo(f"Abrindo caixa ({origem})...")
    parar_pisca_led(1)
    alarme_tocando = False
    mover_motor(abrir=True)
    caixa_aberta = True
    notificar_tudo("Caixa ABERTA.")


def fechar_caixa(origem="Sistema"):
    global caixa_aberta
    if not caixa_aberta:
        return
    notificar_tudo(f"Fechando caixa ({origem})...")
    mover_motor(abrir=False)
    caixa_aberta = False
    parar_pisca_led(0)
    notificar_tudo("Caixa FECHADA.")


# sensor de distancia
def medir_distancia_cm():
    TRIG.value(0)
    time.sleep_us(2)
    TRIG.value(1)
    time.sleep_us(10)
    TRIG.value(0)

    duracao = time_pulse_us(ECHO, 1, 30000)
    if duracao < 0:
        return -1  # deu ruim na leitura

    return (duracao * 0.0343) / 2


def aguardar_afastamento_mao():
    # espera tirar a mao pra nao fechar/abrir duas vezes sem querer
    while True:
        d = medir_distancia_cm()
        if d > 20 or d == -1:
            break
        time.sleep(0.1)


def verificar_presenca_intencional_5s():
    # tem q segurar a mao perto por 5s, tolera ate 3 falhas seguidas do sensor
    inicio = time.ticks_ms()
    falhas_consecutivas = 0
    iniciar_pisca_led(150)

    while time.ticks_diff(time.ticks_ms(), inicio) < 5000:
        d = medir_distancia_cm()
        if 0 < d < 15:
            falhas_consecutivas = 0
        else:
            falhas_consecutivas += 1
            if falhas_consecutivas >= 4:
                parar_pisca_led(0)
                return False
        time.sleep(0.1)

    parar_pisca_led(0)
    return True


# comandos q chegam pelo app
def interpretar_comando(comando):
    global alarmes, alarme_tocando, alarme_ignorado_minuto
    cmd = comando.upper().strip()
    print(f"[CMD BLE] Recebido: {cmd}")

    if cmd == "ABRIR":
        if alarme_tocando:
            dt = rtc.datetime()
            alarme_ignorado_minuto = f"{dt[4]:02d}:{dt[5]:02d}"
        abrir_caixa("BLE")

    elif cmd == "FECHAR":
        fechar_caixa("BLE")

    elif cmd == "LISTAR":
        if not alarmes:
            notificar_tudo("Nenhum alarme cadastrado.")
        else:
            notificar_tudo("Alarmes: " + ", ".join(alarmes))

    elif cmd.startswith("HORA "):
        # ex: HORA 14:30
        try:
            parte_hora = cmd.split(" ")[1]
            hh, mm = [int(x) for x in parte_hora.split(":")]
            if 0 <= hh <= 23 and 0 <= mm <= 59:
                rtc.datetime((2026, 1, 1, 0, hh, mm, 0, 0))
                notificar_tudo(f"Relogio sincronizado para {hh:02d}:{mm:02d}")
            else:
                notificar_tudo("Erro: hora invalida.")
        except Exception:
            notificar_tudo("Use o formato: HORA HH:MM")

    elif cmd.startswith("ALARME "):
        # ex: ALARME 08:00
        try:
            parte_hora = cmd.split(" ")[1]
            hh, mm = [int(x) for x in parte_hora.split(":")]
            if 0 <= hh <= 23 and 0 <= mm <= 59:
                novo = f"{hh:02d}:{mm:02d}"
                if novo not in alarmes:
                    alarmes.append(novo)
                    alarmes.sort()
                notificar_tudo(f"Alarme adicionado: {novo}")
            else:
                notificar_tudo("Erro: horario de alarme invalido.")
        except Exception:
            notificar_tudo("Use o formato: ALARME HH:MM")

    elif cmd.startswith("REMOVER "):
        parte_hora = cmd.split(" ")[1]
        if parte_hora in alarmes:
            alarmes.remove(parte_hora)
            notificar_tudo(f"Alarme removido: {parte_hora}")
        else:
            notificar_tudo(f"Alarme {parte_hora} nao encontrado.")

    else:
        notificar_tudo("Comando invalido. Use: ABRIR, FECHAR, LISTAR, HORA HH:MM, ALARME HH:MM")


ble.ao_receber(interpretar_comando)


def proximo_minuto_str(hh, mm):
    mm += 1
    if mm >= 60:
        mm = 0
        hh = (hh + 1) % 24
    return f"{hh:02d}:{mm:02d}"


# loop principal
def main():
    global alarme_tocando, alarme_ignorado_minuto, aviso_enviado_minuto
    notificar_tudo("Caixa-ESP32 iniciada e pronta!")

    while True:
        dt = rtc.datetime()
        hh, mm, ss = dt[4], dt[5], dt[6]
        hora_atual = f"{hh:02d}:{mm:02d}"

        # avisa 30s antes do alarme tocar
        if 30 <= ss <= 35:
            prox = proximo_minuto_str(hh, mm)
            if prox in alarmes and aviso_enviado_minuto != prox:
                notificar_tudo("AVISO: O alarme vai tocar em 30 segundos!")
                aviso_enviado_minuto = prox

        # dispara o alarme na hora certa
        if hora_atual in alarmes and alarme_ignorado_minuto != hora_atual:
            if not alarme_tocando and not caixa_aberta:
                alarme_tocando = True
                notificar_tudo(f"ALARME DISPARADO: {hora_atual}!")
                iniciar_pisca_led(400)

        # checa o sensor
        dist = medir_distancia_cm()
        if 0 < dist < 15:
            if alarme_tocando:
                alarme_ignorado_minuto = hora_atual
                abrir_caixa("Sensor - Alarme")
                aguardar_afastamento_mao()
            elif caixa_aberta:
                fechar_caixa("Sensor")
                aguardar_afastamento_mao()
            else:
                if verificar_presenca_intencional_5s():
                    abrir_caixa("Sensor - 5s")
                    aguardar_afastamento_mao()

        time.sleep(0.15)


if __name__ == "__main__":
    main()

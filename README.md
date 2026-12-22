# Caixa de Remédios Inteligente com ESP32

Protótipo de um dispensador de remédios automatizado feito com **ESP32** e **MicroPython**. O sistema avisa a hora do remédio, abre e fecha uma tampa deslizante de forma automática (via sensor de proximidade ou pelo celular) e permite configurar tudo via **Bluetooth Low Energy (BLE)**.

Projeto desenvolvido para a disciplina na **UNESP – Rio Claro** por:
- Cauan Gabriel de Souza
- Hannah Caroline Cavalcanti Santos Andrade
- Lucas Abdala Martins

---

## Como funciona

- **Alarmes com aviso prévio:** usando o relógio interno (`RTC`) do ESP32, a caixa manda um aviso no celular 30 segundos antes de o alarme tocar.
- **Sinalização visual:** na hora do remédio, um LED começa a piscar avisando que está na hora de tomar.
- **Abertura sem toque (touchless):**
  - **Com o alarme tocando:** basta aproximar a mão (< 15 cm) para a tampa abrir na hora.
  - **Fora do horário do alarme:** para evitar aberturas acidentais, é preciso segurar a mão perto do sensor por **5 segundos contínuos** (com o LED piscando rápido). O código tolera até 3 leituras falhas seguidas do sensor antes de cancelar.
  - **Fechamento:** com a caixa aberta, passar a mão novamente fecha a tampa. O sistema espera a mão sair (> 20 cm) antes de aceitar outro comando, evitando duplo acionamento.
- **Controle pelo celular (BLE):** dá para sincronizar o horário, criar/listar alarmes e abrir ou fechar a tampa direto por um app de terminal Bluetooth.
- **Mecânica suave:** a tampa deslizante usa um sistema de **cremalheira e pinhão** acionado por motor de passo com rampa de aceleração nos primeiros 200 passos (evita solavancos na engrenagem).

---

## Hardware e Pinagem

| Componente | Pino no ESP32 | Observação |
| :--- | :--- | :--- |
| **LED indicador** | `GPIO 4` | Ligado com resistor em série |
| **Motor de passo 28BYJ-48** (driver SBT0811) | `IN1`: `14`<br>`IN2`: `27`<br>`IN3`: `26`<br>`IN4`: `25` | Alimentado em 5V pela placa de expansão |
| **Sensor ultrassônico HC-SR04** | `TRIG`: `D5` (`GPIO 5`)<br>`ECHO`: `D18` (`GPIO 18`) | **Atenção:** usar divisor de tensão no `ECHO` (5V → 3.3V) |

- **Estrutura:** caixa paramétrica impressa em 3D com tampa deslizante em trilho de 165 mm, acoplada a um conjunto pinhão/cremalheira e suporte para o motor 28BYJ-48.

---

## Como usar

1. Grave o firmware do **MicroPython** no ESP32.
2. Envie o arquivo `main.py` para a placa (via Thonny, ampy ou rshell).
3. Conecte-se pelo celular usando um aplicativo de terminal BLE (como **nRF Connect** ou **Serial Bluetooth Terminal**):
   - Nome do dispositivo: **`Caixa-ESP32`**
   - Serviço UART (Nordic): `6E400001-B5A3-F393-E0A9-E50E24DCCA9E`
     - `TX` (Notify): `6E400003-B5A3-F393-E0A9-E50E24DCCA9E`
     - `RX` (Write): `6E400002-B5A3-F393-E0A9-E50E24DCCA9E`

---

## Comandos via Bluetooth

Envie os comandos em texto plano pelo app:

| Comando | O que faz | Exemplo |
| :--- | :--- | :--- |
| `ABRIR` | Abre a tampa da caixa (e silencia o alarme se estiver tocando) | `ABRIR` |
| `FECHAR` | Fecha a tampa da caixa | `FECHAR` |
| `HORA HH:MM` | Sincroniza o relógio interno do ESP32 | `HORA 14:30` |
| `ALARME HH:MM` | Adiciona um novo horário de alarme | `ALARME 08:00` |
| `REMOVER HH:MM` | Remove um alarme cadastrado | `REMOVER 08:00` |
| `LISTAR` | Mostra todos os alarmes configurados | `LISTAR` |

---

## Ajustes rápidos no código

- **Motor girando ao contrário:** na função `mover_motor()`, inverta a lógica de `direcao = 1 if abrir else -1`.
- **Curso da tampa:** ajuste a constante `TOTAL_PASSOS` (padrão: `642`) conforme o tamanho do seu pinhão/cremalheira.
- **Suavidade da partida:** altere `PASSOS_RAMPA`, `DELAY_INICIAL` e `DELAY_FINAL` se precisar de mais ou menos torque na saída.

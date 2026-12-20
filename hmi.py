# Proyecto Teoría de Control
# Pablo Lopez y Yosselyn Ixpancoc

import sys
import time
from collections import deque

import serial
import serial.tools.list_ports
from PyQt5 import QtCore, QtWidgets
import pyqtgraph as pg

BAUDIOS = 115200
PUNTOS_EN_PANTALLA = 600
NOMBRES_MODO = {0: "APAGADO", 1: "ENCENDIDO", 2: "CALIBRANDO", 3: "SIN CALIBRAR"}


class VentanaControl(QtWidgets.QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Proyectooo - Pablo Lopez y Yosselyn Ixpancoc")
        self.puerto_serial = None
        self.bytes_recibidos = b""
        self.modo = 0
        self.fuente_sp = 0
        self.tiempo_inicial = time.time()
        self.tiempos = deque(maxlen=PUNTOS_EN_PANTALLA)
        self.datos_sp = deque(maxlen=PUNTOS_EN_PANTALLA)
        self.datos_pv = deque(maxlen=PUNTOS_EN_PANTALLA)

        self.construir_interfaz()

        self.temporizador = QtCore.QTimer(self)
        self.temporizador.timeout.connect(self.leer_puerto)
        self.temporizador.start(20)

    def construir_interfaz(self):
        disposicion_principal = QtWidgets.QHBoxLayout(self)

        panel_izquierdo = QtWidgets.QVBoxLayout()
        disposicion_principal.addLayout(panel_izquierdo, 0)

        self.lista_puertos = QtWidgets.QComboBox()
        boton_refrescar = QtWidgets.QPushButton("Refrescar")
        boton_refrescar.clicked.connect(self.actualizar_puertos)
        self.boton_conectar = QtWidgets.QPushButton("Conectar")
        self.boton_conectar.clicked.connect(self.conectar_o_desconectar)
        panel_izquierdo.addWidget(QtWidgets.QLabel("Puerto"))
        panel_izquierdo.addWidget(self.lista_puertos)
        panel_izquierdo.addWidget(boton_refrescar)
        panel_izquierdo.addWidget(self.boton_conectar)

        formulario = QtWidgets.QFormLayout()
        self.campo_sp = self.crear_campo(0, 180, 1, "s")
        self.campo_kp = self.crear_campo(0, 1000, 3, "p")
        self.campo_ki = self.crear_campo(0, 1000, 3, "i")
        self.campo_kd = self.crear_campo(0, 1000, 3, "d")
        self.campo_mv_max = self.crear_campo(0, 100, 0, "m")
        formulario.addRow("Setpoint (°)", self.campo_sp)
        formulario.addRow("Kp", self.campo_kp)
        formulario.addRow("Ki", self.campo_ki)
        formulario.addRow("Kd", self.campo_kd)
        formulario.addRow("PWM máximo (%)", self.campo_mv_max)
        panel_izquierdo.addLayout(formulario)

        self.boton_fuente = QtWidgets.QPushButton("Setpoint: HMI")
        self.boton_fuente.clicked.connect(self.cambiar_fuente)
        panel_izquierdo.addWidget(self.boton_fuente)

        self.boton_encendido = QtWidgets.QPushButton("ENCENDER")
        self.boton_encendido.clicked.connect(self.encender_o_apagar)
        panel_izquierdo.addWidget(self.boton_encendido)

        panel_izquierdo.addWidget(QtWidgets.QLabel("Calibración"))
        self.boton_calibrar = QtWidgets.QPushButton("Entrar/salir de calibración")
        self.boton_calibrar.clicked.connect(lambda: self.enviar("cal"))
        self.boton_guardar_0 = QtWidgets.QPushButton("Guardar 0°")
        self.boton_guardar_0.clicked.connect(lambda: self.enviar("c0"))
        self.boton_guardar_180 = QtWidgets.QPushButton("Guardar 180°")
        self.boton_guardar_180.clicked.connect(lambda: self.enviar("c180"))
        panel_izquierdo.addWidget(self.boton_calibrar)
        panel_izquierdo.addWidget(self.boton_guardar_0)
        panel_izquierdo.addWidget(self.boton_guardar_180)
        self.etiqueta_calibracion = QtWidgets.QLabel("calibración: -")
        self.etiqueta_lectura = QtWidgets.QLabel("lectura: -")
        panel_izquierdo.addWidget(self.etiqueta_calibracion)
        panel_izquierdo.addWidget(self.etiqueta_lectura)

        self.etiqueta_modo = QtWidgets.QLabel("Desconectado")
        panel_izquierdo.addWidget(self.etiqueta_modo)
        panel_izquierdo.addStretch(1)

        self.grafica = pg.PlotWidget()
        self.grafica.setBackground("w")
        self.grafica.showGrid(x=True, y=True)
        self.grafica.addLegend()
        self.grafica.setLabel("bottom", "Tiempo (s)")
        self.grafica.setLabel("left", "Ángulo (°)")
        self.grafica.setYRange(0, 190)
        self.curva_sp = self.grafica.plot(
            pen=pg.mkPen("g", width=2, style=QtCore.Qt.DashLine), name="Setpoint (°)")
        self.curva_pv = self.grafica.plot(pen=pg.mkPen("b", width=2), name="Ángulo (°)")
        disposicion_principal.addWidget(self.grafica, 1)

        self.actualizar_puertos()
        self.habilitar_controles(False)

    def crear_campo(self, minimo, maximo, decimales, comando):
        campo = QtWidgets.QDoubleSpinBox()
        campo.setRange(minimo, maximo)
        campo.setDecimals(decimales)
        campo.setKeyboardTracking(False)
        campo.editingFinished.connect(
            lambda c=campo, letra=comando: self.enviar(f"{letra}{c.value():g}"))
        return campo

    def habilitar_controles(self, habilitar):
        controles = (self.campo_sp, self.campo_kp, self.campo_ki,
                     self.campo_kd, self.campo_mv_max, self.boton_fuente, self.boton_encendido,
                     self.boton_calibrar, self.boton_guardar_0, self.boton_guardar_180)
        for control in controles:
            control.setEnabled(habilitar)

    def actualizar_puertos(self):
        self.lista_puertos.clear()
        for puerto in serial.tools.list_ports.comports():
            self.lista_puertos.addItem(puerto.device)

    def conectar_o_desconectar(self):
        if self.puerto_serial:
            self.puerto_serial.close()
            self.puerto_serial = None
            self.boton_conectar.setText("Conectar")
            self.etiqueta_modo.setText("Desconectado")
            self.habilitar_controles(False)
            return
        try:
            self.puerto_serial = serial.Serial(
                self.lista_puertos.currentText(), BAUDIOS, timeout=0)
        except serial.SerialException as error:
            QtWidgets.QMessageBox.warning(self, "Serial", str(error))
            return
        self.bytes_recibidos = b""
        self.tiempo_inicial = time.time()
        for serie in (self.tiempos, self.datos_sp, self.datos_pv):
            serie.clear()
        self.boton_conectar.setText("Desconectar")
        self.habilitar_controles(True)
        self.enviar("?")

    def enviar(self, texto):
        if self.puerto_serial:
            self.puerto_serial.write((texto + "\n").encode())

    def cambiar_fuente(self):
        self.enviar("hmi" if self.fuente_sp == 1 else "pot")

    def encender_o_apagar(self):
        self.enviar("off" if self.modo == 1 else "on")

    def leer_puerto(self):
        if not self.puerto_serial:
            return
        try:
            self.bytes_recibidos += self.puerto_serial.read(4096)
        except serial.SerialException:
            self.conectar_o_desconectar()
            return
        *lineas, self.bytes_recibidos = self.bytes_recibidos.split(b"\n")
        for linea in lineas:
            self.interpretar_linea(linea.decode(errors="ignore").strip())
        if lineas:
            self.redibujar()

    def interpretar_linea(self, linea):
        campos = linea.split(",")
        try:
            if campos[0] == "D" and len(campos) == 4:
                self.tiempos.append(time.time() - self.tiempo_inicial)
                self.datos_sp.append(float(campos[1]))
                if self.fuente_sp == 1:
                    self.campo_sp.blockSignals(True)
                    self.campo_sp.setValue(float(campos[1]))
                    self.campo_sp.blockSignals(False)
                self.datos_pv.append(float(campos[2]))
            elif campos[0] == "C" and len(campos) == 3:
                self.etiqueta_lectura.setText(f"lectura: {campos[1]}   ángulo: {campos[2]}°")
            elif campos[0] == "S" and len(campos) == 10:
                self.aplicar_estado(campos)
        except ValueError:
            pass

    def aplicar_estado(self, campos):
        valores = ((self.campo_kp, campos[1]), (self.campo_ki, campos[2]),
                   (self.campo_kd, campos[3]), (self.campo_sp, campos[4]),
                   (self.campo_mv_max, campos[8]))
        for campo, valor in valores:
            if not campo.hasFocus():
                campo.blockSignals(True)
                campo.setValue(float(valor))
                campo.blockSignals(False)
        self.etiqueta_calibracion.setText(f"0°={campos[5]}   180°={campos[6]}")
        self.modo = int(campos[7])
        self.fuente_sp = int(campos[9])
        self.etiqueta_modo.setText(f"Modo: {NOMBRES_MODO.get(self.modo, '?')}")
        self.boton_fuente.setText("Setpoint: POTENCIÓMETRO" if self.fuente_sp == 1 else "Setpoint: HMI")
        self.campo_sp.setEnabled(self.fuente_sp == 0)
        self.boton_encendido.setText("APAGAR" if self.modo == 1 else "ENCENDER")
        self.boton_encendido.setEnabled(self.modo in (0, 1))
        self.boton_guardar_0.setEnabled(self.modo == 2)
        self.boton_guardar_180.setEnabled(self.modo == 2)

    def redibujar(self):
        tiempos = list(self.tiempos)
        self.curva_sp.setData(tiempos, list(self.datos_sp))
        self.curva_pv.setData(tiempos, list(self.datos_pv))


if __name__ == "__main__":
    aplicacion = QtWidgets.QApplication(sys.argv)
    ventana = VentanaControl()
    ventana.resize(1000, 560)
    ventana.show()
    sys.exit(aplicacion.exec_())
"""Menu permanente con la API de navegacion usada por los modulos del MVP."""

import tkinter as tk
import customtkinter as ctk

from .tema import (
    ANCHO_MENU, BORDE, CONTRASTE, ENCABEZADO, FONDO, FUENTE, MENU,
    NAVEGACION_ACTIVA, PANEL, SECUNDARIO, SUPERFICIE, TEXTO,
)

OPCIONES = {
    "INFOBRAS": ("\u25a6", "Consulta de obras y documentos de INFOBRAS"),
    "SEACE": ("\u25c7", "Procedimientos y documentos de contrataci\u00f3n"),
    "Guardados": ("\u2261", "Consultas y descargas disponibles en este equipo"),
    "Procesar PDFs": ("\u25a4", "Biblioteca documental, hallazgos y datos guardados"),
    "Estimador": ("\u2211", "Costos directos preliminares y evidencia de las partidas"),
}


class NavegacionLateral(ctk.CTkFrame):
    """Crea una pagina por opcion y solo cambia su visibilidad, sin recargarla.

    add/tab/set/get conservan las llamadas del anterior CTkTabview. Los
    cuadernos internos del Estimador y de los dialogos siguen independientes.
    """

    def __init__(self, master, **kwargs):
        super().__init__(master, fg_color=FONDO, corner_radius=0, **kwargs)
        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(0, weight=1)
        self._paginas = {}
        self.botones = {}
        self._indicadores = {}
        self._actual = ""
        self.menu = ctk.CTkFrame(self, width=ANCHO_MENU, fg_color=MENU, corner_radius=0)
        self.menu.grid(row=0, column=0, sticky="nsew")
        self.menu.grid_propagate(False)
        self.menu.grid_columnconfigure(1, weight=1)
        self.menu.grid_rowconfigure(7, weight=1)
        ctk.CTkLabel(self.menu, text="ESPACIO DE TRABAJO", text_color=CONTRASTE,
                     font=ctk.CTkFont(family=FUENTE, size=11, weight="bold"), anchor="w").grid(
                         row=0, column=0, columnspan=2, sticky="ew", padx=18, pady=(24, 18))
        ctk.CTkLabel(self.menu, text="CENITEG\nReferencias civiles", text_color=SUPERFICIE,
                     font=ctk.CTkFont(family=FUENTE, size=12), justify="left", anchor="w").grid(
                         row=8, column=0, columnspan=2, sticky="ew", padx=18, pady=20)
        self.area = ctk.CTkFrame(self, fg_color=FONDO, corner_radius=0)
        self.area.grid(row=0, column=1, sticky="nsew", padx=18, pady=(14, 12))
        self.area.grid_columnconfigure(0, weight=1)
        self.area.grid_rowconfigure(2, weight=1)
        self.titulo = ctk.CTkLabel(self.area, text="", text_color=TEXTO, anchor="w",
                                  font=ctk.CTkFont(family=FUENTE, size=22, weight="bold"))
        self.titulo.grid(row=0, column=0, sticky="ew")
        self.descripcion = ctk.CTkLabel(self.area, text="", text_color=SECUNDARIO, anchor="w",
                                       font=ctk.CTkFont(family=FUENTE, size=13))
        self.descripcion.grid(row=1, column=0, sticky="ew", pady=(0, 10))
        self.contenido = ctk.CTkFrame(self.area, fg_color=FONDO, corner_radius=0)
        self.contenido.grid(row=2, column=0, sticky="nsew")
        self.contenido.grid_columnconfigure(0, weight=1)
        self.contenido.grid_rowconfigure(0, weight=1)
        self.contenido.grid_propagate(False)

    def add(self, nombre):
        if nombre in self._paginas:
            raise ValueError(f"El modulo ya existe: {nombre}")
        icono, _ = OPCIONES[nombre]
        pagina = ctk.CTkFrame(self.contenido, fg_color=PANEL, border_color=BORDE,
                              border_width=1, corner_radius=10)
        self._paginas[nombre] = pagina
        fila = len(self._paginas)
        indicador = ctk.CTkFrame(self.menu, width=3, height=26, fg_color=MENU, corner_radius=2)
        indicador.grid(row=fila, column=0, padx=(8, 4))
        self._indicadores[nombre] = indicador
        boton = ctk.CTkButton(self.menu, text=f"{icono}   {nombre}", anchor="w",
                              height=46, width=154, corner_radius=8, border_width=1,
                              fg_color=MENU, hover_color=ENCABEZADO, border_color=MENU,
                              text_color=CONTRASTE, font=ctk.CTkFont(family=FUENTE, size=14),
                              command=lambda: self.set(nombre))
        boton.grid(row=fila, column=1, sticky="ew", padx=(0, 10), pady=4)
        # Hace accesible el boton al recorrido nativo con Tab de Tk.
        tk.Frame.configure(boton, takefocus=True)
        tk.Frame.bind(boton, "<Return>", lambda _evento: boton.invoke())
        tk.Frame.bind(boton, "<space>", lambda _evento: boton.invoke())
        tk.Frame.bind(boton, "<Up>", lambda _evento: self._mover_foco(nombre, -1))
        tk.Frame.bind(boton, "<Down>", lambda _evento: self._mover_foco(nombre, 1))
        tk.Frame.bind(boton, "<FocusIn>", lambda _evento: boton.configure(border_color=CONTRASTE))
        tk.Frame.bind(boton, "<FocusOut>", lambda _evento: boton.configure(
            border_color=NAVEGACION_ACTIVA if self._actual == nombre else MENU))
        boton.bind("<Button-1>", lambda _evento: tk.Frame.focus_set(boton))
        self.botones[nombre] = boton
        if not self._actual:
            self.set(nombre)
        return pagina

    def tab(self, nombre):
        try:
            return self._paginas[nombre]
        except KeyError:
            raise ValueError(f"Modulo desconocido: {nombre}") from None

    def get(self):
        return self._actual

    def set(self, nombre):
        pagina = self.tab(nombre)  # Valida antes de ocultar la pagina actual.
        if nombre == self._actual:
            return
        if self._actual:
            self._paginas[self._actual].grid_remove()
        self._actual = nombre
        pagina.grid(row=0, column=0, sticky="nsew")
        self.titulo.configure(text=nombre)
        self.descripcion.configure(text=OPCIONES[nombre][1])
        for clave, boton in self.botones.items():
            activa = clave == nombre
            boton.configure(fg_color=NAVEGACION_ACTIVA if activa else MENU,
                            hover_color=NAVEGACION_ACTIVA if activa else ENCABEZADO,
                            border_color=NAVEGACION_ACTIVA if activa else MENU)
            self._indicadores[clave].configure(fg_color=CONTRASTE if activa else MENU)

    def _mover_foco(self, nombre, paso):
        nombres = list(self.botones)
        destino = nombres[(nombres.index(nombre) + paso) % len(nombres)]
        tk.Frame.focus_set(self.botones[destino])
        return "break"

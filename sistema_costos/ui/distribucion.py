"""Distribucion adaptable de presentacion; mantiene el tema y los datos de cada vista."""

import sys
import tkinter as tk
import customtkinter as ctk

from .tema import ANCHO_MINIMO, ALTO_MINIMO, FUENTE, PANEL, TEXTO, BORDE


def limites_pantalla(ancho, alto, escala):
    """Convierte el area cliente disponible en limites logicos, sin reducir fuentes."""
    disponible = (max(1, int(ancho / escala)), max(1, int(alto / escala)))
    minimo = (min(ANCHO_MINIMO, disponible[0]), min(ALTO_MINIMO, disponible[1]))
    inicial = (min(1440, disponible[0]), min(900, disponible[1]))
    return minimo, inicial


def area_cliente_disponible(ventana):
    """Area de trabajo del monitor actual, descontando barra de tareas y decoracion."""
    if sys.platform == "win32":
        import ctypes
        from ctypes import wintypes

        class MonitorInfo(ctypes.Structure):
            _fields_ = [("cbSize", wintypes.DWORD), ("rcMonitor", wintypes.RECT),
                        ("rcWork", wintypes.RECT), ("dwFlags", wintypes.DWORD)]

        usuario = ctypes.windll.user32
        usuario.MonitorFromWindow.argtypes = [wintypes.HWND, wintypes.DWORD]
        usuario.MonitorFromWindow.restype = wintypes.HANDLE
        usuario.GetMonitorInfoW.argtypes = [wintypes.HANDLE, ctypes.POINTER(MonitorInfo)]
        info = MonitorInfo(cbSize=ctypes.sizeof(MonitorInfo))
        monitor = usuario.MonitorFromWindow(ventana.winfo_id(), 2)
        if usuario.GetMonitorInfoW(monitor, ctypes.byref(info)):
            usuario.GetDpiForWindow.argtypes = [wintypes.HWND]
            usuario.GetDpiForWindow.restype = wintypes.UINT
            dpi = usuario.GetDpiForWindow(ventana.winfo_id()) or 96
            def metrica(indice):
                if hasattr(usuario, "GetSystemMetricsForDpi"):
                    return usuario.GetSystemMetricsForDpi(indice, dpi)
                return usuario.GetSystemMetrics(indice)
            borde = metrica(32) + metrica(92)
            return (info.rcWork.right - info.rcWork.left - 2 * borde - 16,
                    info.rcWork.bottom - info.rcWork.top - 2 * borde - metrica(4) - 16)
    return ventana.winfo_screenwidth() - 32, ventana.winfo_screenheight() - 80


def ajustar_limites_ventana(ventana, *, inicial=False):
    area = area_cliente_disponible(ventana)
    escala = ventana._get_window_scaling()
    clave = (*area, escala)
    if not inicial and getattr(ventana, "_limites_distribucion", None) == clave:
        return
    ventana._limites_distribucion = clave
    minimo, tamano = limites_pantalla(*area, escala)
    ventana.minsize(*minimo)
    if inicial or (ventana.state() != "zoomed" and
                   (ventana.winfo_width() > area[0] or ventana.winfo_height() > area[1])):
        ventana.geometry(f"{tamano[0]}x{tamano[1]}")


def accesible_por_teclado(widget):
    """Habilita Tab, Enter y Espacio en los botones agregados por esta etapa."""
    if isinstance(widget, ctk.CTkButton):
        tk.Frame.configure(widget, takefocus=True)
        tk.Frame.bind(widget, "<Return>", lambda _evento: widget.invoke(), add="+")
        tk.Frame.bind(widget, "<space>", lambda _evento: widget.invoke(), add="+")
        ancho = widget.cget("border_width")
        tk.Frame.bind(widget, "<FocusIn>", lambda _evento: widget.configure(border_width=2), add="+")
        tk.Frame.bind(widget, "<FocusOut>", lambda _evento: widget.configure(border_width=ancho), add="+")
    return widget


class FilaAdaptable(ctk.CTkFrame):
    """Reparte controles en filas completas conservando su orden y su tipografia."""

    def __init__(self, master, **kwargs):
        super().__init__(master, fg_color="transparent", **kwargs)
        self._controles = []
        self._disposicion = None
        self.al_distribuir = None
        self.bind("<Configure>", lambda _evento: self.distribuir(), add="+")

    def agregar(self, widget):
        accesible_por_teclado(widget)
        self._controles.append(widget)
        widget.place(x=0, y=0)
        self.after_idle(self.distribuir)
        return widget

    def distribuir(self):
        ancho = self.winfo_width()
        if ancho < 10:
            return
        escala = self._get_widget_scaling()
        x, y, alto_fila = 0, 0, 0
        posiciones = []
        for widget in self._controles:
            requerido = max(widget.winfo_reqwidth(), int(widget.cget("width") * escala)) + 6
            alto = max(widget.winfo_reqheight(), int(widget.cget("height") * escala)) + 4
            if x and x + requerido > ancho:
                x, y, alto_fila = 0, y + alto_fila, 0
            posiciones.append((x + 3, y + 2))
            x += requerido
            alto_fila = max(alto_fila, alto)
        clave = (tuple(posiciones), y + alto_fila)
        if clave != self._disposicion:
            for widget, (x, y) in zip(self._controles, posiciones):
                widget.place(x=x / escala, y=y / escala)
            self.configure(height=clave[1] / escala)
            self._disposicion = clave
            if self.al_distribuir is not None:
                self.al_distribuir()


class SeparadorTablas(tk.PanedWindow):
    """Separador horizontal nativo que conserva la proporcion elegida por el usuario."""

    def __init__(self, master):
        super().__init__(master, orient="horizontal", background=BORDE, borderwidth=0,
                         sashwidth=8, sashpad=1, sashrelief="flat", showhandle=True,
                         handlesize=8, opaqueresize=True, sashcursor="sb_h_double_arrow")
        self.proporcion = .6
        self._pendiente = None
        self._arrastrando = False
        self.bind("<Configure>", self._programar)
        self.bind("<Button-1>", self._iniciar_arrastre, add="+")
        self.bind("<B1-Motion>", self._arrastrar, add="+")
        self.bind("<ButtonRelease-1>", self._terminar_arrastre, add="+")

    def iniciar(self, resultados, documentos):
        self.add(resultados, stretch="always")
        self.add(documentos, stretch="always")
        self._programar()

    def _programar(self, _evento=None):
        if self._pendiente is None:
            self._pendiente = self.after_idle(self._repartir)

    def _repartir(self):
        self._pendiente = None
        if len(self.panes()) != 2 or self.winfo_width() < 20 or self._arrastrando:
            return
        escala = self.master._get_widget_scaling()
        ancho = self.winfo_width() - 10
        izquierda = min(int(380 * escala), int(ancho * .46))
        derecha = min(int(320 * escala), int(ancho * .39))
        posicion = max(izquierda, min(int(ancho * self.proporcion), ancho - derecha))
        for pane, minimo, tamano in ((self.panes()[0], izquierda, posicion),
                                      (self.panes()[1], derecha, ancho - posicion)):
            if int(self.panecget(pane, "minsize")) != minimo or int(self.panecget(pane, "width") or 0) != tamano:
                self.paneconfigure(pane, minsize=minimo, width=tamano)

    def _iniciar_arrastre(self, evento):
        if self.identify(evento.x, evento.y):
            self._arrastrando = True
            self._origen_arrastre = (evento.x, self.sash_coord(0)[0])
            return "break"

    def _arrastrar(self, evento):
        if self._arrastrando:
            cursor, posicion = self._origen_arrastre
            self.proporcion = (posicion + evento.x - cursor) / max(1, self.winfo_width() - 10)
            self._arrastrando = False
            self._repartir()
            self._arrastrando = True
            return "break"

    def _terminar_arrastre(self, _evento):
        if self._arrastrando:
            self._arrastrando = False
            # La geometria nativa se confirma al volver al bucle de eventos.
            # Conserva la proporcion del arrastre en vez de leer coordenadas aun antiguas.
            self._programar()
            return "break"


class SeccionAuxiliar(ctk.CTkFrame):
    """Notifica grid/grid_remove para conservar la API de las secciones existentes."""

    def __init__(self, master, al_cambiar, **kwargs):
        self._al_cambiar = al_cambiar
        self._opciones_grid = {}
        super().__init__(master, **kwargs)

    def grid(self, **kwargs):
        self._opciones_grid.update(kwargs)
        super().grid(**self._opciones_grid)
        self._al_cambiar()

    def grid_remove(self):
        super().grid_remove()
        # CTk conserva por defecto la ultima llamada y la repite al cambiar DPI.
        # Una seccion cerrada debe permanecer cerrada durante ese cambio.
        self._last_geometry_manager_call = None
        self._al_cambiar()


class TextoAviso(ctk.CTkTextbox):
    """Texto completo desplazable con la interfaz configure(text=...) de una etiqueta."""

    def __init__(self, master, text="", **kwargs):
        for opcion in ("anchor", "justify", "wraplength"):
            kwargs.pop(opcion, None)
        kwargs.setdefault("height", 44)
        kwargs.setdefault("font", ctk.CTkFont(family=FUENTE, size=13))
        kwargs.setdefault("fg_color", PANEL)
        kwargs.setdefault("text_color", TEXTO)
        kwargs.setdefault("wrap", "word")
        kwargs.setdefault("border_width", 0)
        kwargs.setdefault("corner_radius", 2)
        kwargs.setdefault("border_spacing", 2)
        self._texto = ""
        super().__init__(master, **kwargs)
        self.configure(text=text)

    def configure(self, require_redraw=False, **kwargs):
        kwargs.pop("wraplength", None)
        cambio_texto = "text" in kwargs
        if cambio_texto:
            self._texto = str(kwargs.pop("text"))
            super().configure(state="normal")
            self.delete("1.0", "end")
            self.insert("1.0", self._texto)
            self.yview_moveto(0)
            super().configure(state="disabled")
        super().configure(require_redraw=require_redraw, **kwargs)
        if cambio_texto and getattr(self, "al_actualizar", None) is not None:
            self.al_actualizar(self._texto)

    def cget(self, nombre):
        return self._texto if nombre == "text" else super().cget(nombre)

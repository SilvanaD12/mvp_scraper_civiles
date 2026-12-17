"""Tema corporativo compartido por CustomTkinter, ttk y los textos de Tk."""

import sys
from tkinter import font as tkfont, ttk

import customtkinter as ctk

ENCABEZADO = "#263E54"
MENU = "#304B62"
NAVEGACION_ACTIVA = "#507997"
FONDO = "#C9D3DB"
PANEL = "#D8E0E6"
CAMPO = "#E1E7EC"
CABECERA_TABLA = "#B5C5D2"
FILA_PAR = "#DCE4EA"
FILA_IMPAR = "#CDD8E1"
SELECCION = "#A7BFCE"
ACCION = "#426C88"
ACCION_HOVER = MENU
SUPERFICIE = "#BFCCD7"
TEXTO = ENCABEZADO
SECUNDARIO = "#394D5D"
DISPONIBLE = "#25523C"
ERROR = "#7E3434"
BORDE = CABECERA_TABLA
BORDE_CAMPO = MENU
BORDE_DESHABILITADO = "#8B9FAE"
DESLIZADOR = ACCION
ACENTO = TEXTO
# Reservado al texto sobre fondos oscuros: 4.5:1 incluso en la opcion activa.
CONTRASTE = "#FAFCFD"
FONDO_DESHABILITADO = "#AEBCC7"
TEXTO_DESHABILITADO = SECUNDARIO
ANCHO_MINIMO = 1280
ALTO_MINIMO = 720
ANCHO_MENU = 184
FUENTE = "Segoe UI" if sys.platform == "win32" else "DejaVu Sans"


def configurar_customtkinter():
    """Se llama antes de crear ventanas; los dialogos heredan estos valores."""
    ctk.set_appearance_mode("light")
    colores = {
        "CTk": dict(fg_color=FONDO),
        "CTkToplevel": dict(fg_color=PANEL),
        "CTkFrame": dict(fg_color=PANEL, top_fg_color=PANEL, border_color=BORDE,
                         corner_radius=8),
        "CTkLabel": dict(text_color=TEXTO),
        "CTkButton": dict(fg_color=SUPERFICIE, hover_color=SELECCION,
                          text_color=TEXTO, text_color_disabled=TEXTO_DESHABILITADO,
                          border_color=BORDE_CAMPO, border_width=1, corner_radius=8),
        "CTkEntry": dict(fg_color=CAMPO, border_color=BORDE_CAMPO, border_width=1,
                         text_color=TEXTO, placeholder_text_color=SECUNDARIO,
                         corner_radius=8),
        "CTkTextbox": dict(fg_color=PANEL, border_color=BORDE, text_color=TEXTO,
                           scrollbar_button_color=DESLIZADOR,
                           scrollbar_button_hover_color=ACCION_HOVER),
        "CTkOptionMenu": dict(fg_color=SUPERFICIE, button_color=SUPERFICIE,
                              button_hover_color=SELECCION, text_color=TEXTO,
                              text_color_disabled=TEXTO_DESHABILITADO),
        "CTkComboBox": dict(fg_color=CAMPO, border_color=BORDE_CAMPO,
                            button_color=SUPERFICIE, button_hover_color=SELECCION,
                            text_color=TEXTO, text_color_disabled=TEXTO_DESHABILITADO),
        "CTkSegmentedButton": dict(fg_color=SUPERFICIE, selected_color=SELECCION,
                                   selected_hover_color=SUPERFICIE,
                                   unselected_color=PANEL, unselected_hover_color=SUPERFICIE,
                                   text_color=TEXTO, text_color_disabled=TEXTO_DESHABILITADO),
        "CTkCheckBox": dict(fg_color=ACCION, hover_color=ACCION_HOVER,
                            border_color=BORDE_CAMPO, checkmark_color=CONTRASTE,
                            text_color=TEXTO, text_color_disabled=TEXTO_DESHABILITADO),
        "CTkRadioButton": dict(fg_color=ACCION, hover_color=ACCION_HOVER,
                               border_color=BORDE_CAMPO, text_color=TEXTO,
                               text_color_disabled=TEXTO_DESHABILITADO),
        "CTkProgressBar": dict(fg_color=SUPERFICIE, progress_color=ACCION, border_color=BORDE),
        "CTkScrollbar": dict(fg_color=SUPERFICIE, button_color=DESLIZADOR,
                             button_hover_color=ACCION_HOVER, corner_radius=8, border_spacing=2),
        "CTkScrollableFrame": dict(label_fg_color=SUPERFICIE),
        "DropdownMenu": dict(fg_color=PANEL, hover_color=SELECCION, text_color=TEXTO),
    }
    for nombre, opciones in colores.items():
        ctk.ThemeManager.theme[nombre].update(opciones)
    ctk.ThemeManager.theme["CTkFont"].update(family=FUENTE)


class EntradaTematica(ctk.CTkEntry):
    """Distingue foco y deshabilitado sin intervenir en los eventos de la vista."""

    def __init__(self, master, **kwargs):
        kwargs.setdefault("height", 36)
        super().__init__(master, **kwargs)
        self._fondo_activo = self.cget("fg_color")
        self._texto_activo = self.cget("text_color")
        self._borde_activo = self.cget("border_color")
        self.bind("<FocusIn>", self._pintar_foco, add="+")
        self.bind("<FocusOut>", self._pintar_foco, add="+")
        self.configure(state=self.cget("state"))

    def _pintar_foco(self, event):
        if self.cget("state") != "disabled":
            super().configure(border_color=ACCION if event.type.name == "FocusIn" else self._borde_activo)

    def configure(self, require_redraw=False, **kwargs):
        if "state" in kwargs:
            deshabilitada = kwargs["state"] == "disabled"
            kwargs.setdefault("fg_color", FONDO_DESHABILITADO if deshabilitada else self._fondo_activo)
            kwargs.setdefault("text_color", TEXTO_DESHABILITADO if deshabilitada else self._texto_activo)
            kwargs.setdefault("border_color", BORDE_DESHABILITADO if deshabilitada else self._borde_activo)
        super().configure(require_redraw=require_redraw, **kwargs)


class MenuTematico(ctk.CTkOptionMenu):
    """Distingue controles inactivos sin alterar su valor ni su callback."""

    def __init__(self, master, **kwargs):
        kwargs.setdefault("height", 36)
        super().__init__(master, **kwargs)
        self._colores_activos = {clave: self.cget(clave) for clave in ("fg_color", "button_color")}
        self.configure(state=self.cget("state"))

    def configure(self, require_redraw=False, **kwargs):
        if "state" in kwargs:
            for clave, color in self._colores_activos.items():
                kwargs.setdefault(clave, FONDO_DESHABILITADO if kwargs["state"] == "disabled" else color)
        super().configure(require_redraw=require_redraw, **kwargs)


class TablaTematica(ttk.Treeview):
    """Alterna fondos al insertar conservando identificadores y etiquetas existentes."""

    def __init__(self, master, **kwargs):
        super().__init__(master, **kwargs)
        self.tag_configure("fila_par", background=FILA_PAR)
        self.tag_configure("fila_impar", background=FILA_IMPAR)

    def _ancho_encabezado(self, columna):
        estilo = self.cget("style") or "Treeview"
        fuente = ttk.Style(self).lookup(f"{estilo}.Heading", "font") or (FUENTE, 10, "bold")
        texto = super().heading(columna, "text")
        # Reserva espacio para el padding y la separacion del borde del encabezado.
        return tkfont.Font(root=self, font=fuente).measure(texto) + 32

    def heading(self, column, option=None, **kwargs):
        resultado = super().heading(column, option, **kwargs)
        if "text" in kwargs:
            self.column(column, minwidth=self._ancho_encabezado(column))
        return resultado

    def column(self, column, option=None, **kwargs):
        if kwargs:
            minimo = max(int(kwargs.get("minwidth", super().column(column, "minwidth"))),
                         self._ancho_encabezado(column))
            kwargs["minwidth"] = minimo
            kwargs["width"] = max(int(kwargs.get("width", super().column(column, "width"))), minimo)
        return super().column(column, option, **kwargs)

    def insert(self, parent, index, iid=None, **kwargs):
        identificador = super().insert(parent, index, iid=iid, **kwargs)
        etiquetas = tuple(self.item(identificador, "tags"))
        fondo = "fila_impar" if self.index(identificador) % 2 else "fila_par"
        self.item(identificador, tags=(*etiquetas, fondo))
        return identificador


def aplicar_tema(ventana):
    estilo = ttk.Style(ventana)
    estilo.theme_use("clam")
    estilo.configure(".", font=(FUENTE, 10), background=PANEL, foreground=TEXTO,
                     bordercolor=BORDE, lightcolor=PANEL, darkcolor=PANEL, focuscolor=ACCION)
    estilo.configure("TFrame", background=PANEL)
    estilo.configure("TLabel", background=PANEL, foreground=TEXTO)
    estilo.configure("Treeview", background=PANEL, fieldbackground=PANEL, foreground=TEXTO,
                     rowheight=34, borderwidth=0, relief="flat")
    estilo.configure("Treeview.Heading", background=CABECERA_TABLA, foreground=TEXTO,
                     font=(FUENTE, 10, "bold"), padding=(10, 9), relief="flat")
    estilo.map("Treeview", background=[("disabled", FONDO_DESHABILITADO), ("selected", SELECCION)],
               foreground=[("disabled", TEXTO_DESHABILITADO), ("selected", TEXTO)])
    estilo.map("Treeview.Heading", background=[("active", SELECCION)], foreground=[("active", TEXTO)])
    for orientacion in ("Horizontal", "Vertical"):
        nombre = f"{orientacion}.TScrollbar"
        estilo.configure(nombre, background=DESLIZADOR, troughcolor=SUPERFICIE,
                         arrowcolor=CONTRASTE, borderwidth=0, arrowsize=16, gripcount=0, relief="flat")
        estilo.map(nombre, background=[("disabled", FONDO_DESHABILITADO), ("pressed", ACCION_HOVER), ("active", ACCION_HOVER)])
    estilo.configure("TNotebook", background=PANEL, borderwidth=0, tabmargins=(0, 0, 0, 5))
    estilo.configure("TNotebook.Tab", background=PANEL, foreground=SECUNDARIO,
                     padding=(15, 8), borderwidth=0)
    estilo.map("TNotebook.Tab", background=[("disabled", FONDO_DESHABILITADO), ("selected", SELECCION), ("active", SUPERFICIE)],
               foreground=[("disabled", TEXTO_DESHABILITADO), ("selected", TEXTO), ("active", TEXTO)])
    estilo.configure("TButton", padding=(12, 8), background=SUPERFICIE, foreground=TEXTO, relief="flat")
    estilo.configure("Primary.TButton", background=ACCION, foreground=CONTRASTE)
    for nombre in ("TButton", "Primary.TButton"):
        estilo.map(nombre, background=[("disabled", FONDO_DESHABILITADO), ("pressed", ACCION), ("active", ACCION_HOVER)],
                   foreground=[("disabled", TEXTO_DESHABILITADO), ("pressed", CONTRASTE), ("active", CONTRASTE)],
                   bordercolor=[("disabled", BORDE_DESHABILITADO), ("focus", ACCION), ("!focus", BORDE_CAMPO)])
    for nombre in ("TEntry", "TCombobox", "TSpinbox"):
        estilo.configure(nombre, fieldbackground=CAMPO, foreground=TEXTO, background=SUPERFICIE,
                         insertcolor=TEXTO, arrowcolor=ACCION, padding=(8, 5))
        estilo.map(nombre, fieldbackground=[("disabled", FONDO_DESHABILITADO), ("readonly", CAMPO)],
                   foreground=[("disabled", TEXTO_DESHABILITADO)],
                   bordercolor=[("disabled", BORDE_DESHABILITADO), ("focus", ACCION), ("!focus", BORDE_CAMPO)],
                   selectbackground=[("!disabled", SELECCION)],
                   selectforeground=[("!disabled", TEXTO)])
    for nombre in ("TCheckbutton", "TRadiobutton"):
        estilo.configure(nombre, background=PANEL, foreground=TEXTO, indicatorbackground=PANEL)
        estilo.map(nombre, background=[("active", SELECCION)],
                   foreground=[("disabled", TEXTO_DESHABILITADO)],
                   indicatorbackground=[("disabled", FONDO_DESHABILITADO), ("selected", ACCION)])
    estilo.configure("TLabelframe", background=PANEL, bordercolor=BORDE)
    estilo.configure("TLabelframe.Label", background=PANEL, foreground=SECUNDARIO)
    estilo.configure("Title.TLabel", foreground=TEXTO, font=(FUENTE, 19, "bold"))
    estilo.configure("Subtitle.TLabel", foreground=SECUNDARIO)
    estilo.configure("Section.TLabel", foreground=TEXTO, font=(FUENTE, 11, "bold"))
    estilo.configure("Total.TLabel", foreground=ACENTO, font=(FUENTE, 30, "bold"))
    estilo.configure("Muted.TLabel", foreground=SECUNDARIO)
    for opcion, valor in {
        "*TCombobox*Listbox.background": PANEL,
        "*TCombobox*Listbox.foreground": TEXTO,
        "*TCombobox*Listbox.selectBackground": SELECCION,
        "*TCombobox*Listbox.selectForeground": TEXTO,
        "*Entry.selectBackground": SELECCION,
        "*Entry.selectForeground": TEXTO,
        "*Text.selectBackground": SELECCION,
        "*Text.selectForeground": TEXTO,
        "*Text.insertBackground": TEXTO,
    }.items():
        ventana.option_add(opcion, valor)


def estilo_texto():
    return dict(bg=FONDO, fg=TEXTO, relief="flat", borderwidth=0,
                padx=12, pady=10, font=(FUENTE, 10), insertbackground=TEXTO,
                selectbackground=SELECCION, selectforeground=TEXTO)

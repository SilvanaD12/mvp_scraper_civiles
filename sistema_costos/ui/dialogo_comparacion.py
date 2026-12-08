"""Comparación visual de referencias, sin cálculos ni escrituras en datos."""
import customtkinter as ctk

from .comparacion_referencias import aviso_comparacion, valores_referencia
from .detalle_partida import texto_detalle_partida
from .dialogo_cotejo import DialogoCotejo
from .tema import PANEL, TEXTO, SECUNDARIO


class DialogoComparacion(ctk.CTkToplevel):
    def __init__(self, app, referencias, revision, consultar_paginas):
        super().__init__(app)
        from .references_app import table
        self.app, self.referencias = app, referencias
        self.revision, self.consultar_paginas = revision, consultar_paginas
        self.filas_visibles = {}
        self.title('Comparar referencias')
        self.geometry('1150x720')
        self.minsize(900, 600)
        self.configure(fg_color=PANEL)
        self.transient(app)
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(2, weight=1)
        self.grid_rowconfigure(4, weight=1)
        ctk.CTkLabel(self, text='Comparar referencias', anchor='w', text_color=TEXTO,
                     font=ctk.CTkFont(size=20, weight='bold')).grid(
                         row=0, column=0, sticky='ew', padx=16, pady=(12, 4))
        self.aviso = ctk.CTkLabel(self, text='', anchor='w', justify='left',
                                 wraplength=850, text_color=SECUNDARIO)
        self.aviso.grid(row=1, column=0, sticky='ew', padx=16, pady=4)
        columnas = [
            ('descripcion', 'Descripción', 280), ('tipo', 'Tipo de valor', 160),
            ('unidad', 'Unidad', 70), ('precio', 'Precio unitario', 115),
            ('importe', 'Importe registrado', 125), ('moneda', 'Moneda', 80),
            ('obra', 'Obra / referencia', 220), ('anio', 'Año', 70), ('lugar', 'Lugar', 160),
            ('documento', 'Documento', 250), ('pagina', 'Página', 65),
            ('fuente', 'Fuente', 120), ('revision', 'Revisión', 170), ('vigencia', 'Vigencia', 150),
        ]
        marco, self.tabla = table(self, columnas, height=6)
        marco.grid(row=2, column=0, sticky='nsew', padx=16, pady=4)
        self.tabla.bind('<<TreeviewSelect>>', self.seleccionar)
        barra = ctk.CTkFrame(self, fg_color='transparent')
        barra.grid(row=3, column=0, sticky='ew', padx=16, pady=4)
        self.boton_quitar = app.button(barra, 'Quitar de comparación', self.quitar, registrar=False)
        self.boton_quitar.pack(side='left', padx=4)
        self.boton_cotejar = app.button(barra, 'Cotejar fuente', self.cotejar, registrar=False)
        self.boton_cotejar.pack(side='left', padx=4)
        app.button(barra, 'Cerrar', self.destroy, registrar=False).pack(side='right', padx=4)
        self.detalle = ctk.CTkTextbox(self, wrap='word', text_color=TEXTO, fg_color=PANEL)
        self.detalle.grid(row=4, column=0, sticky='nsew', padx=16, pady=(4, 12))
        self.actualizar()
        self.bind('<Escape>', lambda _evento: self.destroy())
        self.wait_visibility()
        self.grab_set()

    def actualizar(self):
        self.tabla.delete(*self.tabla.get_children())
        self.filas_visibles = {}
        for numero, (clave, fila) in enumerate(self.referencias.items()):
            iid = str(numero)
            self.filas_visibles[iid] = (clave, fila)
            referencia = self.revision.describir_fuente(fila)
            self.tabla.insert('', 'end', iid=iid, values=valores_referencia(fila, referencia))
        self.aviso.configure(text=f'Referencias: {len(self.referencias)} de 6. Desplaza la tabla horizontalmente para ver todas las columnas.\n'
                                 + aviso_comparacion(self.referencias.values()))
        self.seleccionar()

    def seleccion(self):
        seleccion = self.tabla.selection()
        return self.filas_visibles.get(seleccion[0]) if seleccion else None

    def seleccionar(self, _evento=None):
        elegida = self.seleccion()
        estado = 'normal' if elegida and not self.app.busy else 'disabled'
        self.boton_quitar.configure(state=estado)
        self.boton_cotejar.configure(state=estado)
        texto = 'Selecciona una referencia para consultar su descripción completa y evidencia.'
        if elegida:
            fila = elegida[1]
            texto = texto_detalle_partida(fila, self.revision.describir_fuente(fila))
        self.detalle.configure(state='normal')
        self.detalle.delete('1.0', 'end')
        self.detalle.insert('1.0', texto)
        self.detalle.configure(state='disabled')

    def quitar(self):
        if self.app.busy:
            return
        elegida = self.seleccion()
        if elegida:
            self.referencias.pop(elegida[0], None)
            self.actualizar()

    def cotejar(self):
        if self.app.busy:
            return
        elegida = self.seleccion()
        if elegida:
            fila = elegida[1]
            dialogo = DialogoCotejo(self.app, fila, self.revision.describir_fuente(fila), self.consultar_paginas)
            self.app.wait_window(dialogo)
            self.grab_set()

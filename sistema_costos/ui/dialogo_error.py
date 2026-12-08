"""Detalle de error y accesos de navegación; no vuelve a ejecutar la operación."""
import customtkinter as ctk
from .tema import PANEL, SUPERFICIE, TEXTO, SECUNDARIO


class DialogoError(ctk.CTkToplevel):
    def __init__(self, app, informacion):
        self.anterior = app.grab_current()
        super().__init__(app)
        self.app, self.informacion = app, informacion
        self.title('Revisar la operación')
        self.geometry('900x620')
        self.minsize(800, 560)
        self.configure(fg_color=PANEL)
        self.transient(app)
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(3, weight=1)
        ctk.CTkLabel(self, text=informacion['titulo'], anchor='w', justify='left',
                     wraplength=750, text_color=TEXTO,
                     font=ctk.CTkFont(size=20, weight='bold')).grid(
                         row=0, column=0, sticky='ew', padx=20, pady=(16, 4))
        ctk.CTkLabel(self, text='Operación: ' + informacion['operacion'], anchor='w', justify='left',
                     wraplength=750, text_color=TEXTO).grid(row=1, column=0, sticky='ew', padx=20, pady=4)
        ctk.CTkLabel(self, text=informacion['guia'], anchor='w', justify='left',
                     wraplength=750, text_color=SECUNDARIO).grid(row=2, column=0, sticky='ew', padx=20, pady=6)
        self.detalle = ctk.CTkTextbox(self, wrap='word', fg_color=SUPERFICIE, text_color=TEXTO)
        self.detalle.grid(row=3, column=0, sticky='nsew', padx=20, pady=4)
        self.detalle.insert('1.0', informacion['detalle'])
        self.detalle.configure(state='disabled')
        nota = informacion['nota']
        if self.anterior is not None and self.anterior is not app:
            nota += ' Cierra esta ventana y la ventana anterior para navegar a otras pantallas.'
        self.aviso = ctk.CTkLabel(self, text=nota, anchor='w', justify='left', wraplength=750, text_color=SECUNDARIO)
        self.aviso.grid(row=4, column=0, sticky='ew', padx=20, pady=4)
        barra = ctk.CTkFrame(self, fg_color='transparent')
        barra.grid(row=5, column=0, sticky='ew', padx=16, pady=(8, 16))
        app.button(barra, 'Copiar detalle', self.copiar, registrar=False).pack(side='left', padx=4)
        navegar = not app.busy and (self.anterior is None or self.anterior is app)
        for destino in ('Guardados', 'Biblioteca'):
            boton = app.button(barra, 'Ver ' + destino.lower(), lambda d=destino: self.navegar(d), registrar=False)
            boton.pack(side='left', padx=4)
            boton.configure(state='normal' if navegar else 'disabled')
        app.button(barra, 'Cerrar', self.cerrar, registrar=False).pack(side='right', padx=4)
        self.bind('<Escape>', lambda _evento: self.cerrar())
        self.protocol('WM_DELETE_WINDOW', self.cerrar)
        self.wait_visibility()
        self.grab_set()

    def copiar(self):
        try:
            self.app.clipboard_clear()
            self.app.clipboard_append(self.informacion['detalle'])
        except Exception:
            self.aviso.configure(text='No se pudo copiar al portapapeles. Puedes seleccionar el texto del detalle.')
        else:
            self.aviso.configure(text='Detalle copiado al portapapeles.')

    def cerrar(self):
        self.destroy()
        if self.anterior is not None and self.anterior.winfo_exists():
            self.anterior.grab_set()

    def navegar(self, destino):
        if self.app.busy or (self.anterior is not None and self.anterior is not self.app):
            return
        self.cerrar()
        self.app.ir_a_recuperacion(destino)

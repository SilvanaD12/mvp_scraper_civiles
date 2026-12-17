"""Regresion visual F01: contraste WCAG, estados y widgets reales sin portales."""
import ast
from contextlib import ExitStack
from copy import deepcopy
from pathlib import Path
from types import SimpleNamespace
import tkinter as tk
from tkinter import ttk
import unittest
from unittest.mock import Mock, patch

import customtkinter as ctk

from sistema_costos.ui import tema


def contraste(a, b):
    def luminancia(color):
        canales = [int(color[i:i + 2], 16) / 255 for i in (1, 3, 5)]
        lineales = [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in canales]
        return sum(c * peso for c, peso in zip(lineales, (0.2126, 0.7152, 0.0722)))
    claro, oscuro = sorted((luminancia(a), luminancia(b)), reverse=True)
    return (claro + 0.05) / (oscuro + 0.05)


def cerrar_ventana(ventana):
    # Tk conserva callbacks de CustomTkinter incluso despues de destruir su raiz.
    for pendiente in ventana.tk.call("after", "info"):
        ventana.tk.call("after", "cancel", pendiente)
    ventana.destroy()


class ContrasteTest(unittest.TestCase):
    def test_paleta_solicitada(self):
        for nombre, esperado in dict(ENCABEZADO="#263E54", MENU="#304B62", NAVEGACION_ACTIVA="#507997",
                                     FONDO="#C9D3DB", PANEL="#D8E0E6", CAMPO="#E1E7EC", CABECERA_TABLA="#B5C5D2",
                                     FILA_PAR="#DCE4EA", FILA_IMPAR="#CDD8E1", SELECCION="#A7BFCE",
                                     ACCION="#426C88", SUPERFICIE="#BFCCD7", TEXTO="#263E54",
                                     SECUNDARIO="#394D5D").items():
            self.assertEqual(getattr(tema, nombre), esperado)

    def test_textos_superan_45_en_las_superficies_utilizadas(self):
        for fondo in (tema.FONDO, tema.PANEL, tema.CAMPO, tema.SUPERFICIE, tema.SELECCION,
                      tema.CABECERA_TABLA, tema.FILA_PAR, tema.FILA_IMPAR):
            for texto in (tema.TEXTO, tema.SECUNDARIO, tema.ACENTO, tema.ERROR, tema.DISPONIBLE):
                with self.subTest(texto=texto, fondo=fondo):
                    self.assertGreaterEqual(contraste(texto, fondo), 4.5)

    def test_botones_principales_y_hover_superan_45(self):
        for fondo in (tema.ACCION, tema.ACCION_HOVER):
            self.assertGreaterEqual(contraste(tema.CONTRASTE, fondo), 4.5)
        self.assertGreaterEqual(contraste(tema.TEXTO_DESHABILITADO, tema.FONDO_DESHABILITADO), 4.5)

    def test_barras_y_bordes_visibles_con_contraste_no_textual(self):
        for fondo in (tema.FONDO, tema.PANEL, tema.SUPERFICIE):
            self.assertGreaterEqual(contraste(tema.DESLIZADOR, fondo), 3)
        self.assertGreaterEqual(contraste(tema.BORDE_CAMPO, tema.CAMPO), 3)
        self.assertNotEqual(tema.FONDO_DESHABILITADO, tema.SUPERFICIE)
        self.assertNotEqual(tema.FONDO_DESHABILITADO, tema.CAMPO)

    def test_colores_de_interfaz_centralizados_sin_blanco_o_negro_puros(self):
        raiz = Path(__file__).resolve().parents[1] / "sistema_costos/ui"
        for ruta in raiz.rglob("*.py"):
            for nodo in ast.walk(ast.parse(ruta.read_text(encoding="utf-8"))):
                if isinstance(nodo, ast.Constant) and isinstance(nodo.value, str):
                    valor = nodo.value.lower()
                    self.assertNotIn(valor, ("white", "black", "#ffffff", "#000000"), str(ruta))
                    if valor.startswith("#") and len(valor) == 7:
                        self.assertEqual(ruta.name, "tema.py", str(ruta))


class WidgetsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tema_previo = deepcopy(ctk.ThemeManager.theme)
        cls.modo_previo = ctk.get_appearance_mode()
        tema.configurar_customtkinter()
        cls.root = ctk.CTk()
        cls.root.withdraw()
        tema.aplicar_tema(cls.root)

    @classmethod
    def tearDownClass(cls):
        cerrar_ventana(cls.root)
        ctk.ThemeManager.theme = cls.tema_previo
        ctk.set_appearance_mode(cls.modo_previo)

    def test_valores_reales_ttk_y_prioridad_deshabilitada(self):
        estilo = ttk.Style(self.root)
        for nombre in ("TButton", "Primary.TButton"):
            for estado, fondo, texto in (((), tema.SUPERFICIE if nombre == "TButton" else tema.ACCION,
                                         tema.TEXTO if nombre == "TButton" else tema.CONTRASTE),
                                        (("active",), tema.ACCION_HOVER, tema.CONTRASTE),
                                        (("pressed",), tema.ACCION, tema.CONTRASTE),
                                        (("disabled", "active"), tema.FONDO_DESHABILITADO, tema.TEXTO_DESHABILITADO)):
                with self.subTest(nombre=nombre, estado=estado):
                    self.assertEqual(estilo.lookup(nombre, "background", estado), fondo)
                    self.assertEqual(estilo.lookup(nombre, "foreground", estado), texto)
        for nombre in ("TEntry", "TCombobox", "TSpinbox"):
            self.assertEqual(estilo.lookup(nombre, "fieldbackground", ("disabled", "readonly")), tema.FONDO_DESHABILITADO)
            self.assertEqual(estilo.lookup(nombre, "fieldbackground", ("readonly",)), tema.CAMPO)
            self.assertEqual(estilo.lookup(nombre, "bordercolor", ("focus",)), tema.ACCION)
        self.assertEqual(estilo.lookup("Treeview", "background", ("selected",)), tema.SELECCION)
        self.assertEqual(estilo.lookup("Treeview", "foreground", ("selected",)), tema.TEXTO)
        self.assertEqual(estilo.lookup("TNotebook.Tab", "background", ("selected",)), tema.SELECCION)
        self.assertEqual(estilo.lookup("TNotebook.Tab", "foreground", ("selected",)), tema.TEXTO)
        self.assertEqual(estilo.lookup("Section.TLabel", "foreground"), tema.TEXTO)

    def test_filas_alternadas_conservan_datos_etiquetas_y_eventos(self):
        tabla = tema.TablaTematica(self.root, columns=("dato",), show="headings")
        self.addCleanup(tabla.destroy)
        callback = Mock()
        tabla.bind("<<TreeviewSelect>>", callback)
        binding = tabla.bind("<<TreeviewSelect>>")
        for i in range(4):
            self.assertEqual(tabla.insert("", "end", iid=str(i), values=(str(i),), tags=("existente",)), str(i))
            self.assertEqual(tabla.item(str(i), "values"), (str(i),))
            self.assertEqual(tabla.item(str(i), "tags"), ("existente", "fila_impar" if i % 2 else "fila_par"))
        tabla.selection_set("2")
        self.assertEqual(tabla.selection(), ("2",))
        self.assertEqual(tabla.bind("<<TreeviewSelect>>"), binding)
        tabla.delete(*tabla.get_children())
        tabla.insert("", "end", iid="nueva", values=("dato",))
        self.assertEqual(tabla.item("nueva", "tags"), ("fila_par",))
        self.assertEqual(str(tabla.tag_configure("fila_par", "background")), tema.FILA_PAR)
        self.assertEqual(str(tabla.tag_configure("fila_impar", "background")), tema.FILA_IMPAR)

    def test_entrada_conserva_contenido_y_return_al_cambiar_estado(self):
        entrada = tema.EntradaTematica(self.root)
        self.addCleanup(entrada.destroy)
        entrada.insert(0, "12.50")
        entrada.bind("<Return>", Mock())
        binding = entrada.bind("<Return>")
        entrada._pintar_foco(SimpleNamespace(type=SimpleNamespace(name="FocusIn")))
        self.assertEqual(entrada.cget("border_color"), tema.ACCION)
        entrada._pintar_foco(SimpleNamespace(type=SimpleNamespace(name="FocusOut")))
        self.assertEqual(entrada.cget("border_color"), tema.BORDE_CAMPO)
        entrada.configure(state="disabled")
        self.assertEqual(entrada.cget("fg_color"), tema.FONDO_DESHABILITADO)
        self.assertEqual(entrada.cget("text_color"), tema.SECUNDARIO)
        entrada.configure(state="normal")
        self.assertEqual(entrada.cget("fg_color"), tema.CAMPO)
        self.assertEqual(entrada.cget("text_color"), tema.TEXTO)
        self.assertEqual(entrada.get(), "12.50")
        self.assertEqual(entrada.bind("<Return>"), binding)

    def test_menu_deshabilitado_conserva_valor_callback_y_colores_al_reactivar(self):
        callback = Mock()
        menu = tema.MenuTematico(self.root, values=["Primero", "Segundo"], command=callback)
        self.addCleanup(menu.destroy)
        menu.set("Segundo")
        colores = {clave: menu.cget(clave) for clave in ("fg_color", "button_color")}
        menu.configure(state="disabled")
        for clave in colores:
            self.assertEqual(menu.cget(clave), tema.FONDO_DESHABILITADO)
        self.assertEqual(menu.get(), "Segundo")
        callback.assert_not_called()
        menu.configure(state="normal")
        for clave, color in colores.items():
            self.assertEqual(menu.cget(clave), color)
        self.assertEqual(menu.cget("command"), callback)
        self.assertEqual(menu.get(), "Segundo")

    def test_barras_reales_ttk_y_customtkinter(self):
        estilo = ttk.Style(self.root)
        for direccion in ("Horizontal", "Vertical"):
            nombre = f"{direccion}.TScrollbar"
            self.assertEqual(estilo.lookup(nombre, "background"), tema.DESLIZADOR)
            self.assertEqual(estilo.lookup(nombre, "troughcolor"), tema.SUPERFICIE)
            self.assertGreaterEqual(int(estilo.lookup(nombre, "arrowsize")), 16)
            self.assertEqual(estilo.lookup(nombre, "background", ("pressed",)), tema.ACCION_HOVER)
        barra = ctk.CTkScrollbar(self.root)
        self.addCleanup(barra.destroy)
        self.assertEqual(barra.cget("button_color"), tema.DESLIZADOR)
        self.assertEqual(barra.cget("fg_color"), tema.SUPERFICIE)

    def test_encabezados_completos_resisten_anchos_menores_y_fuentes_grandes(self):
        estilo = ttk.Style(self.root)
        for tamano in (10, 16):
            estilo.configure("Prueba.Treeview.Heading", font=(tema.FUENTE, tamano, "bold"))
            fuente = tema.tkfont.Font(root=self.root, font=(tema.FUENTE, tamano, "bold"))
            tabla = tema.TablaTematica(self.root, columns=("descripcion", "precio"),
                                       show="headings", style="Prueba.Treeview")
            self.addCleanup(tabla.destroy)
            for columna, titulo in (("descripcion", "Descripcion completa del procedimiento"),
                                    ("precio", "Precio unitario de referencia")):
                callback = Mock()
                tabla.heading(columna, text=titulo, command=callback)
                tabla.column(columna, width=60, minwidth=20, stretch=True)
                self.assertEqual(tabla.heading(columna, "text"), titulo)
                self.assertGreaterEqual(tabla.column(columna, "minwidth"), fuente.measure(titulo) + 20)
                self.assertGreaterEqual(tabla.column(columna, "width"), fuente.measure(titulo) + 20)
                self.root.tk.call(tabla.heading(columna, "command"))
                callback.assert_called_once()
            tabla.heading("precio", text="Precio unitario con procedencia y moneda de referencia")
            self.assertGreaterEqual(tabla.column("precio", "minwidth"),
                                    fuente.measure(tabla.heading("precio", "text")) + 20)

    def test_deshabilitada_desde_constructor(self):
        entrada = tema.EntradaTematica(self.root, state="disabled")
        self.addCleanup(entrada.destroy)
        self.assertEqual(entrada.cget("fg_color"), tema.FONDO_DESHABILITADO)

    def test_textos_tk_y_componentes_heredan_la_paleta(self):
        cuadro = tk.Text(self.root, **tema.estilo_texto())
        self.addCleanup(cuadro.destroy)
        self.assertEqual(cuadro.cget("selectbackground"), tema.SELECCION)
        self.assertEqual(cuadro.cget("selectforeground"), tema.TEXTO)
        for clase, opciones in ((ctk.CTkLabel, {"text_color": tema.TEXTO}),
                                (ctk.CTkTextbox, {"fg_color": tema.PANEL, "text_color": tema.TEXTO}),
                                (ctk.CTkOptionMenu, {"fg_color": tema.SUPERFICIE, "text_color": tema.TEXTO}),
                                (ctk.CTkCheckBox, {"fg_color": tema.ACCION, "text_color": tema.TEXTO}),
                                (ctk.CTkProgressBar, {"progress_color": tema.ACCION})):
            widget = clase(self.root)
            self.addCleanup(widget.destroy)
            for nombre, valor in opciones.items():
                self.assertEqual(widget.cget(nombre), valor)

    def test_dialogos_reales_heredan_tema_y_conservan_modalidad(self):
        from sistema_costos.ui.dialogo_metrado import DialogoMetrado
        from sistema_costos.ui.dialogo_cotejo import DialogoCotejo
        from sistema_costos.ui.dialogo_comparacion import DialogoComparacion
        from sistema_costos.ui.dialogo_error import DialogoError
        from sistema_costos.ui.errores_recuperables import presentar_error
        from sistema_costos.ui.references_app import ReferencesApp
        self.root.buttons = []
        self.root.busy = False
        self.root.button = lambda *args, **kwargs: ReferencesApp.button(self.root, *args, **kwargs)
        fila = dict(descripcion="Partida", moneda="PEN", unidad="M", documento_nombre="Fuente.pdf", pagina=1)
        for clase, args in ((DialogoMetrado, (fila, 12)),
                            (DialogoCotejo, (fila, None, lambda _: [])),
                            (DialogoComparacion, ({}, Mock(), lambda _: [])),
                            (DialogoError, (presentar_error(ValueError("Detalle original")),))):
            with self.subTest(dialogo=clase.__name__), patch.object(clase, "wait_visibility"), patch.object(clase, "grab_set") as grab:
                dialogo = clase(self.root, *args)
                try:
                    self.assertEqual(dialogo.cget("fg_color"), tema.PANEL)
                    self.assertEqual(str(dialogo.transient()), str(self.root))
                    grab.assert_called_once()
                    if clase is DialogoMetrado:
                        self.assertEqual(dialogo.error.cget("text_color"), tema.ERROR)
                        self.assertIsInstance(dialogo.entrada, tema.EntradaTematica)
                finally:
                    dialogo.destroy()


class PantallasTest(unittest.TestCase):
    def setUp(self):
        from sistema_costos.ui.references_app import ReferencesApp
        self.stack = ExitStack()
        self.addCleanup(self.stack.close)
        for modulo in ("procesamiento_panel", "estimacion_partidas"):
            for nombre in ("CandidatosRepository", "PartidasSeleccionadasRepository", "RevisionCandidatosService"):
                fabrica = self.stack.enter_context(patch(f"sistema_costos.ui.{modulo}.{nombre}"))
                fabrica.return_value.listar_candidatos.return_value = []
                fabrica.return_value.listar_guardadas.return_value = []
        self.procesamiento = self.stack.enter_context(patch("sistema_costos.ui.procesamiento_panel.ProcesamientoDocumentos"))
        self.procesamiento.return_value.listar.return_value = []
        consulta = self.stack.enter_context(patch("sistema_costos.ui.procesamiento_panel.ConsultaResultados"))
        consulta.return_value.filas = {}
        consulta.return_value.marcados = set()
        consulta.return_value.actualizar.return_value = []
        self.servicio = Mock()
        self.servicio.store.recent.return_value = []
        ajustes = SimpleNamespace(database_path=Path("no-usar.sqlite"), data_dir=Path("."))
        self.tema_previo = deepcopy(ctk.ThemeManager.theme)
        self.modo_previo = ctk.get_appearance_mode()
        self.app = ReferencesApp(ajustes, service=self.servicio)
        self.app.withdraw()
        self.addCleanup(self.cerrar)

    def cerrar(self):
        cerrar_ventana(self.app)
        ctk.ThemeManager.theme = self.tema_previo
        ctk.set_appearance_mode(self.modo_previo)

    def test_cinco_pestanas_y_botones_con_servicios_simulados(self):
        from sistema_costos.ui.navegacion import OPCIONES
        app = self.app
        for nombre in OPCIONES:
            app.tabs.set(nombre)
            self.assertEqual(app.tabs.get(), nombre)
            self.assertEqual(app.tabs.tab(nombre).cget("fg_color"), tema.PANEL)
            self.assertEqual(app.tabs.botones[nombre].cget("fg_color"), tema.NAVEGACION_ACTIVA)
        estilo = ttk.Style(app)
        self.assertEqual(estilo.lookup("TNotebook.Tab", "foreground", ("selected",)), tema.TEXTO)
        self.assertEqual(estilo.lookup("Treeview.Heading", "background"), tema.CABECERA_TABLA)
        for variante in ("principal", "secundaria", "peligro"):
            callback = Mock()
            boton = app.button(app, "Prueba", callback, variante=variante, registrar=False)
            fondo = boton.cget("fg_color")
            self.assertGreaterEqual(contraste(boton.cget("text_color"), fondo), 4.5)
            self.assertGreaterEqual(contraste(boton.cget("text_color"), boton.cget("hover_color")), 4.5)
            boton.configure(state="disabled")
            self.assertEqual(boton.cget("fg_color"), tema.FONDO_DESHABILITADO)
            boton.invoke()
            callback.assert_not_called()
            boton.configure(state="normal")
            self.assertEqual(boton.cget("fg_color"), fondo)
            boton.invoke()
            callback.assert_called_once()
            boton.destroy()
        self.servicio.store.recent.assert_called_once()
        self.procesamiento.return_value.procesar.assert_not_called()
        self.servicio.buscar.assert_not_called()

    def test_navegacion_lateral_conserva_instancias_filtros_filas_y_seleccion(self):
        app = self.app
        paginas = dict(app.tabs._paginas)
        portal = app.panels["INFOBRAS"]
        portal.term.delete(0, "end")
        portal.term.insert(0, "Filtro conservado")
        portal.results.insert("", "end", iid="obra", values=("1", "Obra", "2"))
        portal.results.selection_set("obra")
        app.estimacion_partidas.partidas["persistente"] = {"descripcion": "Partida conservada"}
        for _ in range(2):
            for nombre, boton in app.tabs.botones.items():
                boton.invoke()
                self.assertEqual(app.tabs.get(), nombre)
                self.assertEqual(app.tabs.titulo.cget("text"), nombre)
                self.assertIs(app.tabs.tab(nombre), paginas[nombre])
                activos = [n for n, b in app.tabs.botones.items() if b.cget("fg_color") == tema.NAVEGACION_ACTIVA]
                self.assertEqual(activos, [nombre])
        self.assertEqual(portal.term.get(), "Filtro conservado")
        self.assertEqual(portal.results.selection(), ("obra",))
        self.assertEqual(portal.results.item("obra", "values"), ("1", "Obra", "2"))
        self.assertEqual(len(app.tabs._paginas), 5)
        self.assertEqual(app.estimacion_partidas.partidas["persistente"]["descripcion"], "Partida conservada")
        self.procesamiento.return_value.listar.assert_called_once()
        self.servicio.store.recent.assert_called_once()

    def test_api_compatible_rechaza_destino_invalido_sin_perder_pagina(self):
        nav = self.app.tabs
        nav.set("Guardados")
        pagina = nav.tab("Guardados")
        with self.assertRaises(ValueError):
            nav.set("No existe")
        with self.assertRaises(ValueError):
            nav.add("Guardados")
        self.assertEqual(nav.get(), "Guardados")
        self.assertIs(nav.tab("Guardados"), pagina)
        nav.set("Guardados")
        self.assertIs(nav.tab("Guardados"), pagina)

    def test_recorridos_programaticos_actualizan_el_menu(self):
        app = self.app
        app.processing.ver_estimacion()
        self.assertEqual(app.tabs.get(), "Estimador")
        self.assertEqual(app.estimacion_partidas.master.select(), str(app.estimacion_partidas))
        app.estimacion_partidas.volver_partidas()
        self.assertEqual(app.tabs.get(), "Procesar PDFs")
        app.processing.volver_origen()
        self.assertEqual(app.tabs.get(), "Guardados")
        app.ir_a_recuperacion("Biblioteca")
        self.assertEqual(app.tabs.get(), "Procesar PDFs")
        self.procesamiento.return_value.procesar.assert_not_called()
        self.servicio.buscar.assert_not_called()

    def test_teclado_y_contraste_del_menu(self):
        nav = self.app.tabs
        self.app.deiconify()
        self.app.update()
        for nombre, boton in nav.botones.items():
            self.assertTrue(tk.Frame.bind(boton, "<Return>"))
            self.assertTrue(tk.Frame.bind(boton, "<space>"))
            self.assertTrue(tk.Frame.bind(boton, "<Up>"))
            self.assertTrue(tk.Frame.bind(boton, "<Down>"))
            self.assertEqual(str(boton.tk.call(boton._w, "cget", "-takefocus")), "1")
            tk.Frame.focus_force(boton)
            boton.event_generate("<Return>")
            self.app.update()
            self.assertEqual(nav.get(), nombre)
            self.assertGreaterEqual(contraste(boton.cget("text_color"), boton.cget("fg_color")), 4.5)
        self.assertGreaterEqual(contraste(tema.CONTRASTE, tema.MENU), 4.5)
        self.assertGreaterEqual(contraste(tema.CONTRASTE, tema.ENCABEZADO), 4.5)
        actual = nav.get()
        nav._mover_foco("INFOBRAS", 1)
        self.app.update()
        self.assertEqual(nav.get(), actual)
        self.assertEqual(self.app.focus_get(), nav.botones["SEACE"])

    def _verificar_geometria(self):
        app = self.app
        app.update()
        nav = app.tabs
        self.assertGreaterEqual(nav.menu.winfo_width(), tema.ANCHO_MENU)
        for nombre in nav.botones:
            nav.set(nombre)
            app.update()
            pagina = nav.tab(nombre)
            self.assertTrue(pagina.winfo_ismapped())
            self.assertTrue(nav.menu.winfo_ismapped())
            self.assertEqual([n for n, p in nav._paginas.items() if p.winfo_ismapped()], [nombre])
            for widget in (pagina, nav.botones[nombre], app.header, app.footer):
                x = widget.winfo_rootx() - app.winfo_rootx()
                y = widget.winfo_rooty() - app.winfo_rooty()
                self.assertGreaterEqual(x, 0, nombre)
                self.assertGreaterEqual(y, 0, nombre)
                self.assertLessEqual(x + widget.winfo_width(), app.winfo_width(), nombre)
                self.assertLessEqual(y + widget.winfo_height(), app.winfo_height(), nombre)
            if nombre in app.panels:
                portal = app.panels[nombre]
                for widget in (portal.term, portal.place, portal.consultar, portal.descargar,
                               portal.continuar, portal.exportar, portal.filtro_documentos):
                    with self.subTest(modulo=nombre, widget=str(widget)):
                        x = widget.winfo_rootx() - pagina.winfo_rootx()
                        y = widget.winfo_rooty() - pagina.winfo_rooty()
                        self.assertGreaterEqual(widget.winfo_width(), 75)
                        self.assertGreaterEqual(widget.winfo_height(), 30)
                        self.assertGreaterEqual(x, 0)
                        self.assertGreaterEqual(y, 0)
                        self.assertLessEqual(x + widget.winfo_width(), pagina.winfo_width())
                        self.assertLessEqual(y + widget.winfo_height(), pagina.winfo_height())

    def test_tablas_de_los_modulos_conservan_titulos_y_desplazamiento(self):
        app = self.app
        app.geometry(f"{tema.ANCHO_MINIMO}x{tema.ALTO_MINIMO}")
        app.deiconify()
        tablas = [app.history, app.processing.tabla, app.processing.resultados,
                  app.estimacion_partidas.tabla]
        for panel in app.panels.values():
            tablas.extend((panel.results, panel.documents))
        for nombre in app.tabs.botones:
            app.tabs.set(nombre)
            app.update()
            for tabla in tablas:
                if not tabla.winfo_ismapped():
                    continue
                estilo = tabla.cget("style") or "Treeview"
                fuente = tema.tkfont.Font(root=tabla, font=ttk.Style(tabla).lookup(f"{estilo}.Heading", "font"))
                ancho_total = 0
                for columna in tabla.cget("columns"):
                    titulo = tabla.heading(columna, "text")
                    self.assertTrue(titulo)
                    minimo = fuente.measure(titulo) + 20
                    self.assertGreaterEqual(tabla.column(columna, "width"), minimo, titulo)
                    self.assertGreaterEqual(tabla.column(columna, "minwidth"), minimo, titulo)
                    ancho_total += tabla.column(columna, "width")
                if ancho_total > tabla.winfo_width():
                    tabla.xview_moveto(1)
                    app.update()
                    self.assertGreater(tabla.xview()[0], 0)
                    self.assertAlmostEqual(tabla.xview()[1], 1)
                    tabla.xview_moveto(0)
        self.assertEqual(app.panels["SEACE"].results.heading("name", "text"),
                         "Descripci\u00f3n del procedimiento")

    def test_resolucion_minima(self):
        self.app.geometry(f"{tema.ANCHO_MINIMO}x{tema.ALTO_MINIMO}")
        self.app.deiconify()
        self._verificar_geometria()

    @unittest.skipUnless(__import__("sys").platform == "win32", "Maximizado de Windows")
    def test_ventana_maximizada_windows(self):
        self.app.deiconify()
        self.app.state("zoomed")
        self._verificar_geometria()
        self.assertEqual(self.app.state(), "zoomed")


if __name__ == "__main__":
    unittest.main()

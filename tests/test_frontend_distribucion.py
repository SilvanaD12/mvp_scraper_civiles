"""F02: distribucion, filtros persistentes y accesibilidad con escalado simulado."""

from unittest.mock import patch
from types import SimpleNamespace
import tkinter as tk
import unittest

import customtkinter as ctk
import test_frontend_tema as soporte
from sistema_costos.ui import tema
from sistema_costos.ui.distribucion import limites_pantalla, ajustar_limites_ventana, TextoAviso


class LimitesTest(unittest.TestCase):
    def test_minimo_e_inicial_caben_en_cada_resolucion_y_escalado(self):
        for ancho, alto in ((1366, 768), (1920, 1080)):
            for escala in (1, 1.25):
                with self.subTest(resolucion=(ancho, alto), escala=escala):
                    util = (ancho - 32, alto - 80)
                    minimo, inicial = limites_pantalla(*util, escala)
                    for tamano in (minimo, inicial):
                        self.assertLessEqual(tamano[0] * escala, util[0])
                        self.assertLessEqual(tamano[1] * escala, util[1])
                        self.assertGreater(tamano[0], 1000)
                        self.assertGreater(tamano[1], 500)


class DistribucionTest(unittest.TestCase):
    cerrar = soporte.PantallasTest.cerrar

    def setUp(self):
        soporte.PantallasTest.setUp(self)
        self.p = self.app.processing
        self.p.consulta.guardadas = False
        self.p.revision.describir_fuente.return_value = None
        self.p.actualizar_detalle()
        self.app.tabs.set("Procesar PDFs")
        self.app.deiconify()
        self.app.update()

    def dentro(self, widget, contenedor):
        self.assertTrue(widget.winfo_ismapped(), str(widget))
        x = widget.winfo_rootx() - contenedor.winfo_rootx()
        y = widget.winfo_rooty() - contenedor.winfo_rooty()
        self.assertGreaterEqual(x, -1, str(widget))
        self.assertGreaterEqual(y, -1, str(widget))
        self.assertLessEqual(x + widget.winfo_width(), contenedor.winfo_width() + 1, str(widget))
        self.assertLessEqual(y + widget.winfo_height(), contenedor.winfo_height() + 1, str(widget))

    def test_avanzados_conservan_valores_seleccion_y_marcas_al_cerrar(self):
        p = self.p
        campos = (p.filtro_obra, p.filtro_anio, p.filtro_lugar, p.filtro_diametro,
                  p.filtro_material, p.filtro_unidad)
        valores = ("Obra A", "2026", "Pataz", '2"', "PVC", "M")
        for entrada, valor in zip(campos, valores):
            entrada.insert(0, valor)
        p.resultados.insert("", "end", iid="p1", values=("dato",) * 12)
        p.consulta.filas = {"p1": dict(id="p1", descripcion="Partida", tipo_monto="precio_unitario",
                                      moneda="PEN", unidad="M", precio_unitario_texto="12.50")}
        p.resultados.selection_set("p1")
        p.consulta.marcados = {"p1"}
        p.consulta.actualizar.reset_mock()
        p.service.listar.reset_mock()
        self.assertEqual(p._resumir_avanzados(), 6)
        for _ in range(2):
            p.alternar_avanzados()
            self.app.update()
            self.assertTrue(p.filtros_avanzados.winfo_ismapped())
            p.alternar_avanzados()
            self.app.update()
            self.assertFalse(p.filtros_avanzados.winfo_ismapped())
            self.assertIn("6 activos", p.boton_avanzados.cget("text"))
        self.app.tabs.set("INFOBRAS")
        self.app.tabs.set("Procesar PDFs")
        self.assertEqual(tuple(c.get() for c in campos), valores)
        self.assertEqual(p.resultados.selection(), ("p1",))
        self.assertEqual(p.consulta.marcados, {"p1"})
        p.consulta.actualizar.assert_not_called()
        p.service.listar.assert_not_called()

    def test_avanzados_cerrados_se_aplican_y_limpiar_actualiza_indicador(self):
        p = self.p
        p.filtro_obra.insert(0, "Campamento")
        p.filtro_anio.insert(0, "2026")
        p.filtro_material.insert(0, "PVC")
        p.busqueda.insert(0, "Tuberia")
        self.assertFalse(p.filtros_avanzados.winfo_ismapped())
        p.consulta.actualizar.reset_mock()
        p.actualizar_resultados()
        p.consulta.actualizar.assert_called_once_with(
            guardadas=False, documento_id=None, solo_descripcion=True,
            termino="Tuberia", obra="Campamento", anio="2026", lugar="",
            diametro="", material="PVC", unidad="")
        self.assertIn("3 activos", p.boton_avanzados.cget("text"))
        p.limpiar_busqueda()
        self.assertEqual(p.boton_avanzados.cget("text"), "Avanzados (0)")
        self.assertEqual(p.filtro_obra.get(), "")
        self.assertEqual(p.filtro_anio.get(), "")
        self.assertEqual(p.filtro_material.get(), "")
        self.assertEqual(p.busqueda.get(), "")

    def test_panel_auxiliar_no_consume_altura_de_tabla_y_respeta_recuperacion(self):
        p = self.p
        alto = p.resultados.winfo_height()
        p.alternar_avanzados()
        self.app.update()
        self.assertEqual(p.resultados.winfo_height(), alto)
        p.cerrar_auxiliar()
        self.app.ir_a_recuperacion("Biblioteca")
        self.app.update()
        self.assertTrue(p.documentos_frame.winfo_ismapped())
        self.assertTrue(p.auxiliar.winfo_ismapped())
        self.assertEqual(p.resultados.winfo_height(), alto)
        p.cerrar_auxiliar()
        self.app.update()
        self.assertFalse(p.auxiliar.grid_info())
        self.assertEqual(p.resultados.winfo_height(), alto)

    def test_avisos_tecnicos_largos_se_conservan_y_son_solo_lectura(self):
        texto = "Aviso tecnico\n" + "Evidencia y limitaciones " * 250
        for aviso in (self.p.resumen, self.p.ayuda_acciones, self.app.panels["INFOBRAS"].scope):
            self.assertIsInstance(aviso, TextoAviso)
            aviso.configure(text=texto)
            self.assertEqual(aviso.cget("text"), texto)
            self.assertEqual(aviso.get("1.0", "end-1c"), texto)
            self.assertEqual(aviso.cget("state"), "disabled")
            self.assertEqual(aviso.cget("font").cget("size"), 13)

    def test_avanzados_se_abren_y_cierran_por_teclado(self):
        boton = self.p.boton_avanzados
        tk.Frame.focus_force(boton)
        boton.event_generate("<Return>")
        self.app.update()
        self.assertTrue(self.p.filtros_avanzados.winfo_ismapped())
        boton.event_generate("<space>")
        self.app.update()
        self.assertFalse(self.p.filtros_avanzados.winfo_ismapped())
        self.assertEqual(self.app.focus_get(), boton)

    def test_ficha_y_recorrido_se_abren_sin_recargar_ni_perder_seleccion(self):
        from sistema_costos.ui.references_app import set_text
        self.app.tabs.set("INFOBRAS")
        portal = self.app.panels["INFOBRAS"]
        portal.results.insert("", "end", iid="obra", values=("1", "Obra A", "2"))
        portal.results.selection_set("obra")
        contenido = "Monto publicado no es precio unitario. " * 100
        set_text(portal.info, contenido)
        portal.recorrido.configure(text="Revisa las columnas y la unidad antes de usar un precio.")
        for _ in range(2):
            portal.alternar_ficha()
            self.app.update()
            self.assertTrue(portal.ficha_frame.winfo_ismapped())
            portal.alternar_ficha()
            self.app.update()
            self.assertFalse(portal.ficha_frame.winfo_ismapped())
        self.assertEqual(portal.info.get("1.0", "end-1c"), contenido)
        self.assertEqual(portal.results.selection(), ("obra",))
        self.servicio.buscar.assert_not_called()

    def test_historial_equilibra_tabla_detalle_y_no_pierde_contenido(self):
        self.app.tabs.set("Guardados")
        self.app.update()
        tabla, detalle = self.app.history, self.app.history_text
        self.assertGreater(tabla.winfo_height(), detalle.winfo_height())
        self.assertGreaterEqual(detalle.winfo_height(), 90)
        self.dentro(tabla, self.app.tabs.tab("Guardados"))
        self.dentro(detalle, self.app.tabs.tab("Guardados"))
        contenido = "Detalle guardado " * 300
        from sistema_costos.ui.references_app import set_text
        set_text(detalle, contenido)
        self.app.tabs.set("SEACE")
        self.app.tabs.set("Guardados")
        self.assertEqual(detalle.get("1.0", "end-1c"), contenido)

    def test_resoluciones_y_escalados_con_controles_y_tablas_visibles(self):
        app, p = self.app, self.p
        widget_previo = ctk.ScalingTracker.widget_scaling
        ventana_previa = ctk.ScalingTracker.window_scaling
        dpi = ctk.ScalingTracker.window_dpi_scaling_dict[app]
        tk_previo = float(app.tk.call("tk", "scaling"))
        try:
            for ancho, alto in ((1366, 768), (1920, 1080)):
                for escala in (1, 1.25):
                    with self.subTest(resolucion=(ancho, alto), escala=escala), patch(
                            "sistema_costos.ui.distribucion.area_cliente_disponible",
                            return_value=(ancho - 32, alto - 80)):
                        ctk.set_widget_scaling(escala / dpi)
                        ctk.set_window_scaling(escala / dpi)
                        app.tk.call("tk", "scaling", escala * 96 / 72)
                        ajustar_limites_ventana(app, inicial=True)
                        app.update()
                        minimo = tuple(map(int, app.tk.call("wm", "minsize", app._w)))
                        self.assertLessEqual(minimo[0], ancho - 32)
                        self.assertLessEqual(minimo[1], alto - 80)
                        self.assertLessEqual(app.winfo_width(), ancho - 32 + 1)
                        self.assertLessEqual(app.winfo_height(), alto - 80 + 1)
                        app.tabs.set("Procesar PDFs")
                        p.cerrar_auxiliar()
                        app.update()
                        pagina = app.tabs.tab("Procesar PDFs")
                        for guardadas in (False, True):
                            p.consulta.guardadas = guardadas
                            p.consulta.filas = {"p1": dict(id="p1", descripcion="Partida", moneda="PEN", unidad="M",
                                precio_unitario_texto="12.50", tipo_monto="precio_unitario")}
                            p.consulta.marcados = {"p1"} if not guardadas else set()
                            if not p.resultados.exists("p1"):
                                p.resultados.insert("", "end", iid="p1", values=("dato",) * 12)
                            p.resultados.selection_set("p1")
                            p.actualizar_acciones()
                            app.update()
                            for widget in (p.vista, p.ambito, p.busqueda, p.boton_buscar, p.boton_limpiar,
                                           p.boton_avanzados, p.boton_cotejar, p.boton_agregar_comparacion,
                                           p.boton_comparacion, p.boton_vaciar_comparacion,
                                           p.boton_estimar if guardadas else p.boton_guardar):
                                self.dentro(widget, pagina)
                            self.assertGreaterEqual(p.resultados.winfo_height(), 110 * escala)
                        self.assertFalse(p.filtros_avanzados.winfo_ismapped())
                        for aviso in (p.resumen, p.ayuda_acciones, p.contador):
                            fuente = tk.font.Font(root=aviso, font=aviso._textbox.cget("font"))
                            self.assertGreaterEqual(aviso._textbox.winfo_height(), fuente.metrics("linespace"))
                        for nombre in ("INFOBRAS", "SEACE"):
                            app.tabs.set(nombre)
                            app.update()
                            portal = app.panels[nombre]
                            pagina = app.tabs.tab(nombre)
                            for widget in (portal.term, portal.place, portal.buscar, portal.limpiar,
                                           portal.results, portal.documents, portal.consultar, portal.descargar,
                                           portal.continuar, portal.exportar, portal.filtro_documentos,
                                           portal.guia_documentos, portal.boton_ficha):
                                self.dentro(widget, pagina)
                            self.assertGreaterEqual(portal.results.winfo_height(), 90 * escala)
                            self.assertGreaterEqual(portal.documents.winfo_height(), 90 * escala)
                            self.assertLess(abs(portal.results.winfo_height() - portal.documents.winfo_height()), 3)
                        app.tabs.set("Guardados")
                        app.update()
                        pagina = app.tabs.tab("Guardados")
                        for widget in (app.history, app.history_text, app.reabrir,
                                       app.procesar_guardado, app.eliminar_guardado):
                            self.dentro(widget, pagina)
                        self.assertGreaterEqual(app.history.winfo_height(), 100 * escala)
                        self.assertGreaterEqual(app.history_text.winfo_height(), 45 * escala)
        finally:
            app.tk.call("tk", "scaling", tk_previo)
            ctk.set_widget_scaling(widget_previo)
            ctk.set_window_scaling(ventana_previa)


if __name__ == "__main__":
    unittest.main()

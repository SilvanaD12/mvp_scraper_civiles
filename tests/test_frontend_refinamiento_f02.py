"""Refinamiento F02: separador, agrupacion de acciones y mensajes legibles."""

import tkinter as tk
from unittest.mock import patch
from types import SimpleNamespace
import unittest

import test_frontend_distribucion as soporte


class RefinamientoTest(unittest.TestCase):
    setUp = soporte.DistribucionTest.setUp
    cerrar = soporte.DistribucionTest.cerrar
    dentro = soporte.DistribucionTest.dentro

    def test_proporcion_inicial_y_acciones_bajo_su_tabla(self):
        for nombre in ("INFOBRAS", "SEACE"):
            with self.subTest(modulo=nombre):
                self.app.tabs.set(nombre)
                self.app.update()
                portal = self.app.panels[nombre]
                ancho = portal.separador.winfo_width() - 10
                self.assertAlmostEqual(portal.separador.sash_coord(0)[0] / ancho, .6, delta=.035)
                for control in portal.acciones_resultados._controles:
                    self.dentro(control, portal.zona_resultados)
                    self.assertGreaterEqual(control.winfo_rooty(), portal.results.winfo_rooty() + portal.results.winfo_height())
                for control in (portal.descargar, portal.continuar, portal.exportar, portal.filtro_documentos):
                    self.assertIs(control.master, portal.acciones_documentos)
                    self.dentro(control, portal.zona_documentos)
                    self.assertGreaterEqual(control.winfo_rooty(), portal.documents.winfo_rooty() + portal.documents.winfo_height())
                self.assertIs(portal.consultar.master, portal.acciones_resultados)
                self.assertIs(portal.boton_ficha.master, portal.acciones_resultados)
                self.dentro(portal.guia_documentos, self.app.tabs.tab(nombre))

    def test_arrastrar_separador_conserva_datos_y_proporcion_al_redimensionar(self):
        self.app.tabs.set("INFOBRAS")
        self.app.update()
        portal = self.app.panels["INFOBRAS"]
        portal.results.insert("", "end", iid="obra", values=("1", "Obra", "2"))
        portal.results.selection_set("obra")
        portal.documents.insert("", "end", iid="doc", values=("1", "Fuente.pdf", "Revisar", "PDF", "2026"))
        portal.documents.selection_set("doc")
        separador = portal.separador
        anterior = separador.sash_coord(0)[0]
        y = separador.winfo_height() // 2
        self.assertTrue(separador.identify(anterior + 3, y))
        rx, ry = separador.winfo_rootx(), separador.winfo_rooty()
        separador.event_generate("<Button-1>", x=anterior + 3, y=y, rootx=rx + anterior + 3, rooty=ry + y)
        separador.event_generate("<B1-Motion>", x=anterior - 70, y=y, rootx=rx + anterior - 70, rooty=ry + y, state=256)
        separador.event_generate("<ButtonRelease-1>", x=anterior - 70, y=y, rootx=rx + anterior - 70, rooty=ry + y)
        self.app.update()
        self.assertLess(separador.sash_coord(0)[0], anterior - 25)
        proporcion = separador.proporcion
        self.app.geometry("1320x800")
        self.app.update()
        self.assertAlmostEqual(separador.sash_coord(0)[0] / (separador.winfo_width() - 10), proporcion, delta=.035)
        self.assertEqual(portal.results.selection(), ("obra",))
        self.assertEqual(portal.documents.selection(), ("doc",))
        self.assertTrue(portal.results.exists("obra"))
        self.assertTrue(portal.documents.exists("doc"))
        self.servicio.buscar.assert_not_called()

    def test_ficha_y_guia_siguen_disponibles_sin_consultar_portal(self):
        self.app.tabs.set("SEACE")
        portal = self.app.panels["SEACE"]
        portal.boton_ficha.invoke()
        self.app.update()
        self.assertTrue(portal.ficha_frame.winfo_ismapped())
        with patch.object(self.app, "notice") as aviso:
            portal.guia_documentos.cget("command")("APU")
            self.assertIn("APU", aviso.call_args.args[0])
        portal.boton_ficha.invoke()
        self.app.update()
        self.assertFalse(portal.ficha_frame.winfo_ismapped())
        self.servicio.buscar.assert_not_called()

    def test_mensajes_cortos_usan_ancho_completo_y_no_necesitan_barras(self):
        p = self.p
        p.contador.configure(text="Resultados: 2. Datos guardados.")
        p.resumen.configure(text="Obra A, fuente registrada.\nSelecciona una partida para continuar.")
        p.ayuda_acciones.configure(text="Comprueba el precio y la unidad en el PDF.\nEste valor requiere revision tecnica.")
        for nombre, aviso in (("Resultados", p.contador), ("Contexto", p.resumen), ("Avisos", p.ayuda_acciones)):
            p.mostrar_mensaje(nombre)
            self.app.update()
            aviso._check_if_scrollbars_needed()
            self.app.update()
            self.assertEqual(p.mensaje_visible, nombre)
            self.assertGreaterEqual(aviso.winfo_width(), p.winfo_width() - 4)
            self.assertGreaterEqual(aviso.winfo_height(), 50 * p._get_widget_scaling())
            self.assertEqual(aviso._textbox.yview(), (0., 1.))
            self.assertFalse(aviso._y_scrollbar.winfo_ismapped())
            self.assertFalse(aviso._x_scrollbar.winfo_ismapped())
            self.assertEqual(aviso.cget("state"), "disabled")
            self.assertEqual(aviso.cget("font").cget("size"), 13)

    def test_ampliar_avisos_conserva_advertencias_y_acciones(self):
        p = self.p
        texto = "No usar montos generales como precio unitario.\n" * 80
        p.ayuda_acciones.configure(text=texto)
        self.app.update()
        self.assertEqual(p.mensaje_visible, "Avisos")
        altura = p.estado_frame.winfo_height()
        p.boton_ampliar_avisos.invoke()
        self.app.update()
        self.assertGreater(p.estado_frame.winfo_height(), altura)
        self.assertEqual(p.ayuda_acciones.get("1.0", "end-1c"), texto)
        for control in (p.boton_cotejar, p.boton_agregar_comparacion,
                        p.boton_comparacion, p.boton_avanzados, p.boton_procesar):
            self.dentro(control, self.app.tabs.tab("Procesar PDFs"))
        p.boton_ampliar_avisos.invoke()
        self.app.update()
        self.assertEqual(p.estado_frame.winfo_height(), altura)
        self.assertEqual(p.ayuda_acciones.get("1.0", "end-1c"), texto)

    def test_progreso_ajusta_lineas_y_restaura_el_contexto_original(self):
        p = self.p
        p.app.busy = True
        p._estado_progreso = SimpleNamespace(texto="Procesando pagina y conservando la evidencia de la fuente.", fraccion=.5)
        p.mostrar_progreso()
        self.app.update()
        self.assertEqual(p.mensaje_visible, "Contexto")
        self.assertTrue(p.progreso_texto.winfo_ismapped())
        self.assertFalse(p.resumen.winfo_ismapped())
        self.assertEqual(p.progreso_texto.cget("wrap"), "word")
        self.assertEqual(p.progreso_texto.get("1.0", "end-1c"), p._estado_progreso.texto)
        p.app.busy = False
        p.resumen.configure(text="Contexto de la fuente conservado.")
        self.app.update()
        self.assertTrue(p.resumen.winfo_ismapped())
        self.assertFalse(p.progreso_texto.winfo_ismapped())
        self.assertEqual(p.resumen.cget("text"), "Contexto de la fuente conservado.")


if __name__ == "__main__":
    unittest.main()

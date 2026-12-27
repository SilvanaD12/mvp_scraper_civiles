"""Regresiones del PR 27: mensajes prioritarios y progreso visible en F02."""

from unittest.mock import patch
from tkinter import font as tkfont
import unittest

import customtkinter as ctk
import test_frontend_distribucion as soporte
from sistema_costos.ui.distribucion import ajustar_limites_ventana
from sistema_costos.ui.progreso_pdf import EstadoProgresoPDF


class MensajesF02Test(unittest.TestCase):
    setUp = soporte.DistribucionTest.setUp
    cerrar = soporte.DistribucionTest.cerrar
    dentro = soporte.DistribucionTest.dentro

    def verificar_seccion(self, nombre):
        self.app.update()
        self.assertEqual(self.p.mensaje_visible, nombre)
        self.assertEqual(self.p.selector_mensajes.get(), nombre)
        # Todas las vistas comparten celda; estar mapeada no basta: debe estar encima.
        superior = self.p.estado_frame.tk.call("winfo", "children", self.p.estado_frame._w)[-1]
        self.assertEqual(str(superior), str(self.p._vistas_mensajes[nombre]))

    def test_mensaje_importante_se_muestra_desde_cualquier_seccion(self):
        p = self.p
        tecnico = "Coteja la moneda, la unidad y la evidencia antes de estimar."
        p.ayuda_acciones.configure(text=tecnico)
        for seccion in ("Contexto", "Avisos", "Resultados"):
            p.mostrar_mensaje(seccion)
            p.mensaje("La operacion requiere revisar los datos ingresados.")
            self.verificar_seccion("Resultados")
            self.assertIn("revisar los datos", p.contador.get("1.0", "end-1c"))
            self.assertEqual(p.ayuda_acciones.get("1.0", "end-1c"), tecnico)
        p.mostrar_mensaje("Avisos")
        self.verificar_seccion("Avisos")

    def test_validacion_de_filtros_es_visible_y_conserva_resultados_anteriores(self):
        p = self.p
        p.resultados.insert("", "end", iid="anterior", values=("dato",) * 12)
        p.filtro_anio.insert(0, "23")
        p.consulta.actualizar.side_effect = ValueError("El anio debe tener cuatro digitos.")
        for seccion in ("Contexto", "Avisos"):
            with self.subTest(seccion=seccion):
                p.mostrar_mensaje(seccion)
                p.actualizar_resultados()
                self.verificar_seccion("Resultados")
                self.assertIn("cuatro digitos", p.contador.get("1.0", "end-1c"))
                self.assertTrue(p.resultados.exists("anterior"))
                self.assertEqual(p.filtro_anio.get(), "23")

    def test_error_de_guardado_se_muestra_sin_reintentar(self):
        p = self.p
        p.consulta.marcados = {"p1"}
        p.consulta.guardar.side_effect = RuntimeError("No se pudieron guardar los datos.")
        p.mostrar_mensaje("Contexto")
        p.guardar()
        self.verificar_seccion("Resultados")
        self.assertIn("No se pudieron guardar", p.contador.get("1.0", "end-1c"))
        p.consulta.guardar.assert_called_once()
        self.assertEqual(p.consulta.marcados, {"p1"})

    def test_confirmaciones_de_guardado_y_cancelacion_son_visibles(self):
        p = self.p
        p.consulta.marcados = {"p1"}
        p.consulta.guardar.return_value = 2
        with patch.object(p, "actualizar_resultados") as actualizar:
            p.mostrar_mensaje("Avisos")
            p.guardar()
            actualizar.assert_called_once()
        self.verificar_seccion("Resultados")
        self.assertIn("2 datos nuevos guardados", p.contador.get("1.0", "end-1c"))
        p.mostrar_mensaje("Contexto")
        p.cancelar()
        self.verificar_seccion("Resultados")
        self.assertIn("cancelada", p.contador.get("1.0", "end-1c"))

    def test_contadores_normales_no_cambian_la_seccion_elegida(self):
        p = self.p
        for seccion in ("Contexto", "Avisos", "Resultados"):
            with self.subTest(seccion=seccion):
                p.mostrar_mensaje(seccion)
                p.contar()
                self.verificar_seccion(seccion)
                p.actualizar_resultados()
                self.verificar_seccion(seccion)
                self.assertIn("Resultados:", p.contador.get("1.0", "end-1c"))

    def test_avisos_tecnicos_nuevos_son_accesibles_sin_robar_foco_al_repetirse(self):
        p = self.p
        texto = "Precio pendiente de revision tecnica."
        p.ayuda_acciones.configure(text=texto)
        self.verificar_seccion("Avisos")
        p.mostrar_mensaje("Contexto")
        p.ayuda_acciones.configure(text=texto)
        self.verificar_seccion("Contexto")
        self.assertEqual(p.ayuda_acciones.get("1.0", "end-1c"), texto)
        p.ayuda_acciones.configure(text="El monto general no es un precio unitario.")
        self.verificar_seccion("Avisos")
        p.mostrar_mensaje("Resultados")
        p.ayuda_acciones.configure(text="")
        self.verificar_seccion("Resultados")

    def verificar_componentes_progreso(self):
        p = self.p
        self.verificar_seccion("Contexto")
        self.dentro(p.progreso_texto, p.contexto_frame)
        self.dentro(p.progreso_barra, p.contexto_frame)
        self.assertGreater(p.progreso_barra.winfo_height(), 0)
        self.assertGreater(p.progreso_barra.winfo_width(), 100)
        self.assertLessEqual(p.progreso_texto.winfo_rooty() + p.progreso_texto.winfo_height(),
                             p.progreso_barra.winfo_rooty())
        fuente = tkfont.Font(root=p.progreso_texto, font=p.progreso_texto._textbox.cget("font"))
        self.assertGreaterEqual(p.progreso_texto._textbox.winfo_height(), fuente.metrics("linespace"))
        self.assertEqual(p.progreso_texto.cget("wrap"), "word")
        self.assertEqual(p.progreso_texto.get("1.0", "end-1c"), p._estado_progreso.texto)

    def test_progreso_real_visible_en_compacto_ampliado_y_ambos_escalados(self):
        p, app = self.p, self.app
        escala_widget = ctk.ScalingTracker.widget_scaling
        escala_ventana = ctk.ScalingTracker.window_scaling
        dpi = ctk.ScalingTracker.window_dpi_scaling_dict[app]
        escala_tk = float(app.tk.call("tk", "scaling"))
        try:
            for escala in (1, 1.25):
                with patch("sistema_costos.ui.distribucion.area_cliente_disponible", return_value=(1334, 688)):
                    ctk.set_widget_scaling(escala / dpi)
                    ctk.set_window_scaling(escala / dpi)
                    app.tk.call("tk", "scaling", escala * 96 / 72)
                    ajustar_limites_ventana(app, inicial=True)
                    app.update()
                    p.app.busy = True
                    p._estado_progreso = EstadoProgresoPDF()
                    for alto in (56, 120):
                        with self.subTest(escala=escala, alto=alto):
                            if p.estado_frame.cget("height") != alto:
                                p.alternar_altura_avisos()
                            for pagina in (2, 5):
                                p._estado_progreso.actualizar(dict(etapa="pagina_completa", pagina=pagina, total_paginas=7))
                                p.mostrar_progreso()
                                self.verificar_componentes_progreso()
                                self.assertEqual(p.progreso_barra.cget("mode"), "determinate")
                                self.assertAlmostEqual(p.progreso_barra.get(), pagina / 7)
                                self.assertAlmostEqual(p._estado_progreso.fraccion, pagina / 7)
                            self.dentro(p.boton_cotejar, app.tabs.tab("Procesar PDFs"))
                            self.dentro(p.boton_avanzados, app.tabs.tab("Procesar PDFs"))
        finally:
            p.app.busy = False
            app.tk.call("tk", "scaling", escala_tk)
            ctk.set_widget_scaling(escala_widget)
            ctk.set_window_scaling(escala_ventana)

    def test_progreso_sin_total_no_inventa_porcentaje_y_se_limpia(self):
        p = self.p
        p._estado_progreso = EstadoProgresoPDF()
        p.mostrar_progreso()
        self.verificar_componentes_progreso()
        self.assertIsNone(p._estado_progreso.fraccion)
        self.assertNotIn("%", p.progreso_texto.get("1.0", "end-1c"))
        self.assertEqual(p.progreso_barra.cget("mode"), "indeterminate")
        p.app.busy = False
        p.limpiar_progreso()
        self.app.update()
        self.assertFalse(p.progreso_barra.winfo_ismapped())
        self.assertFalse(p.progreso_texto.winfo_ismapped())
        self.assertTrue(p.resumen.winfo_ismapped())


if __name__ == "__main__":
    unittest.main()

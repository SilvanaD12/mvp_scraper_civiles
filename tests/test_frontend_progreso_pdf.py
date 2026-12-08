"""Progreso por eventos del servicio y entrega a la interfaz por una cola."""
from pathlib import Path
from queue import Empty, Queue
from threading import Thread
from types import SimpleNamespace
from unittest.mock import Mock
import ast
import unittest

from sistema_costos.ui.progreso_pdf import EstadoProgresoPDF


class EstadoProgresoTest(unittest.TestCase):
    def setUp(self):
        self.estado = EstadoProgresoPDF()

    def test_inicio_no_inventa_un_porcentaje(self):
        self.assertIsNone(self.estado.fraccion)
        self.assertFalse(self.estado.terminado)

    def test_leer_primera_pagina_no_la_cuenta_como_terminada(self):
        self.estado.actualizar(dict(etapa='lectura', pagina=1, total_paginas=5))
        self.assertEqual(self.estado.fraccion, 0)
        self.assertIn('página 1 de 5', self.estado.texto)
        self.assertIn('0/5', self.estado.texto)

    def test_ocr_de_la_ultima_pagina_no_muestra_todas_completadas(self):
        self.estado.actualizar(dict(etapa='ocr', pagina=5, total_paginas=5))
        self.assertEqual(self.estado.fraccion, .8)
        self.assertIn('Aplicando OCR', self.estado.texto)

    def test_pagina_completa_actualiza_avance_real(self):
        self.estado.actualizar(dict(etapa='pagina_completa', pagina=3, total_paginas=5))
        self.assertEqual(self.estado.fraccion, .6)
        self.assertIn('60%', self.estado.texto)

    def test_ultima_pagina_no_declara_guardado_ni_fin_de_operacion(self):
        self.estado.actualizar(dict(etapa='pagina_completa', pagina=5, total_paginas=5))
        self.assertEqual(self.estado.fraccion, 1)
        self.assertFalse(self.estado.terminado)
        self.assertIn('esperando el resultado', self.estado.texto)

    def test_total_ausente_o_incoherente_no_genera_porcentaje(self):
        for pagina, total in [(1, None), (1, 0), (8, 3), (-1, 3), (True, 3), (1, '5')]:
            self.estado.actualizar(dict(etapa='lectura', pagina=pagina, total_paginas=total))
            self.assertIsNone(self.estado.fraccion)
            self.assertIn('no disponible', self.estado.texto)

    def test_cache_no_se_presenta_como_paginas_extraidas(self):
        self.estado.actualizar(dict(etapa='cache', total_paginas=20))
        self.assertIsNone(self.estado.fraccion)
        self.assertIn('sin repetir la extracción', self.estado.texto)
        self.assertFalse(self.estado.terminado)

    def test_guardado_aun_espera_el_resumen(self):
        self.estado.actualizar(dict(etapa='guardado', candidatos=0))
        self.assertIsNone(self.estado.fraccion)
        self.assertIn('Resultados guardados', self.estado.texto)
        self.assertFalse(self.estado.terminado)

    def test_lote_aclara_pdf_actual_y_reinicia_paginas_del_siguiente(self):
        e = EstadoProgresoPDF(lote=True)
        e.actualizar(dict(etapa='pagina_completa', pagina=2, total_paginas=2))
        e.actualizar(dict(etapa='guardado'))
        e.actualizar(dict(etapa='lectura', pagina=1, total_paginas=7))
        self.assertEqual(e.fraccion, 0)
        self.assertIn('PDF actual del archivo comprimido', e.texto)
        self.assertIn('1 de 7', e.texto)

    def test_fin_con_ocr_incompleto_conserva_advertencia(self):
        self.estado.actualizar(dict(etapa='fin', resultado={'ocr_incompleto': True}))
        self.assertTrue(self.estado.terminado)
        self.assertIn('OCR incompleto', self.estado.texto)
        self.assertIsNone(self.estado.fraccion)

    def test_fin_cache_no_afirma_nueva_lectura(self):
        self.estado.actualizar(dict(etapa='fin', resultado={'desde_cache': True}))
        self.assertIn('sin repetir la extracción', self.estado.texto)
        self.assertTrue(self.estado.terminado)

    def test_fin_lote_no_presenta_porcentaje_global_inventado(self):
        self.estado.actualizar(dict(etapa='fin', resultado={'lote': {'documentos_procesados': 2}}))
        self.assertIn('2 PDFs', self.estado.texto)
        self.assertIsNone(self.estado.fraccion)

    def test_error_no_queda_como_procesamiento_exitoso(self):
        self.estado.actualizar(dict(etapa='error'))
        self.assertTrue(self.estado.terminado)
        self.assertIn('No se completó', self.estado.texto)
        anterior = self.estado.texto
        self.estado.actualizar(dict(etapa='pagina_completa', pagina=5, total_paginas=5))
        self.assertEqual(self.estado.texto, anterior)


class CanalProgresoTest(unittest.TestCase):
    def setUp(self):
        ruta = Path(__file__).resolve().parents[1] / 'sistema_costos/ui/procesamiento_panel.py'
        nodos = []
        for n in ast.parse(ruta.read_text(encoding='utf-8')).body:
            if isinstance(n, ast.ClassDef) and n.name == 'ProcesamientoPanel':
                n.bases = [ast.Name(id='object', ctx=ast.Load())]
                nodos.append(n)
        entorno = {'Queue': Queue, 'Empty': Empty, 'EstadoProgresoPDF': EstadoProgresoPDF}
        exec(compile(ast.fix_missing_locations(ast.Module(body=nodos, type_ignores=[])), str(ruta), 'exec'), entorno)
        self.p = p = object.__new__(entorno['ProcesamientoPanel'])
        p.app = SimpleNamespace(busy=False, run_task=Mock())
        p.after, p.completado = Mock(), Mock()
        p.progreso_texto, p.progreso_barra = Mock(), Mock()

    def test_eventos_del_hilo_no_tocan_widgets_hasta_revisar_la_cola(self):
        p = self.p
        def trabajo(informar):
            informar(dict(etapa='ocr', pagina=2, total_paginas=4))
            return {'desde_cache': False}
        p.ejecutar_procesamiento('PDF', trabajo)
        ejecutar = p.app.run_task.call_args.args[1]
        p.progreso_texto.reset_mock()
        p.progreso_barra.reset_mock()
        hilo = Thread(target=ejecutar)
        hilo.start()
        hilo.join(timeout=5)
        self.assertFalse(hilo.is_alive())
        p.progreso_texto.configure.assert_not_called()
        p.progreso_barra.set.assert_not_called()
        p.revisar_progreso(p._operacion_progreso)
        self.assertIn('terminada', p.progreso_texto.configure.call_args.kwargs['text'])
        self.assertTrue(p._estado_progreso.terminado)
        self.assertEqual(p.after.call_count, 1)

    def test_error_del_trabajo_se_propaga_y_finaliza_el_indicador(self):
        p = self.p
        def fallo(informar):
            raise ValueError('PDF protegido')
        p.ejecutar_procesamiento('PDF', fallo)
        with self.assertRaisesRegex(ValueError, 'PDF protegido'):
            p.app.run_task.call_args.args[1]()
        p.revisar_progreso(p._operacion_progreso)
        self.assertTrue(p._estado_progreso.terminado)
        self.assertIn('No se completó', p.progreso_texto.configure.call_args.kwargs['text'])

    def test_pagina_en_curso_actualiza_barra_sin_marcar_fin(self):
        p = self.p
        p.ejecutar_procesamiento('PDF', Mock())
        p._canal_progreso.put(dict(etapa='pagina_completa', pagina=2, total_paginas=4))
        p.revisar_progreso(p._operacion_progreso)
        p.progreso_barra.set.assert_called_with(.5)
        self.assertFalse(p._estado_progreso.terminado)
        self.assertEqual(p.after.call_count, 2)

    def test_lectura_atrasada_de_otra_operacion_no_cambia_la_actual(self):
        p = self.p
        p.ejecutar_procesamiento('PDF A', Mock())
        anterior = p._operacion_progreso
        p.ejecutar_procesamiento('PDF B', Mock())
        p.progreso_texto.reset_mock()
        p.revisar_progreso(anterior)
        p.progreso_texto.configure.assert_not_called()
        self.assertFalse(p._estado_progreso.terminado)

    def test_consulta_limpia_el_indicador_de_la_lectura_anterior(self):
        p = self.p
        p.ejecutar_procesamiento('PDF', Mock())
        anterior = p._operacion_progreso
        p.limpiar_progreso()
        self.assertIsNone(p._operacion_progreso)
        p.progreso_texto.configure.assert_called_with(text='')
        p.progreso_texto.reset_mock()
        p.revisar_progreso(anterior)
        p.progreso_texto.configure.assert_not_called()

    def test_trabajo_en_curso_impide_iniciar_otra_operacion(self):
        p = self.p
        p.app.busy = True
        p.ejecutar_procesamiento('PDF', Mock())
        p.app.run_task.assert_not_called()
        p.after.assert_not_called()


if __name__ == '__main__':
    unittest.main()

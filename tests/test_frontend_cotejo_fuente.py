"""Cotejo de la página exacta y acceso de solo lectura desde ambas vistas."""
import ast
import copy
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import Mock

import test_frontend_tipos_monto as tipos_test
from sistema_costos.ui.cotejo_partida import contexto_pagina, etiqueta_metodo
from sistema_costos.ui.detalle_partida import dato_detalle


def fila(**cambios):
    return {**dict(id='p1', documento_id='d1', pagina=13, descripcion='Tubería PVC',
                   texto_evidencia='PVC | M | 63.08', unidad='M', moneda='PEN',
                   precio_unitario_texto='63.08', tipo_monto='precio_unitario', estado='pendiente'), **cambios}


def pagina(**cambios):
    return {**dict(documento_id='d1', pagina=13, texto='Encabezado\nPVC M 63.08',
                   texto_pdf='Encabezado digital\nPVC M 63.08', texto_ocr='OCR original', metodo='mixto'), **cambios}


class ContextoPaginaTest(unittest.TestCase):
    def test_consulta_documento_de_la_fila_y_pagina_exacta(self):
        consulta = Mock(return_value=[pagina(pagina=1, texto='Otra página'), pagina()])
        contexto = contexto_pagina(fila(), consulta)
        consulta.assert_called_once_with('d1')
        self.assertEqual(contexto['texto'], pagina()['texto'])

    def test_pagina_de_otro_documento_no_se_usa_como_contexto(self):
        contexto = contexto_pagina(fila(), Mock(return_value=[pagina(documento_id='d2')]))
        self.assertIsNone(contexto['texto'])
        self.assertIn('No hay texto de esta página', contexto['aviso'])

    def test_no_se_elige_la_primera_pagina_si_falta_la_referencia(self):
        contexto = contexto_pagina(fila(), Mock(return_value=[pagina(pagina=1)]))
        self.assertIsNone(contexto['texto'])
        self.assertIn('No hay texto de esta página', contexto['aviso'])

    def test_referencia_invalida_no_consulta_ni_infiere_pagina(self):
        for cambio in [dict(documento_id=None), dict(pagina=None), dict(pagina=0), dict(pagina=True), dict(pagina='13')]:
            consulta = Mock()
            contexto = contexto_pagina(fila(**cambio), consulta)
            consulta.assert_not_called()
            self.assertIn('referencia válida', contexto['aviso'])

    def test_error_de_consulta_no_se_confunde_con_ausencia_de_texto(self):
        contexto = contexto_pagina(fila(), Mock(side_effect=RuntimeError('Base no disponible')))
        self.assertIn('No se pudo consultar', contexto['aviso'])
        self.assertIn('Base no disponible', contexto['aviso'])
        self.assertIn('evidencia de la fila sigue disponible', contexto['aviso'])

    def test_textos_digital_ocr_y_combinado_se_conservan_literalmente(self):
        registro = pagina(texto='  A | B\n1 | 2\n', texto_pdf=' Digital\n  fila ', texto_ocr=' OCR\n  fila ')
        antes = copy.deepcopy(registro)
        contexto = contexto_pagina(fila(), Mock(return_value=[registro]))
        for campo in ['texto', 'texto_pdf', 'texto_ocr', 'metodo']:
            self.assertEqual(contexto[campo], registro[campo])
        self.assertEqual(registro, antes)

    def test_registro_antiguo_no_inventa_capas_separadas(self):
        contexto = contexto_pagina(fila(), Mock(return_value=[dict(documento_id='d1', pagina=13, texto='Texto antiguo')]))
        self.assertEqual(contexto['texto'], 'Texto antiguo')
        self.assertIsNone(contexto['texto_pdf'])
        self.assertIsNone(contexto['texto_ocr'])
        self.assertEqual(etiqueta_metodo(contexto['metodo']), 'Sin registrar')

    def test_pagina_sin_texto_senala_limite_sin_repetir_lectura(self):
        contexto = contexto_pagina(fila(), Mock(return_value=[pagina(texto='  ', texto_pdf=None, texto_ocr=None)]))
        self.assertIn('no tiene texto', contexto['aviso'])

    def test_hallazgo_historico_advierte_sobre_version_del_contexto(self):
        contexto = contexto_pagina(fila(vigente=0), Mock(return_value=[pagina()]))
        self.assertIn('extracción anterior', contexto['aviso'])
        self.assertIn('extracción más reciente', contexto['aviso'])

    def test_cotejo_no_modifica_partida_ni_su_calculo(self):
        dato = fila(metrado=Decimal('10'), precio=Decimal('63.08'), parcial=Decimal('630.80'))
        antes = copy.deepcopy(dato)
        contexto_pagina(dato, Mock(return_value=[pagina()]))
        self.assertEqual(dato, antes)

    def test_etiquetas_de_metodo_no_se_deducen_del_texto(self):
        for metodo, etiqueta in [('texto_pdf', 'Texto digital'), ('ocr', 'OCR'), ('mixto', 'Texto digital y OCR'),
                                  ('sin_texto', 'Sin texto recuperado'), (None, 'Sin registrar'), ('otro', 'No reconocido: otro')]:
            self.assertEqual(etiqueta_metodo(metodo), etiqueta)


class EntradaCotejoTest(unittest.TestCase):
    def setUp(self):
        self.dialogo = Mock()
        self.app = SimpleNamespace(busy=False, notice=Mock(), wait_window=Mock())
        self.service = SimpleNamespace(paginas=Mock(return_value=[pagina()]), procesar=Mock())
        self.app.processing = SimpleNamespace(service=self.service)
        self.revision = SimpleNamespace(describir_fuente=Mock(return_value=SimpleNamespace(disponible=False)))

    def panel(self, dato=None):
        clase = tipos_test.cargar('procesamiento_panel.py', 'ProcesamientoPanel', DialogoCotejo=self.dialogo)
        p = object.__new__(clase)
        p.app, p.service, p.revision = self.app, self.service, self.revision
        p.resultados = Mock(selection=Mock(return_value=('p1',) if dato else ()))
        p.consulta = SimpleNamespace(guardadas=False, filas={'p1': dato} if dato else {})
        p.actual = {'documento_id': 'otro_documento_seleccionado'}
        return p

    def test_hallazgo_sin_incorporar_se_puede_cotejar(self):
        dato = fila()
        p = self.panel(dato)
        p.cotejar_resultado()
        self.dialogo.assert_called_once_with(self.app, dato, self.revision.describir_fuente.return_value, self.service.paginas)
        self.app.wait_window.assert_called_once_with(self.dialogo.return_value)
        self.service.procesar.assert_not_called()

    def test_vista_global_consulta_la_pagina_de_la_fila_y_no_el_otro_documento(self):
        self.dialogo.side_effect = lambda app, dato, ref, consultar: contexto_pagina(dato, consultar)
        self.panel(fila()).cotejar_resultado()
        self.service.paginas.assert_called_once_with('d1')
        self.service.procesar.assert_not_called()

    def test_sin_seleccion_se_orienta_sin_consultar_otro_pdf(self):
        self.panel().cotejar_resultado()
        self.dialogo.assert_not_called()
        self.app.notice.assert_called_once()

    def test_trabajo_en_curso_no_abre_otra_ventana(self):
        self.app.busy = True
        self.panel(fila()).cotejar_resultado()
        self.dialogo.assert_not_called()

    def test_estimador_conserva_metrado_e_importe_al_abrir_cotejo(self):
        clase = tipos_test.cargar('estimacion_partidas.py', 'EstimacionPartidas', DialogoCotejo=self.dialogo)
        p = object.__new__(clase)
        p.app, p.revision = self.app, self.revision
        p.tabla = Mock(selection=Mock(return_value=('p1',)))
        p.partidas = {'p1': fila(metrado=Decimal('10'), parcial=Decimal('630.80'))}
        antes = copy.deepcopy(p.partidas)
        p.cotejar_resultado()
        self.assertEqual(p.partidas, antes)
        self.dialogo.assert_called_once_with(self.app, p.partidas['p1'], self.revision.describir_fuente.return_value,
                                            self.service.paginas, estimacion=True)

    def test_cotejo_sigue_disponible_para_rechazado_sin_habilitar_estimacion(self):
        p = tipos_test.PantallaTiposTest().panel(fila(estado='rechazado'))
        p.boton_cotejar = Mock()
        p.actualizar_acciones()
        p.boton_cotejar.configure.assert_called_with(state='normal')
        p.boton_estimar.configure.assert_called_with(state='disabled')

    def test_cotejo_sin_fila_o_durante_trabajo_queda_deshabilitado(self):
        p = tipos_test.PantallaTiposTest().panel(fila())
        p.boton_cotejar = Mock()
        p.resultados.selection.return_value = ()
        p.actualizar_acciones()
        p.boton_cotejar.configure.assert_called_with(state='disabled')
        p.resultados.selection.return_value = ('p1',)
        p.app.busy = True
        p.actualizar_acciones()
        p.boton_cotejar.configure.assert_called_with(state='disabled')


class VentanaCotejoTest(unittest.TestCase):
    def setUp(self):
        self.ctk = SimpleNamespace(CTkTextbox=Mock(), CTkFont=Mock())
        clase = tipos_test.cargar('dialogo_cotejo.py', 'DialogoCotejo', ctk=self.ctk, dato_detalle=dato_detalle,
                                 SUPERFICIE='gris', TEXTO='blanco')
        self.ventana = object.__new__(clase)
        self.ventana.app = SimpleNamespace(busy=False, open_path=Mock(), notice=Mock())
        self.ventana.referencia = SimpleNamespace(disponible=True, ruta_local=Path('/docs/original.pdf'))

    def test_texto_se_presenta_completo_y_de_solo_lectura(self):
        pestanas = Mock()
        self.ventana.agregar_texto(pestanas, 'Fila extraída', '  Fila | PU\n  1 | 63.08\n', '')
        cuadro = self.ctk.CTkTextbox.return_value
        cuadro.insert.assert_called_once_with('1.0', '  Fila | PU\n  1 | 63.08\n')
        cuadro.configure.assert_called_once_with(state='disabled')

    def test_abrir_pdf_usa_la_ruta_de_la_referencia(self):
        self.ventana.abrir_pdf()
        self.ventana.app.open_path.assert_called_once_with(Path('/docs/original.pdf'))

    def test_pdf_no_disponible_no_impide_conservar_contexto_guardado(self):
        self.ventana.referencia.disponible = False
        self.ventana.abrir_pdf()
        self.ventana.app.open_path.assert_not_called()
        self.ventana.app.notice.assert_called_once()


if __name__ == '__main__':
    unittest.main()

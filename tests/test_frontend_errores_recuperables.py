"""Errores en tareas y archivos: conservación del detalle y navegación sin reejecutar."""
import logging
import os
from pathlib import Path
import queue
import sqlite3
from types import SimpleNamespace
from urllib.error import URLError
import unittest
from unittest.mock import Mock, patch

import test_frontend_tipos_monto as soporte
from sistema_costos.ui.errores_recuperables import cadena_errores, presentar_error


class MensajesTest(unittest.TestCase):
    def test_archivo_ausente_ofrece_consulta_guardada(self):
        info = presentar_error(FileNotFoundError('C:/PDF/falta.pdf'))
        self.assertIn('No se encontró', info['titulo'])
        self.assertIn('resultados ya guardados', info['guia'])
        self.assertIn('C:/PDF/falta.pdf', info['detalle'])

    def test_permiso_distingue_recurso_inaccesible(self):
        info = presentar_error(PermissionError('Acceso denegado'))
        self.assertIn('permisos', info['guia'])
        self.assertNotIn('no está', info['titulo'])

    def test_red_y_tiempo_agotado_ofrecen_consulta_local(self):
        for error in (TimeoutError('tiempo'), ConnectionError('red'), URLError('sin respuesta')):
            info = presentar_error(error)
            self.assertIn('comunicación', info['titulo'])
            self.assertIn('guardados', info['guia'])

    def test_causa_explicita_se_conserva_y_orienta(self):
        origen = URLError('portal inaccesible')
        exterior = RuntimeError('No se completó consulta')
        exterior.__cause__ = origen
        info = presentar_error(exterior, operacion='Buscar INFOBRAS')
        self.assertIn('comunicación', info['titulo'])
        for texto in ('RuntimeError', 'URLError', 'portal inaccesible', 'Buscar INFOBRAS'):
            self.assertIn(texto, info['detalle'])

    def test_causa_ciclica_no_bloquea_interfaz(self):
        a, b = RuntimeError('A'), ValueError('B')
        a.__cause__, b.__cause__ = b, a
        self.assertEqual(cadena_errores(a), [a, b])

    def test_detalle_largo_no_se_recorta(self):
        mensaje = 'x'*3000+' FINAL'
        info = presentar_error(RuntimeError(mensaje))
        self.assertIn(mensaje, info['detalle'])

    def test_texto_antiguo_no_se_clasifica_por_palabras(self):
        info = presentar_error('timeout o PDF no encontrado, descripción externa')
        self.assertEqual(info['titulo'], 'No se pudo completar la operación')
        self.assertIn('descripción externa', info['detalle'])

    def test_bd_no_promete_que_nada_se_guardo(self):
        info = presentar_error(sqlite3.OperationalError('database is locked'))
        self.assertIn('datos locales', info['titulo'])
        self.assertIn('comprueba si su registro aparece', info['guia'])

    def test_validacion_conserva_detalle_de_pdf_protegido(self):
        info = presentar_error(ValueError('El PDF está protegido'))
        self.assertIn('Revisa los datos', info['titulo'])
        self.assertIn('El PDF está protegido', info['detalle'])

    def test_fallo_de_presentacion_no_afirma_fallo_del_trabajo(self):
        info = presentar_error(FileNotFoundError('interfaz'), operacion='Procesando PDF', fase='presentacion')
        self.assertIn('mostrar o actualizar', info['titulo'])
        self.assertIn('La tarea terminó', info['guia'])
        self.assertIn('puede haber resultados registrados', info['guia'])

    def test_error_sin_mensaje_tiene_detalle_util(self):
        self.assertIn('Sin mensaje adicional', presentar_error(RuntimeError())['detalle'])
        self.assertIn('Sin detalle adicional', presentar_error(None)['detalle'])


class AplicacionTest(unittest.TestCase):
    def app(self):
        self.dialogo = Mock()
        self.thread = Mock()
        self.log = Mock()
        clase = soporte.cargar('references_app.py', 'ReferencesApp',
                               presentar_error=presentar_error, DialogoError=self.dialogo,
                               ERROR='error', SECUNDARIO='secundario', ACENTO='acento',
                               Path=Path, os=os, queue=queue, logging=self.log,
                               threading=SimpleNamespace(Thread=self.thread))
        a = object.__new__(clase)
        a.busy = False
        a.buttons, a.inputs = [Mock()], [Mock()]
        a.events = queue.Queue()
        a.status, a.progress, a.boton_ultimo_error = Mock(), Mock(), Mock()
        a.actualizar_acciones, a.refresh_history, a.after, a.wait_window = Mock(), Mock(), Mock(), Mock()
        a.tabs = Mock()
        a.processing = SimpleNamespace(documentos_frame=Mock(), boton_documentos=Mock())
        a._ultimo_error = None
        return a

    def test_worker_encola_error_original_y_no_abre_dialogo(self):
        a = self.app()
        error = FileNotFoundError('falta.pdf')
        trabajo, completado = Mock(side_effect=error), Mock()
        a.run_task('Procesando PDF', trabajo, completado)
        target = self.thread.call_args.kwargs['target']
        self.thread.return_value.start.assert_called_once()
        llamadas_status = list(a.status.mock_calls)
        target()
        self.assertEqual(a.events.get_nowait(), (False, error, completado))
        self.assertEqual(a.status.mock_calls, llamadas_status)
        self.dialogo.assert_not_called()
        completado.assert_not_called()

    def test_poll_libera_controles_antes_del_error_y_no_reintenta(self):
        a = self.app()
        a.busy = True
        a._tarea_etiqueta = 'Descargando'
        completado = Mock()
        error = ConnectionError('sin conexión')
        a.events.put((False, error, completado))
        observado = []
        a.show_error = Mock(side_effect=lambda *_args, **_kwargs: observado.append(a.busy))
        a._poll()
        self.assertEqual(observado, [False])
        a.show_error.assert_called_once_with(error, operacion='Descargando')
        completado.assert_not_called()
        a.refresh_history.assert_not_called()
        a.progress.stop.assert_called_once()
        for widget in a.buttons+a.inputs:
            widget.configure.assert_called_with(state='normal')
        a.after.assert_called_once_with(100, a._poll)
        self.thread.assert_not_called()

    def test_error_del_callback_se_distingue_de_error_del_job(self):
        a = self.app()
        a._tarea_etiqueta = 'Procesando PDF'
        error = ValueError('No se pudo presentar')
        completado = Mock(side_effect=error)
        a.events.put((True, {'guardado': True}, completado))
        a.show_error = Mock()
        a._poll()
        a.show_error.assert_called_once_with(error, operacion='Procesando PDF', fase='presentacion')
        completado.assert_called_once_with({'guardado': True})

    def test_exito_sigue_actualizando_historial(self):
        a = self.app()
        completado = Mock()
        a.events.put((True, 'resultado', completado))
        a.show_error = Mock()
        a._poll()
        completado.assert_called_once_with('resultado')
        a.refresh_history.assert_called_once()
        a.show_error.assert_not_called()

    def test_tarea_encadenada_conserva_su_propia_etiqueta(self):
        a = self.app()
        a._tarea_etiqueta = 'Descargando'
        a.events.put((True, 'descarga', lambda _: a.run_task('Procesando PDF', Mock(), Mock())))
        a._poll()
        self.assertTrue(a.busy)
        self.assertEqual(a._tarea_etiqueta, 'Procesando PDF')

    def test_poll_sin_eventos_solo_programa_siguiente(self):
        a = self.app()
        a._poll()
        a.progress.stop.assert_not_called()
        a.after.assert_called_once_with(100, a._poll)

    def test_error_reabrible_con_detalle_completo(self):
        a = self.app()
        a.show_error(RuntimeError('x'*2000))
        primero = dict(a._ultimo_error)
        a.ver_ultimo_error()
        self.assertEqual(self.dialogo.call_count, 2)
        self.assertEqual(self.dialogo.call_args.args[1], primero)
        self.assertIn('x'*2000, primero['detalle'])
        a.boton_ultimo_error.configure.assert_called_with(state='normal')

    def test_navegacion_no_consulta_ni_repite_operacion(self):
        a = self.app()
        a.ir_a_recuperacion('Guardados')
        a.tabs.set.assert_called_with('Guardados')
        a.ir_a_recuperacion('Biblioteca')
        a.tabs.set.assert_called_with('Procesar PDFs')
        a.processing.documentos_frame.grid.assert_called_once()
        a.refresh_history.assert_not_called()
        self.thread.assert_not_called()

    def test_ocupado_no_navega_ni_inicia_otra_tarea(self):
        a = self.app()
        a.busy = True
        a.ir_a_recuperacion('Biblioteca')
        a.run_task('otra', Mock(), Mock())
        a.tabs.set.assert_not_called()
        self.thread.assert_not_called()

    def test_pdf_ausente_informa_ruta_sin_abrirlo(self):
        a = self.app()
        a.show_error = Mock()
        with patch.object(Path, 'exists', return_value=False), patch.object(os, 'startfile', create=True) as abrir:
            a.open_path('C:/inexistente.pdf')
        abrir.assert_not_called()
        error = a.show_error.call_args.args[0]
        self.assertIsInstance(error, FileNotFoundError)
        self.assertIn('C:/inexistente.pdf', str(error))
        self.assertEqual(a.show_error.call_args.kwargs['operacion'], 'Abrir archivo o carpeta')

    def test_recurso_existente_mantiene_apertura_original(self):
        a = self.app()
        with patch.object(Path, 'exists', return_value=True), patch.object(os, 'startfile', create=True) as abrir:
            a.open_path('C:/datos')
        abrir.assert_called_once_with('C:/datos')


class DialogoTest(unittest.TestCase):
    def dialogo(self):
        clase = soporte.cargar('dialogo_error.py', 'DialogoError')
        d = object.__new__(clase)
        d.app = SimpleNamespace(busy=False, clipboard_clear=Mock(), clipboard_append=Mock(), ir_a_recuperacion=Mock())
        d.informacion = presentar_error(RuntimeError('detalle original'))
        d.aviso, d.destroy = Mock(), Mock()
        d.anterior = None
        return d

    def test_copiar_es_manual_y_conserva_detalle(self):
        d = self.dialogo()
        d.copiar()
        d.app.clipboard_append.assert_called_once_with(d.informacion['detalle'])
        d.app.ir_a_recuperacion.assert_not_called()

    def test_fallo_portapapeles_no_cierra_ventana(self):
        d = self.dialogo()
        d.app.clipboard_append.side_effect = RuntimeError('no disponible')
        d.copiar()
        self.assertIn('No se pudo copiar', d.aviso.configure.call_args.kwargs['text'])
        d.destroy.assert_not_called()

    def test_navegar_cierra_aviso_sin_repetir_job(self):
        d = self.dialogo()
        d.navegar('Biblioteca')
        d.destroy.assert_called_once()
        d.app.ir_a_recuperacion.assert_called_once_with('Biblioteca')

    def test_no_navega_sobre_otra_modal_ni_con_tarea_activa(self):
        d = self.dialogo()
        d.anterior = Mock()
        d.navegar('Guardados')
        d.app.ir_a_recuperacion.assert_not_called()
        d.anterior = None
        d.app.busy = True
        d.navegar('Guardados')
        d.app.ir_a_recuperacion.assert_not_called()

    def test_cerrar_restaura_ventana_previa(self):
        d = self.dialogo()
        d.anterior = Mock(winfo_exists=Mock(return_value=True))
        d.cerrar()
        d.anterior.grab_set.assert_called_once()

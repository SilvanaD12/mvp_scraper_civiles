"""Consulta de resultados y reprocesamiento explícito sin iniciar Tk ni OCR."""
import ast
from pathlib import Path
from queue import Empty, Queue
from sistema_costos.ui.progreso_pdf import EstadoProgresoPDF
from types import SimpleNamespace
import unittest
from unittest.mock import ANY, Mock

from test_frontend_biblioteca_documentos import Tabla, documento
import test_frontend_tipos_monto as tipos_test

RUTA = Path(__file__).resolve().parents[1] / 'sistema_costos/ui/procesamiento_panel.py'
arbol = ast.parse(RUTA.read_text(encoding='utf-8'))
nodos = []
for nodo in arbol.body:
    if isinstance(nodo, ast.FunctionDef):
        nodos.append(nodo)
    elif isinstance(nodo, ast.ClassDef) and nodo.name == 'ProcesamientoPanel':
        nodo.bases = [ast.Name(id='object', ctx=ast.Load())]
        nodos.append(nodo)
entorno = {'Path': Path, 'DISPONIBLE': 'verde', 'Queue': Queue, 'Empty': Empty, 'EstadoProgresoPDF': EstadoProgresoPDF}
exec(compile(ast.fix_missing_locations(ast.Module(body=nodos, type_ignores=[])), str(RUTA), 'exec'), entorno)


class ConsultaReprocesamientoTest(unittest.TestCase):
    def setUp(self):
        self.p = p = object.__new__(entorno['ProcesamientoPanel'])
        self.doc = documento(ruta_local='/no/existe/fuente.pdf', candidatos=0)
        p.app = SimpleNamespace(busy=False, notice=Mock(), status=Mock(), run_task=Mock(), tabs=Mock())
        p.service = SimpleNamespace(listar=Mock(return_value=[self.doc]), procesar=Mock(), procesar_descarga=Mock())
        p.filas, p.actual = [self.doc], self.doc
        p.ruta_pendiente = None
        p.tabla = Tabla()
        p.ambito, p.vista = Mock(), Mock(get=Mock(return_value='Datos guardados'))
        p.referencia = Mock(get=Mock(return_value=' Obra manual '))
        p.resumen, p.biblioteca_estado, p.boton_pdf_documento = Mock(), Mock(), Mock()
        p.boton_ver_resultados, p.boton_reprocesar = Mock(), Mock()
        p.vaciar_filtros, p.actualizar_resultados = Mock(), Mock()
        p.mensaje = Mock()
        p.after = Mock()
        p.progreso_texto, p.progreso_barra = Mock(), Mock()

    def test_consultar_no_extrae_aunque_pdf_no_exista_y_haya_cero_hallazgos(self):
        p = self.p
        p.ver_resultados()
        p.service.listar.assert_called_once()
        p.service.procesar.assert_not_called()
        p.app.run_task.assert_not_called()
        p.ambito.set.assert_called_once_with('Documento seleccionado')
        p.vaciar_filtros.assert_called_once()
        self.assertEqual(p.actual['documento_id'], self.doc['documento_id'])
        self.assertIn('0 hallazgos', p.app.status.configure.call_args.kwargs['text'])
        self.assertIn('No se volvió a procesar', p.app.status.configure.call_args.kwargs['text'])

    def test_consultar_conserva_vista_de_guardados(self):
        self.p.ver_resultados()
        self.p.vista.set.assert_not_called()
        self.p.actualizar_resultados.assert_called_once()

    def test_consultar_sin_seleccion_no_elige_otro_pdf(self):
        p = self.p
        p.actual = None
        p.ver_resultados()
        p.service.listar.assert_not_called()
        p.service.procesar.assert_not_called()
        p.app.notice.assert_called_once()

    def test_documento_eliminado_informa_sin_iniciar_lectura(self):
        p = self.p
        p.service.listar.return_value = []
        p.ver_resultados()
        self.assertIsNone(p.actual)
        p.service.procesar.assert_not_called()
        p.app.notice.assert_called_once_with('El documento ya no está en la biblioteca. Selecciona otro documento.')

    def test_procesar_documento_existente_consulta_sin_extraccion(self):
        p = self.p
        p.procesar()
        p.service.listar.assert_called_once()
        p.app.run_task.assert_not_called()
        p.service.procesar.assert_not_called()

    def test_carga_nueva_permite_reutilizacion_por_el_servicio(self):
        p = self.p
        p.actual = None
        p.ruta_pendiente = Path('/nuevos/costos.pdf')
        p.procesar()
        _, trabajo, _ = p.app.run_task.call_args.args
        trabajo()
        p.service.procesar.assert_called_once_with(Path('/nuevos/costos.pdf'), obra_clave='Obra manual', reprocesar=False, progreso=ANY)

    def test_reprocesar_es_explicito_y_conserva_metadatos_del_documento(self):
        p = self.p
        p.actual = {**self.doc, 'obra_clave': 'Obra 1', 'archivo_origen': '/a.zip', 'miembro_archivo': 'p.pdf'}
        p.reprocesar()
        texto, trabajo, _ = p.app.run_task.call_args.args
        self.assertIn('Reprocesando', texto)
        trabajo()
        p.service.procesar.assert_called_once_with(
            p.actual['ruta_local'], nombre=p.actual['nombre'], fuente=p.actual['fuente'],
            obra_clave='Obra 1', contexto=p.actual['contexto'], archivo_origen='/a.zip',
            miembro_archivo='p.pdf', reprocesar=True, progreso=ANY,
        )
        p.service.listar.assert_not_called()

    def test_reprocesar_no_usa_carga_nueva_como_documento_seleccionado(self):
        p = self.p
        p.ruta_pendiente = Path('/nuevos/otro.pdf')
        p.reprocesar()
        p.app.run_task.assert_not_called()
        p.app.notice.assert_called_once()

    def test_reprocesar_sin_seleccion_no_inicia_trabajo(self):
        p = self.p
        p.actual = None
        p.reprocesar()
        p.app.run_task.assert_not_called()
        p.app.notice.assert_called_once()

    def test_documento_sin_ruta_permite_consulta_pero_no_reprocesar(self):
        p = self.p
        p.actual = documento(ruta_local=None)
        p.actualizar_acciones_documento()
        p.boton_ver_resultados.configure.assert_called_with(state='normal')
        p.boton_reprocesar.configure.assert_called_with(state='disabled')
        p.reprocesar()
        p.app.run_task.assert_not_called()
        p.app.notice.assert_called_once()

    def test_acciones_sin_documento_quedan_deshabilitadas(self):
        p = self.p
        p.actual = None
        p.actualizar_acciones_documento()
        p.boton_ver_resultados.configure.assert_called_with(state='disabled')
        p.boton_reprocesar.configure.assert_called_with(state='disabled')

    def test_trabajo_en_curso_bloquea_consulta_procesamiento_y_reprocesamiento(self):
        p = self.p
        p.app.busy = True
        p.ver_resultados()
        p.procesar()
        p.reprocesar()
        p.actualizar_acciones_documento()
        p.service.listar.assert_not_called()
        p.app.run_task.assert_not_called()
        p.boton_ver_resultados.configure.assert_called_with(state='disabled')
        p.boton_reprocesar.configure.assert_called_with(state='disabled')

    def test_boton_procesar_solo_se_habilita_para_carga_nueva(self):
        p = tipos_test.PantallaTiposTest().panel()
        p.actual = self.doc
        p.actualizar_acciones()
        p.boton_procesar.configure.assert_called_with(state='disabled')
        p.actual = None
        p.ruta_pendiente = Path('/nuevos/a.pdf')
        p.actualizar_acciones()
        p.boton_procesar.configure.assert_called_with(state='normal')

    def completar(self, **datos):
        p = self.p
        p.actualizar, p.seleccionar = Mock(), Mock()
        p.tabla = Mock()
        p.completado({**self.doc, **datos})
        return p.app.status.configure.call_args.kwargs['text']

    def test_finalizar_desde_cache_identifica_recuperacion(self):
        texto = self.completar(desde_cache=True)
        self.assertIn('Recuperado del guardado', texto)
        self.assertIn('sin repetir la extracción', texto)

    def test_finalizar_lectura_nueva_no_afirma_reutilizacion(self):
        texto = self.completar(desde_cache=False)
        self.assertIn('Nueva lectura del PDF', texto)
        self.assertNotIn('Recuperado', texto)

    def test_lectura_ocr_incompleta_no_se_muestra_como_extraccion_completa(self):
        texto = self.completar(desde_cache=False, ocr_incompleto=True)
        self.assertIn('Lectura incompleta del PDF', texto)


if __name__ == '__main__':
    unittest.main()

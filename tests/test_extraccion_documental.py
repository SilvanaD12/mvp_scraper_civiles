"""Regresiones de extracción mixta, caché persistente y reprocesado atómico."""
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import MagicMock, patch

from costeo_mvp.partidas import precio_partida
from sistema_costos.config.settings import get_settings
from sistema_costos.database.connection import DatabaseConnection
from sistema_costos.database.partidas_seleccionadas_repository import PartidasSeleccionadasRepository
from sistema_costos.domain.partida_candidata import EstadoRevision
from sistema_costos.services.extraccion_costos import extraer_montos_generales
from sistema_costos.services.ocr_pdf import ErrorOCR
from sistema_costos.services.procesador_pdf import (
    extraer_partidas, procesar_pdf, PaginaExtraida, ResultadoPDF,
)
from sistema_costos.services.procesamiento_documentos import ProcesamientoDocumentos

TEXTO = ('Presupuesto S/\nDescripción Unidad Metrado Precio unitario Parcial\n'
         '01.01 LIMPIEZA M2 10.00 2.00 20.00')


class LecturaDocumentalTests(unittest.TestCase):
    def test_continuacion_costo_exige_titulo_y_dos_filas_con_suma_coherente(self):
        filas = ('OE.2.2.7.11* CONCRETO GRADAS M3 316.74 150.14 145.72 20.88\n'
                 'OE.2.2.7.34* CONCRETO RAMPAS M3 439.83 166.11 248.39 25.33')
        self.assertEqual(len(extraer_partidas('d', 6, 'Precios de Partidas\n' + filas)), 2)
        hallazgo = extraer_partidas('d', 6, 'Precios de Partidas\n' + filas)[0]
        self.assertEqual((hallazgo.mano_obra_texto, hallazgo.materiales_texto, hallazgo.equipos_texto),
                         ('150.14', '145.72', '20.88'))
        self.assertEqual(extraer_partidas('d', 6, filas), [])
        self.assertEqual(extraer_partidas('d', 6, 'Precios de Partidas\n' + filas.splitlines()[0]), [])
        self.assertEqual(extraer_partidas('d', 6, 'Precios de Partidas\n' + filas.replace('439.83','999.00')), [])

    def test_conceptos_nuevos_no_aceptan_porcentajes_ni_costos_unitarios(self):
        texto = ('Presupuesto base: S/ 1,234.56\nValor estimado: USD 100.00\n'
                 'Gastos generales: 10%\nGastos generales: S/ 50.00\n'
                 'IGV: S/ 9.00\nI.G.V.: 18%\nCosto total unitario: S/ 4.00\n'
                 'TOTAL 20.00\nValor estimado: 1.234\nMonto adjudicado: S/ 500.00')
        filas = extraer_montos_generales('d', 1, texto)
        self.assertEqual([c.tipo_monto for c in filas],
                         ['presupuesto_base', 'valor_estimado', 'gastos_generales', 'igv', 'monto_adjudicado'])
        self.assertTrue(all(c.precio_unitario_texto is None for c in filas))
        con_porcentaje = extraer_montos_generales('d', 1, 'GASTOS GENERALES (10.00%) S/ 50.00\nIGV 18% S/ 9.00')
        self.assertEqual([c.monto_texto for c in con_porcentaje], ['50.00', '9.00'])

    def _mixto(self, fallo=False, modo='auto'):
        with TemporaryDirectory() as temp:
            ruta = Path(temp)/'mixto.pdf'
            ruta.touch()
            pagina = MagicMock()
            pagina.extract_text.return_value = 'Proyecto: Losa Norte'
            pagina.images = [object()]
            eventos = []
            with patch('pypdf.PdfReader') as lector, patch(
                    'sistema_costos.services.procesador_pdf.LectorOCR') as motor:
                lector.return_value.is_encrypted = False
                lector.return_value.pages = [pagina]
                motor.return_value.idioma = 'spa'
                if fallo:
                    motor.return_value.leer_pagina.side_effect = ErrorOCR('Fallo de lectura')
                else:
                    motor.return_value.leer_pagina.return_value = TEXTO
                resultado = procesar_pdf(ruta, 'd', 'mixto', modo_ocr=modo, progreso=eventos.append)
            return resultado, eventos, motor

    def test_mixto_conserva_cabecera_y_ocr_separados_y_extrae_la_tabla(self):
        resultado, eventos, _ = self._mixto()
        pagina = resultado.paginas[0]
        self.assertEqual(pagina.metodo, 'mixto')
        self.assertEqual(pagina.texto_pdf, 'Proyecto: Losa Norte')
        self.assertEqual(pagina.texto_ocr, TEXTO)
        self.assertEqual(resultado.candidatos[0].precio_unitario_texto, '2.00')
        self.assertEqual([e['etapa'] for e in eventos], ['lectura','ocr','pagina_completa'])

    def test_error_ocr_mixto_preserva_texto_digital(self):
        resultado, _, _ = self._mixto(fallo=True)
        self.assertEqual(resultado.paginas[0].texto, 'Proyecto: Losa Norte')
        self.assertTrue(resultado.ocr_incompleto)
        self.assertFalse(resultado.candidatos)

    def test_modo_nunca_no_inicia_ocr_aunque_haya_imagen(self):
        resultado, _, motor = self._mixto(modo='nunca')
        motor.assert_not_called()
        self.assertEqual(resultado.paginas[0].metodo, 'texto_pdf')


class CacheDocumentalTests(unittest.TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.base = Path(self.temp.name)
        datos = self.base/'datos'
        self.settings = replace(get_settings(), data_dir=datos, database_path=datos/'costos.db')
        self.pdf = self.base/'a.pdf'
        self.pdf.write_bytes(b'muestra A')
        self.servicio = ProcesamientoDocumentos(self.settings)

    @staticmethod
    def extraer(ruta, documento_id, titulo, **kwargs):
        return ResultadoPDF([PaginaExtraida(1, TEXTO, ['Presupuesto'], texto_pdf=TEXTO)],
                            extraer_partidas(documento_id, 1, TEXTO))

    def test_dos_documentos_se_recuperan_tras_reinicio_sin_repetir_extraccion(self):
        segundo_pdf = self.base/'b.pdf'
        segundo_pdf.write_bytes(b'muestra B')
        with patch('sistema_costos.services.procesamiento_documentos.procesar_pdf', side_effect=self.extraer) as extraer:
            a = self.servicio.procesar(self.pdf)
            b = self.servicio.procesar(segundo_pdf)
            self.servicio = ProcesamientoDocumentos(self.settings)
            eventos = []
            otra = self.servicio.procesar(self.pdf, progreso=eventos.append)
            explicita = self.servicio.procesar(self.pdf, opciones={'modo_ocr':'auto','psm':6,'dpi':300})
        self.assertEqual(extraer.call_count, 2)
        self.assertTrue(otra['desde_cache'])
        self.assertTrue(explicita['desde_cache'])
        self.assertEqual(otra['extraido_en'], a['extraido_en'])
        self.assertEqual(len(self.servicio.listar()), 2)
        self.assertEqual(self.servicio.paginas(b['documento_id'])[0]['texto_pdf'], TEXTO)
        self.assertEqual(self.servicio.repo.listar()[0]['parcial_texto'], '20.00')
        self.assertEqual([e['etapa'] for e in eventos], ['cache', 'guardado'])

    def test_cache_de_contenido_no_confunde_procedencia(self):
        with patch('sistema_costos.services.procesamiento_documentos.procesar_pdf', side_effect=self.extraer) as extraer:
            a = self.servicio.procesar(self.pdf, contexto={'obra':'Losa A','lugar':'Trujillo'})
            b = self.servicio.procesar(self.pdf, fuente='SEACE', contexto={'obra':'Losa B','lugar':'Piura'})
        self.assertEqual(extraer.call_count, 1)
        self.assertNotEqual(a['documento_id'], b['documento_id'])
        por_documento = {c['documento_id']: c for c in self.servicio.repo.listar()}
        self.assertEqual(por_documento[a['documento_id']]['lugar'], 'Trujillo')
        self.assertEqual(por_documento[b['documento_id']]['lugar'], 'Piura')
        self.assertEqual(b['contexto_origen']['lugar'], 'metadatos_fuente')

    def test_biblioteca_recibe_fecha_incluso_en_resumen_legacy(self):
        import json
        from sistema_costos.ui.procesamiento_panel import valores_documento
        with patch('sistema_costos.services.procesamiento_documentos.procesar_pdf', side_effect=self.extraer):
            resumen = self.servicio.procesar(self.pdf)
        self.assertTrue(resumen['procesado_en'])
        legado = {k:v for k,v in resumen.items() if k != 'procesado_en'}
        with DatabaseConnection(self.settings.database_path) as db:
            db.execute('UPDATE procesamiento_pdf SET resultado_json=? WHERE documento_id=?',
                       (json.dumps(legado), resumen['documento_id']))
        reiniciado = ProcesamientoDocumentos(self.settings)
        documento = reiniciado.listar()[0]
        self.assertEqual(documento['procesado_en'], resumen['procesado_en'])
        self.assertEqual(valores_documento(documento)[3], resumen['procesado_en'])

    def test_reprocesar_conserva_revision_y_seleccion_sin_duplicar(self):
        with patch('sistema_costos.services.procesamiento_documentos.procesar_pdf', side_effect=self.extraer) as extraer:
            self.servicio.procesar(self.pdf)
            candidato = self.servicio.repo.listar()[0]
            self.servicio.repo.revisar(candidato['id'], EstadoRevision.REVISADO, 'Oscar')
            seleccion = PartidasSeleccionadasRepository(self.settings.database_path)
            seleccion.guardar([candidato['id']])
            nuevo = self.servicio.procesar(self.pdf, reprocesar=True)
        self.assertEqual(extraer.call_count, 2)
        self.assertFalse(nuevo['desde_cache'])
        self.assertEqual(len(seleccion.listar()), 1)
        self.assertEqual(seleccion.listar()[0]['estado'], 'revisado')

    def test_cambio_de_version_o_configuracion_invalida_cache(self):
        with patch('sistema_costos.services.procesamiento_documentos.procesar_pdf', side_effect=self.extraer) as extraer:
            self.servicio.procesar(self.pdf)
            self.servicio.procesar(self.pdf, opciones={'modo_ocr':'nunca'})
            with patch('sistema_costos.services.procesamiento_documentos.VERSION_EXTRACTOR', 'siguiente'):
                self.servicio.procesar(self.pdf)
        self.assertEqual(extraer.call_count, 3)

    def test_error_de_guardado_revierte_paginas_candidatos_y_cache(self):
        with patch('sistema_costos.services.procesamiento_documentos.procesar_pdf', side_effect=self.extraer):
            anterior = self.servicio.procesar(self.pdf)
            filas = self.servicio.repo.listar()
            with patch.object(self.servicio.repo, 'guardar', side_effect=RuntimeError('fallo simulado')):
                with self.assertRaises(RuntimeError):
                    self.servicio.procesar(self.pdf, reprocesar=True)
        self.assertEqual(self.servicio.repo.listar(), filas)
        self.assertEqual(self.servicio.listar()[0], anterior)
        self.assertEqual(len(self.servicio.paginas(anterior['documento_id'])), 1)

    def test_hallazgo_anterior_no_se_pierde_pero_no_puede_costearse(self):
        with patch('sistema_costos.services.procesamiento_documentos.procesar_pdf', side_effect=self.extraer):
            self.servicio.procesar(self.pdf)
        candidato = self.servicio.repo.listar()[0]
        self.servicio.repo.revisar(candidato['id'], EstadoRevision.REVISADO, 'Oscar')
        seleccion = PartidasSeleccionadasRepository(self.settings.database_path)
        seleccion.guardar([candidato['id']])
        with patch('sistema_costos.services.procesamiento_documentos.procesar_pdf', return_value=ResultadoPDF()):
            resumen = self.servicio.procesar(self.pdf, reprocesar=True)
        self.assertEqual(resumen['hallazgos_anteriores_conservados'], 1)
        self.assertEqual(self.servicio.repo.listar(), [])
        self.assertEqual(seleccion.listar()[0]['estado'], 'revisado')
        self.assertEqual(seleccion.listar()[0]['vigente'], 0)
        with self.assertRaisesRegex(ValueError, 'extracción anterior'):
            precio_partida(seleccion.listar()[0])

    def test_fallo_ocr_no_se_cachea_ni_sustituye_extraccion_previa(self):
        incompleto = ResultadoPDF(ocr_incompleto=True, avisos=['OCR no disponible'])
        with patch('sistema_costos.services.procesamiento_documentos.procesar_pdf', return_value=incompleto) as extraer:
            self.servicio.procesar(self.pdf)
            with self.assertRaisesRegex(ValueError, 'conservaron'):
                self.servicio.procesar(self.pdf)
        self.assertEqual(extraer.call_count, 2)
        with DatabaseConnection(self.settings.database_path) as db:
            self.assertEqual(db.fetch_one('SELECT COUNT(*) AS n FROM cache_extraccion_pdf')['n'], 0)


if __name__ == '__main__':
    unittest.main()

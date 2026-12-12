"""Regresiones del presupuesto escaneado de INFOBRAS y falsos positivos."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import MagicMock, patch

from pypdf import PdfWriter

from sistema_costos.services.extraccion_costos import extraer_montos_generales
from sistema_costos.services.procesador_pdf import procesar_pdf, extraer_partidas
from sistema_costos.services.ocr_pdf import ErrorOCR


class MontosResolucionTests(unittest.TestCase):
    def test_bordes_ocr_no_se_confunden_con_datos_ni_se_corrigen_importes(self):
        texto = ("0E.2.3.6.1.35*| CONCRETO F'C 175 KG/CM2 MURO SOSTENIMIENTO  M3/ 607.51| 286.17| 283.82| 37.52\n"
                 "0E2.3.6.1.36*] CONCRETO FC 210 KG/CM2 MURO SOSTENIMIENTO | M3] 627.12| 286.17) 303.43| 37.52")
        filas = extraer_partidas('d',1,texto,ocr=True)
        self.assertEqual([f.precio_unitario_texto for f in filas],['607.51','627.12'])
        self.assertTrue(filas[1].descripcion.startswith('OE.2.3.6.1.36* '))
        self.assertTrue(filas[1].texto_evidencia.startswith('0E2.'))
        self.assertEqual(extraer_partidas('d',1,texto.replace('303.43','399.43'),ocr=True),[])

    def test_presupuesto_con_punto_final_y_ruido_en_el_margen(self):
        original = 'Presupuesto total S/. 258,733.66 soles.             GSOPD on'
        fila = extraer_montos_generales('resolucion',2,original,ocr=True)[0]
        self.assertEqual((fila.tipo_monto,fila.moneda,fila.monto_texto),
                         ('presupuesto_total','PEN','258,733.66'))
        self.assertEqual(fila.texto_evidencia,original)
        self.assertIsNone(fila.precio_unitario_texto)

    def test_importe_dentro_del_parrafo_y_con_salto_de_linea(self):
        texto = 'Se ejecutará con presupuesto total de S/.\n258,733.66 (Doscientos...)'
        filas = extraer_montos_generales('d',3,texto)
        self.assertEqual(len(filas),1)
        self.assertEqual(filas[0].monto_texto,'258,733.66')
        self.assertIn('\n',filas[0].texto_evidencia)

    def test_no_repite_el_concepto_de_la_linea_siguiente(self):
        texto = 'Descripción del documento\nPresupuesto total S/. 258,733.66 soles.'
        self.assertEqual(len(extraer_montos_generales('d',3,texto)),1)

    def test_no_inventa_montos_a_partir_de_formato_ambiguo_tasas_o_unitarios(self):
        for texto in (
            'Valor referencial: S/ 1.234',
            'Gastos generales S/_18.610.00',
            'Costo total unitario S/ 10.00',
            'Costo total S/ 10.00 / m2',
            'Costo total S/ 10.00 por m2',
            'Presupuesto total S/ 18%',
            'Presupuesto total S/ 100.00 200.00',
            'Presupuesto total Sy. 258,733.66',
        ):
            with self.subTest(texto=texto):
                self.assertEqual(extraer_montos_generales('d',1,texto,ocr=True),[])


class LecturaAlternativaTests(unittest.TestCase):
    def leer(self, alternativo, fallo=False):
        temp=TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        pdf=Path(temp.name)/'resolucion.pdf'
        writer=PdfWriter()
        writer.add_blank_page(width=200,height=200)
        writer.write(pdf)
        principal,segunda=MagicMock(),MagicMock()
        principal.idioma=segunda.idioma='spa'
        principal.leer_pagina.return_value='Con presupuesto Total de Sy. 258,733.66\nGASTOS GENERALES'
        if fallo:
            segunda.leer_pagina.side_effect=ErrorOCR('Tiempo agotado')
        else:
            segunda.leer_pagina.return_value=alternativo
        eventos=[]
        with patch('sistema_costos.services.procesador_pdf.LectorOCR',side_effect=[principal,segunda]) as fabrica:
            resultado=procesar_pdf(pdf,'d','resolución',progreso=eventos.append)
        return resultado,principal,segunda,fabrica,eventos

    def test_recupera_costo_directo_sin_sustituir_el_texto_original(self):
        resultado,principal,segunda,fabrica,eventos=self.leer('COSTO DIRECTO S/. 240,123.66')
        self.assertEqual(resultado.candidatos[0].monto_texto,'240,123.66')
        pagina=resultado.paginas[0]
        self.assertEqual(pagina.texto_ocr,principal.leer_pagina.return_value)
        self.assertEqual(pagina.texto_ocr_alternativo,'COSTO DIRECTO S/. 240,123.66')
        self.assertEqual((pagina.psm_ocr,pagina.psm_ocr_alternativo),(6,3))
        self.assertIn(pagina.texto_ocr_alternativo,pagina.texto)
        self.assertEqual(fabrica.call_args_list[1].kwargs,{'psm':3,'dpi':300})
        self.assertTrue(any(e.get('configuracion')=='psm_3_alternativo' for e in eventos))
        principal.cerrar.assert_called_once()
        segunda.cerrar.assert_called_once()

    def test_fallo_alternativo_conserva_lectura_y_no_se_marca_completa(self):
        resultado,principal,*_=self.leer('',fallo=True)
        self.assertTrue(resultado.ocr_incompleto)
        self.assertEqual(resultado.paginas[0].texto,principal.leer_pagina.return_value)
        self.assertFalse(resultado.candidatos)


if __name__=='__main__':
    unittest.main()

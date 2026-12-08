"""Comparación de sesión: textos originales, aislamiento y controles de interfaz."""
import copy
from decimal import Decimal
from types import SimpleNamespace
import unittest
from unittest.mock import Mock
import test_frontend_tipos_monto as soporte
from sistema_costos.ui.comparacion_referencias import agregar_referencia, aviso_comparacion, valores_referencia


def fila(**cambios):
    return {**dict(id='p1', documento_id='d1', documento_nombre='A.pdf', pagina=13,
                   descripcion='Tubería PVC', unidad='M', moneda='PEN', tipo_monto='precio_unitario',
                   precio_unitario_texto='63.08', estado='pendiente', vigente=1), **cambios}


class ReferenciasTest(unittest.TestCase):
    def test_actualiza_sin_duplicar_y_distingue_hallazgos_del_mismo_pdf(self):
        cesta = {}
        agregar_referencia(cesta, fila())
        agregar_referencia(cesta, fila(precio_unitario_texto='64.00'))
        agregar_referencia(cesta, fila(id='p2', pagina=14))
        self.assertEqual(len(cesta), 2)
        self.assertEqual(cesta['p1']['precio_unitario_texto'], '64.00')

    def test_aislamiento_de_consulta_y_calculo(self):
        dato = fila(metrado=Decimal('10'), parcial=Decimal('630.80'), detalle={'texto': 'original'})
        antes = copy.deepcopy(dato)
        cesta = {}
        agregar_referencia(cesta, dato)
        cesta['p1']['detalle']['texto'] = 'cambio local'
        self.assertEqual(dato, antes)

    def test_limite_no_pierde_referencias_y_admite_actualizar(self):
        cesta = {}
        for i in range(6):
            agregar_referencia(cesta, fila(id=str(i)))
        antes = copy.deepcopy(cesta)
        with self.assertRaisesRegex(ValueError, 'seis'):
            agregar_referencia(cesta, fila(id='7'))
        self.assertEqual(cesta, antes)
        agregar_referencia(cesta, fila(id='0', descripcion='Actualizada'))
        self.assertEqual(cesta['0']['descripcion'], 'Actualizada')

    def test_sin_id_no_se_anade(self):
        for identificador in (None, '', '  '):
            cesta = {}
            with self.assertRaises(ValueError):
                agregar_referencia(cesta, fila(id=identificador))
            self.assertEqual(cesta, {})

    def test_importes_y_descripcion_originales(self):
        valores = valores_referencia(fila(precio_unitario_texto='1,234.56700', descripcion='Larga\n descripción'))
        self.assertEqual(valores[0], 'Larga\n descripción')
        self.assertEqual(valores[3], '1,234.56700')

    def test_general_no_se_presenta_como_precio(self):
        valores = valores_referencia(fila(tipo_monto='igv', monto_texto='49,825.77'))
        self.assertEqual(valores[1], 'IGV')
        self.assertEqual(valores[3:5], ('Sin registrar', '49,825.77'))

    def test_fuente_exacta_y_datos_ausentes(self):
        ref = SimpleNamespace(documento='Exacto.pdf', pagina=28)
        valores = valores_referencia(fila(obra=None, anio=None, lugar=None), ref)
        self.assertEqual(valores[6:9], ('Sin registrar',)*3)
        self.assertEqual(valores[9:11], ('Exacto.pdf', '28'))

    def test_fallback_obra_y_cero_no_es_ausente(self):
        valores = valores_referencia(fila(obra=' ', obra_clave='Obra A', precio_unitario_texto='0'))
        self.assertEqual(valores[6], 'Obra A')
        self.assertEqual(valores[3], '0')

    def test_diferencias_no_convierten_unidades_ni_monedas(self):
        texto = aviso_comparacion([fila(), fila(id='p2', unidad='ML', moneda='USD')])
        for aviso in ('unidades registradas difieren', 'monedas registradas difieren', 'no se convierten'):
            self.assertIn(aviso, texto)

    def test_igualdad_no_confirma_equivalencia(self):
        texto = aviso_comparacion([fila(), fila(id='p2')])
        self.assertIn('no confirma', texto)
        self.assertNotIn('registradas difieren', texto)

    def test_ausentes_historicos_y_rechazados_advertidos(self):
        texto = aviso_comparacion([fila(tipo_monto=None, unidad=None, moneda=' ', vigente=0, estado='rechazado')])
        for aviso in ('unidades sin registrar', 'monedas sin registrar', 'tipos sin confirmar',
                      'extracción anterior', 'rechazadas', 'Copias de la sesión'):
            self.assertIn(aviso, texto)
        self.assertEqual(valores_referencia(fila(vigente=0, estado='rechazado'))[-2:],
                         ('Rechazado', 'Extracción anterior'))


class ControlComparacionTest(unittest.TestCase):
    def panel(self, dato=None):
        clase = soporte.cargar('procesamiento_panel.py', 'ProcesamientoPanel',
                               agregar_referencia=agregar_referencia, DialogoComparacion=Mock())
        p = object.__new__(clase)
        p.app = SimpleNamespace(busy=False, notice=Mock(), wait_window=Mock())
        p.resultados = Mock(selection=Mock(return_value=('p1',) if dato else ()))
        p.consulta = SimpleNamespace(filas={'p1': dato} if dato else {}, marcados={'otro'})
        p.referencias_comparacion = {}
        p.boton_comparacion, p.boton_agregar_comparacion, p.boton_vaciar_comparacion = Mock(), Mock(), Mock()
        p.service = SimpleNamespace(paginas=Mock(), procesar=Mock())
        p.revision = Mock()
        return p

    def test_anadir_no_guarda_marca_ni_procesa(self):
        p = self.panel(fila())
        p.agregar_comparacion()
        self.assertEqual(p.referencias_comparacion, {'p1': fila()})
        self.assertEqual(p.consulta.marcados, {'otro'})
        self.assertEqual(p.revision.mock_calls, [])
        p.service.procesar.assert_not_called()

    def test_sin_seleccion_y_ocupado_no_anaden(self):
        p = self.panel()
        p.agregar_comparacion()
        self.assertEqual(p.referencias_comparacion, {})
        p = self.panel(fila())
        p.app.busy = True
        p.agregar_comparacion()
        self.assertEqual(p.referencias_comparacion, {})

    def test_filtros_conservan_cesta_y_exigen_dos_para_abrir(self):
        p = self.panel(fila())
        p.agregar_comparacion()
        p.consulta.filas.clear()
        p.actualizar_comparacion()
        self.assertEqual(len(p.referencias_comparacion), 1)
        p.boton_comparacion.configure.assert_called_with(text='Ver comparación (1)', state='disabled')

    def test_vaciar_solo_afecta_cesta(self):
        p = self.panel(fila())
        p.agregar_comparacion()
        p.vaciar_comparacion()
        self.assertEqual(p.referencias_comparacion, {})
        self.assertEqual(p.consulta.filas['p1'], fila())
        self.assertEqual(p.consulta.marcados, {'otro'})

    def test_ver_exige_dos_y_respeta_ocupado(self):
        p = self.panel(fila())
        p.agregar_comparacion()
        p.ver_comparacion()
        p.app.wait_window.assert_not_called()
        agregar_referencia(p.referencias_comparacion, fila(id='p2'))
        p.app.busy = True
        p.ver_comparacion()
        p.app.wait_window.assert_not_called()
        p.app.busy = False
        p.ver_comparacion()
        p.app.wait_window.assert_called_once()
        p.service.procesar.assert_not_called()

    def test_acciones_deshabilitadas_durante_procesamiento(self):
        p = self.panel(fila())
        p.referencias_comparacion = {'p1': fila(), 'p2': fila(id='p2')}
        p.app.busy = True
        p.actualizar_comparacion(fila())
        p.boton_comparacion.configure.assert_called_with(text='Ver comparación (2)', state='disabled')
        p.boton_agregar_comparacion.configure.assert_called_with(state='disabled')
        p.boton_vaciar_comparacion.configure.assert_called_with(state='disabled')


class DialogoComparacionTest(unittest.TestCase):
    def dialogo(self):
        cotejo = Mock()
        clase = soporte.cargar('dialogo_comparacion.py', 'DialogoComparacion', DialogoCotejo=cotejo,
                               texto_detalle_partida=lambda f, r: f['descripcion'])
        d = object.__new__(clase)
        d.app = SimpleNamespace(busy=False, wait_window=Mock())
        d.referencias = {'p1': fila(), 'p2': fila(id='p2')}
        d.filas_visibles = {'0': ('p1', d.referencias['p1'])}
        d.tabla = Mock(selection=Mock(return_value=('0',)))
        d.revision, d.consultar_paginas, d.grab_set, d.actualizar = Mock(), Mock(), Mock(), Mock()
        d.boton_quitar, d.boton_cotejar, d.detalle = Mock(), Mock(), Mock()
        return d, cotejo

    def test_quitar_solo_referencia_elegida(self):
        d, _ = self.dialogo()
        d.quitar()
        self.assertEqual(list(d.referencias), ['p2'])
        d.actualizar.assert_called_once()

    def test_cotejar_usa_fila_de_comparacion(self):
        d, cotejo = self.dialogo()
        d.cotejar()
        self.assertEqual(cotejo.call_args.args[1], fila())
        self.assertIs(cotejo.call_args.args[3], d.consultar_paginas)
        d.consultar_paginas.assert_not_called()
        d.grab_set.assert_called_once()

    def test_detalle_solo_lectura(self):
        d, _ = self.dialogo()
        d.seleccionar()
        d.detalle.insert.assert_called_once_with('1.0', 'Tubería PVC')
        self.assertEqual(d.detalle.configure.call_args.kwargs, {'state': 'disabled'})

    def test_ocupado_no_quita_ni_coteja(self):
        d, cotejo = self.dialogo()
        d.app.busy = True
        d.quitar()
        d.cotejar()
        self.assertEqual(len(d.referencias), 2)
        cotejo.assert_not_called()

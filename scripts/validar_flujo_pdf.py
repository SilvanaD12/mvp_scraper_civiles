"""Aceptación local con la muestra digital y el escaneo controlado de COSTO.

Ejecuta el procesador en procesos independientes, guarda dos selecciones,
comprueba reinicio, caché, reprocesamiento, procedencia y cálculo por metrado.
No consulta portales ni modifica la base de datos habitual de la aplicación.
La referencia de tres filas es parcial; no valida la totalidad de los precios.
"""
import argparse
from dataclasses import replace
from decimal import Decimal
import json
from pathlib import Path
import subprocess
import sys
from time import perf_counter

from pypdf import PdfReader, PdfWriter

from costeo_mvp.partidas import calcular_partida, precio_partida
from sistema_costos.config.settings import get_settings
from sistema_costos.database.partidas_seleccionadas_repository import PartidasSeleccionadasRepository
from sistema_costos.domain.partida_candidata import EstadoRevision
from sistema_costos.services.procesamiento_documentos import ProcesamientoDocumentos
from sistema_costos.services.revision_candidatos import RevisionCandidatosService


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--digital', type=Path, required=True, help='Suplemento COSTO de marzo de 2026.')
    parser.add_argument('--escaneado', type=Path, required=True,
                        help='PDF derivado con la imagen de la página 6, como página 1.')
    parser.add_argument('--salida', type=Path, required=True, help='Carpeta nueva para informe y base aislada.')
    parser.add_argument('--pagina-digital', type=int, help='Extraer esta página para una prueba breve.')
    parser.add_argument('--referencia', type=Path,
                        default=Path('tests/fixtures/referencia_marzo_pagina6.json'))
    args = parser.parse_args()
    salida = args.salida.resolve()
    datos = salida/'datos'
    if (datos/'costos.db').exists():
        parser.error('La carpeta ya contiene una base de prueba. Elige otra salida para conservar la evidencia anterior.')
    if not all(p.is_file() for p in (args.digital, args.escaneado, args.referencia)):
        parser.error('No se encontraron los PDFs y la referencia indicados.')
    salida.mkdir(parents=True, exist_ok=True)
    referencia = json.loads(args.referencia.read_text(encoding='utf-8'))
    documento_digital = args.digital.resolve()
    pagina_digital = referencia['pagina_original']
    if args.pagina_digital:
        if args.pagina_digital != pagina_digital:
            parser.error(f'La referencia corresponde a la página {pagina_digital} del original.')
        lector = PdfReader(documento_digital)
        writer = PdfWriter()
        writer.add_page(lector.pages[args.pagina_digital-1])
        documento_digital = salida/'COSTO_marzo_pagina_6_digital.pdf'
        writer.write(documento_digital)
        pagina_digital = 1
    settings = replace(get_settings(), data_dir=datos, database_path=datos/'costos.db',
                       exports_dir=datos/'exports', logs_dir=datos/'logs')
    informe = {'estado':'en_curso', 'referencia':str(args.referencia),
               'alcance':'Tres filas de referencia. Escaneo derivado controlado; no sustituye un escaneo independiente ni validación civil.',
               'base_aislada':str(settings.database_path), 'casos':[], 'documentos':{}}
    inicio = perf_counter()

    def guardar():
        (salida/'resultado.json').write_text(json.dumps(informe,ensure_ascii=False,indent=2),encoding='utf-8')

    def comprobar(nombre, condicion, **evidencia):
        informe['casos'].append({'caso':nombre,'resultado':'OK' if condicion else 'FALLO',**evidencia})
        guardar()
        if not condicion:
            raise AssertionError(nombre)
        print('OK: '+nombre, flush=True)

    def ejecutar(nombre, ruta, *, reprocesar=False, error_esperado=False):
        print('Ejecutando '+nombre, flush=True)
        destino = salida/(nombre+'.json')
        comando = [sys.executable,'-m','scripts.procesar_pdf',str(ruta),
                   '--datos-dir',str(datos),'--salida',str(destino),'--progreso']
        if reprocesar:
            comando.append('--reprocesar')
        with (salida/(nombre+'.stdout.log')).open('w',encoding='utf-8') as log:
            resultado = subprocess.run(comando,stdout=log,stderr=subprocess.PIPE,text=True,
                                       encoding='utf-8',errors='replace',timeout=900)
        (salida/(nombre+'.eventos.log')).write_text(resultado.stderr,encoding='utf-8')
        eventos = []
        for linea in resultado.stderr.splitlines():
            try:
                evento = json.loads(linea)
            except json.JSONDecodeError:
                continue
            if isinstance(evento, dict) and 'etapa' in evento:
                eventos.append(evento)
        if error_esperado:
            comprobar(nombre,resultado.returncode != 0,
                      codigo_salida=resultado.returncode)
            return None
        if resultado.returncode:
            raise RuntimeError(f'{nombre}: el procesador falló; consulta sus archivos de diagnóstico.')
        return json.loads(destino.read_text(encoding='utf-8')), eventos

    try:
        a, eventos_a = ejecutar('01_digital',documento_digital)
        b, eventos_b = ejecutar('02_escaneado',args.escaneado.resolve())
        for nombre, resumen, pagina in (('digital',a,pagina_digital),('escaneado',b,1)):
            informe['documentos'][nombre] = {k:resumen[k] for k in
                ('documento_id','nombre','sha256','paginas','paginas_ocr','candidatos','partidas',
                 'montos_generales','ocr_incompleto','tiempo_segundos')}
            coincidencias = []
            for esperado in referencia['filas']:
                fila = next((c for c in resumen['hallazgos'] if
                    c['pagina']==pagina and c['descripcion'].startswith(esperado['codigo']+' ')
                    and c['unidad'].casefold()==esperado['unidad'].casefold()
                    and c['precio_unitario_texto']==esperado['precio']),None)
                coincidencias.append({**esperado,'coincide':fila is not None})
            comprobar('Referencia parcial de '+nombre,all(c['coincide'] for c in coincidencias),
                      filas=coincidencias)
        comprobar('Métodos de lectura reales',not a['paginas_ocr'] and b['paginas_ocr']==[1],
                  ocr_digital=a['paginas_ocr'],ocr_escaneado=b['paginas_ocr'])
        comprobar('Progreso de páginas y guardado',
                  all(any(e['etapa']=='guardado' for e in eventos) and
                      any(e['etapa']=='pagina_completa' for e in eventos)
                      for eventos in (eventos_a,eventos_b)))
        servicio = ProcesamientoDocumentos(settings)
        seleccion = PartidasSeleccionadasRepository(settings.database_path)
        elegidas = []
        for resumen in (a,b):
            fila = next(c for c in resumen['hallazgos'] if c['descripcion'].startswith(referencia['filas'][0]['codigo']+' '))
            servicio.repo.revisar(fila['id'],EstadoRevision.REVISADO,'Prueba automatizada',
                'Cotejo limitado a la fila de referencia del ensayo. No acredita validación civil.')
            seleccion.guardar([fila['id']])
            elegidas.append(fila['id'])

        # Cada invocación crea un proceso nuevo y recupera su estado de SQLite.
        for nombre,ruta,inicial in (('03_reabrir_digital',documento_digital,a),
                                    ('04_reabrir_escaneado',args.escaneado.resolve(),b)):
            recuperado,eventos = ejecutar(nombre,ruta)
            comprobar('Caché tras nuevo proceso: '+nombre,
                      recuperado['desde_cache'] and
                      {c['id'] for c in inicial['hallazgos']}=={c['id'] for c in recuperado['hallazgos']} and
                      not any(e['etapa'] in ('lectura','ocr') for e in eventos),
                      tiempo_segundos=recuperado['tiempo_segundos'],
                      etapas=[e['etapa'] for e in eventos])
        servicio = ProcesamientoDocumentos(settings)
        guardadas = PartidasSeleccionadasRepository(settings.database_path).listar()
        comprobar('Dos documentos, páginas, selecciones y revisiones tras reinicio',
                  len(servicio.listar())==2 and
                  all(servicio.paginas(r['documento_id']) for r in (a,b)) and
                  {c['id'] for c in guardadas}==set(elegidas) and
                  all(c['estado']=='revisado' for c in guardadas))
        calculo = calcular_partida(guardadas[0],'2,5')
        comprobar('Metrado decimal y cálculo manual',calculo['parcial']==Decimal('1518.78'),
                  precio=str(calculo['precio']),unidad=calculo['unidad'],
                  metrado=str(calculo['metrado']),parcial=str(calculo['parcial']),moneda=calculo['moneda'])

        nuevo,eventos = ejecutar('05_reprocesar_escaneado',args.escaneado.resolve(),reprocesar=True)
        seleccion = PartidasSeleccionadasRepository(settings.database_path)
        comprobar('Reprocesado real sin duplicados ni pérdida de revisión',
                  not nuevo['desde_cache'] and any(e['etapa']=='ocr' for e in eventos) and
                  {c['id'] for c in nuevo['hallazgos']}=={c['id'] for c in b['hallazgos']} and
                  {c['id'] for c in seleccion.listar()}==set(elegidas) and
                  all(c['estado']=='revisado' for c in seleccion.listar()))

        # Se aparta exclusivamente la copia administrada por la base de ensayo.
        copia = Path(a['ruta_local']).resolve()
        copia.relative_to(datos.resolve())
        apartado = copia.with_suffix('.pdf.ensayo_no_disponible')
        copia.rename(apartado)
        try:
            revision = RevisionCandidatosService(servicio.repo,seleccion)
            fila = next(c for c in seleccion.listar() if c['documento_id']==a['documento_id'])
            comprobar('PDF ausente con resultados conservados',
                      revision.describir_fuente(fila).estado=='no_disponible' and len(servicio.listar())==2)
        finally:
            apartado.rename(copia)
        monto = {'tipo_monto':'costo_directo','monto_texto':'100.00','moneda':'PEN'}
        try:
            precio_partida(monto)
        except ValueError:
            comprobar('Monto general bloqueado como precio unitario',True)
        else:
            comprobar('Monto general bloqueado como precio unitario',False)
        roto = salida/'pdf_invalido.pdf'
        roto.write_bytes(b'%PDF-1.7\nDocumento de prueba invalido')
        ejecutar('06_pdf_invalido',roto,error_esperado=True)
        comprobar('Error sin pérdida de documentos ni selecciones',
                  len(servicio.listar())==2 and {c['id'] for c in seleccion.listar()}==set(elegidas))
        informe['estado']='OK'
    except Exception as error:
        informe['estado']='FALLO'
        informe['error']=str(error)
        raise
    finally:
        informe['tiempo_total_segundos']=round(perf_counter()-inicio,3)
        guardar()
    print('Resultado: '+str(salida/'resultado.json'),flush=True)
    return 0


if __name__=='__main__':
    raise SystemExit(main())

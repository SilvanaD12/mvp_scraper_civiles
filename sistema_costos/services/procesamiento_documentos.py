"""Carga manual y descargas convergen en el mismo procesamiento y base SQLite."""

from dataclasses import asdict, replace
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
import shutil
from time import perf_counter
from collections import Counter

from ..database.candidatos_repository import CandidatosRepository
from ..database.connection import DatabaseConnection
from .archivos_comprimidos import extraer_pdfs
from .extraccion_costos import contexto_textual
from .procesador_pdf import procesar_pdf, PaginaExtraida, ResultadoPDF, detectar_terminos
from ..domain.partida_candidata import PartidaCandidata


VERSION_EXTRACTOR = '2026-12-11.2'


class ProcesamientoDocumentos:
    def __init__(self, settings):
        self.settings = settings
        self.repo = CandidatosRepository(settings.database_path)
        with DatabaseConnection(settings.database_path) as db:
            db.executescript('''
                CREATE TABLE IF NOT EXISTS procesamiento_pdf (
                    documento_id TEXT PRIMARY KEY REFERENCES documentos_revision(id),
                    estado TEXT NOT NULL, procesado_en TEXT NOT NULL, resultado_json TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS paginas_pdf (
                    documento_id TEXT NOT NULL REFERENCES documentos_revision(id),
                    pagina INTEGER NOT NULL, texto TEXT NOT NULL, terminos_json TEXT NOT NULL,
                    PRIMARY KEY(documento_id, pagina)
                );
                CREATE TABLE IF NOT EXISTS cache_extraccion_pdf (
                    sha256 TEXT NOT NULL, version TEXT NOT NULL,
                    creado_en TEXT NOT NULL, resultado_json TEXT NOT NULL,
                    PRIMARY KEY(sha256, version)
                );
            ''')
            columnas = {r['name'] for r in db.fetch_all('PRAGMA table_info(paginas_pdf)')}
            for nombre, tipo in (('metodo', 'TEXT'), ('texto_pdf', 'TEXT'), ('texto_ocr', 'TEXT'),
                                  ('texto_ocr_alternativo','TEXT'), ('psm_ocr','INTEGER'),
                                  ('psm_ocr_alternativo','INTEGER')):
                if nombre not in columnas:
                    db.execute(f'ALTER TABLE paginas_pdf ADD COLUMN {nombre} {tipo}')

    def procesar(self, ruta, nombre=None, fuente='CARGA MANUAL', obra_clave=None,
                 *, contexto=None, archivo_origen=None, miembro_archivo=None,
                 reprocesar=False, opciones=None, progreso=None):
        inicio = perf_counter()
        ruta = Path(ruta).resolve()
        if ruta.suffix.lower() != '.pdf' or not ruta.is_file():
            raise ValueError('Seleccione un PDF. Descomprima los archivos ZIP o RAR antes de procesarlos.')
        nombre = nombre or ruta.name
        digest = self._huella(ruta)
        # Una carga manual se copia para conservar la evidencia aunque se mueva el original.
        if fuente == 'CARGA MANUAL':
            destino = self.settings.data_dir / 'documentos' / 'manual' / f'{digest}.pdf'
            destino.parent.mkdir(parents=True, exist_ok=True)
            if not destino.exists():
                shutil.copy2(ruta, destino)
            ruta = destino.resolve()
        datos_id = [str(ruta), digest, nombre, fuente, obra_clave]
        documento_id = hashlib.sha256(json.dumps(datos_id, ensure_ascii=False).encode()).hexdigest()
        opciones = dict(opciones or {})
        configuracion = {'modo_ocr': 'auto', 'psm': 6, 'dpi': 300, **opciones}
        version = json.dumps({'extractor': VERSION_EXTRACTOR, 'opciones': configuracion}, sort_keys=True)
        cache = None
        if not reprocesar:
            with DatabaseConnection(self.settings.database_path) as db:
                cache = db.fetch_one('SELECT * FROM cache_extraccion_pdf WHERE sha256=? AND version=?',
                                     (digest, version))
        resultado = None
        if cache is not None:
            try:
                datos = json.loads(cache['resultado_json'])
                resultado = ResultadoPDF(
                    paginas=[PaginaExtraida(**p) for p in datos['paginas']],
                    candidatos=[PartidaCandidata(**{**c, 'documento_id': documento_id})
                                for c in datos['candidatos']],
                    avisos=datos['avisos'],
                )
            except (ValueError, KeyError, TypeError):
                cache = None
        if resultado is not None and progreso:
            progreso({'etapa': 'cache', 'total_paginas': len(resultado.paginas)})
        if resultado is None:
            kwargs = {**opciones}
            if progreso is not None:
                kwargs['progreso'] = progreso
            resultado = procesar_pdf(ruta, documento_id, nombre, **kwargs)
        if resultado.ocr_incompleto:
            with DatabaseConnection(self.settings.database_path) as db:
                anterior = db.fetch_one('SELECT documento_id FROM procesamiento_pdf WHERE documento_id=?',
                                        (documento_id,))
            if anterior:
                raise ValueError('El OCR no terminó. Se conservaron los resultados anteriores. '
                                 + ' '.join(resultado.avisos[:2]))
        resultado.terminos_titulo = detectar_terminos(nombre)
        campos = contexto_textual('\n'.join(p.texto for p in resultado.paginas))
        contexto_origen = {clave: 'texto_documento' for clave in campos}
        for clave, valor in (contexto or {}).items():
            if clave in ('obra', 'anio', 'lugar') and valor and clave not in campos:
                campos[clave] = valor
                contexto_origen[clave] = 'metadatos_fuente'
        if fuente == 'CARGA MANUAL' and obra_clave and 'obra' not in campos:
            campos['obra'] = obra_clave
            contexto_origen['obra'] = 'ingreso_manual'
        montos_generales = sum(c.tipo_monto is not None and c.tipo_monto != 'precio_unitario'
                               for c in resultado.candidatos)
        resumen = {
            'documento_id': documento_id, 'nombre': nombre, 'ruta_local': str(ruta),
            'fuente': fuente, 'obra_clave': obra_clave, 'sha256': digest,
            'estado': resultado.estado, 'paginas': len(resultado.paginas),
            'paginas_ocr': [p.numero for p in resultado.paginas if p.metodo in ('ocr', 'mixto')],
            'ocr_incompleto': resultado.ocr_incompleto,
            'paginas_sin_texto': sum(not p.texto.strip() for p in resultado.paginas),
            'paginas_relevantes': [p.numero for p in resultado.paginas if p.terminos],
            'terminos_titulo': resultado.terminos_titulo,
            'terminos_contenido': sorted({t for p in resultado.paginas for t in p.terminos}),
            'candidatos': len(resultado.candidatos), 'avisos': resultado.avisos,
            'partidas': len(resultado.candidatos) - montos_generales,
            'montos_generales': montos_generales, 'contexto': campos,
            'contexto_origen': contexto_origen,
            'archivo_origen': archivo_origen, 'miembro_archivo': miembro_archivo,
            'desde_cache': cache is not None, 'version_extractor': VERSION_EXTRACTOR,
            'extraido_en': cache['creado_en'] if cache is not None else datetime.now(timezone.utc).isoformat(),
            'tiempo_segundos': round(perf_counter() - inicio, 4),
            'tipos_monto': dict(Counter(c.tipo_monto for c in resultado.candidatos if c.tipo_monto)),
            'clasificacion': ('precios_unitarios' if len(resultado.candidatos) > montos_generales else
                              'montos_generales' if montos_generales else 'sin_costos_reconocidos'),
        }
        with DatabaseConnection(self.settings.database_path) as db:
            db.execute('BEGIN IMMEDIATE')
            self.repo.registrar_documento(documento_id, nombre, str(ruta), fuente, obra_clave, conexion=db)
            anteriores = {r['id'] for r in db.fetch_all(
                'SELECT id FROM partidas_candidatas WHERE documento_id=? AND vigente=1', (documento_id,))}
            actuales = set()
            db.execute('UPDATE partidas_candidatas SET vigente=0 WHERE documento_id=?', (documento_id,))
            for candidato in resultado.candidatos:
                identificador = self.repo.guardar(replace(candidato, **campos), conexion=db)
                actuales.add(identificador)
                db.execute('UPDATE partidas_candidatas SET vigente=1,version_procesamiento=? WHERE id=?',
                           (version, identificador))
            resumen['hallazgos_anteriores_conservados'] = len(anteriores - actuales)
            if anteriores - actuales:
                resumen['avisos'] = [*resumen['avisos'],
                    f'{len(anteriores - actuales)} hallazgos de la versión anterior se conservaron '
                    'para mantener sus revisiones. No pertenecen a la extracción actual.']
            db.execute('DELETE FROM paginas_pdf WHERE documento_id=?', (documento_id,))
            for pagina in resultado.paginas:
                db.execute('INSERT INTO paginas_pdf '
                           '(documento_id,pagina,texto,terminos_json,metodo,texto_pdf,texto_ocr,'
                           'texto_ocr_alternativo,psm_ocr,psm_ocr_alternativo) VALUES(?,?,?,?,?,?,?,?,?,?)',
                           (documento_id, pagina.numero, pagina.texto, json.dumps(pagina.terminos, ensure_ascii=False),
                            pagina.metodo, pagina.texto_pdf, pagina.texto_ocr,
                            pagina.texto_ocr_alternativo,pagina.psm_ocr,pagina.psm_ocr_alternativo))
            # Un fallo de OCR no se reutiliza como si fuera una lectura completa.
            if cache is None and not getattr(resultado, 'ocr_incompleto', False):
                db.execute('INSERT OR REPLACE INTO cache_extraccion_pdf VALUES(?,?,?,?)',
                           (digest, version, resumen['extraido_en'], json.dumps(asdict(resultado), ensure_ascii=False)))
            resumen['tiempo_segundos'] = round(perf_counter() - inicio, 4)
            resumen['procesado_en'] = datetime.now(timezone.utc).isoformat()
            db.execute('INSERT OR REPLACE INTO procesamiento_pdf VALUES(?,?,?,?)',
                       (documento_id, resultado.estado, resumen['procesado_en'],
                        json.dumps(resumen, ensure_ascii=False)))
        if progreso:
            progreso({'etapa': 'guardado', 'documento_id': documento_id, 'candidatos': resumen['candidatos']})
        return resumen

    @staticmethod
    def _huella(ruta):
        digest = hashlib.sha256()
        with ruta.open('rb') as stream:
            for bloque in iter(lambda: stream.read(65536), b''):
                digest.update(bloque)
        return digest.hexdigest()

    def procesar_descarga(self, payload, **opciones_procesamiento):
        info = payload['descarga']
        ruta = Path(info['ruta_local'])
        fuente, obra = payload['fuente'], payload.get('parent_key')
        contexto = self._contexto_descarga(payload)
        if ruta.suffix.lower() not in ('.zip', '.rar'):
            return self.procesar(ruta, info['documento'], fuente, obra, contexto=contexto, **opciones_procesamiento)

        destino = self.settings.data_dir / 'documentos' / 'comprimidos' / self._huella(ruta)
        extraccion = extraer_pdfs(ruta, destino)
        reportes = []
        for nombre, pdf in extraccion.pdfs:
            try:
                reportes.append(self.procesar(
                    pdf, f"{info['documento']} · {nombre}", fuente, obra, contexto=contexto,
                    archivo_origen=str(ruta.resolve()), miembro_archivo=nombre, **opciones_procesamiento))
            except ValueError as error:
                extraccion.avisos.append(f'{nombre}: {error}')
        if not reportes:
            detalle = ' '.join(extraccion.avisos[:3])
            raise ValueError(f'No se pudo procesar ningún PDF del archivo comprimido. {detalle}'.strip())
        principal = max(reportes, key=lambda r: r['candidatos'])
        return {**principal, 'lote': {
            'archivo': info['documento'],
            'documentos_procesados': len(reportes),
            'candidatos': sum(r['candidatos'] for r in reportes),
            'avisos': extraccion.avisos,
        }}

    @staticmethod
    def _contexto_descarga(payload):
        ref = payload.get('referencia') or {}
        obra = ref.get('obra') or {}
        doc = payload.get('documento') or {}
        procedimiento = ref.get('procedimiento') or {}
        fecha = doc.get('publicado_en') or procedimiento.get('publicado_en') or ''
        anio = re.search(r'\b(?:19|20)\d{2}\b', str(fecha))
        return {
            'obra': obra.get('nombre'),
            'lugar': obra.get('ubicacion'),
            'anio': int(anio.group()) if anio else None,
        }

    def listar(self):
        with DatabaseConnection(self.settings.database_path) as db:
            # Los resúmenes anteriores no incluían la fecha, aunque SQLite sí.
            return [{**json.loads(r['resultado_json']), 'procesado_en': r['procesado_en']}
                    for r in db.fetch_all(
                        'SELECT resultado_json,procesado_en FROM procesamiento_pdf ORDER BY procesado_en DESC')]

    def paginas(self, documento_id):
        with DatabaseConnection(self.settings.database_path) as db:
            return [dict(r) for r in db.fetch_all(
                'SELECT * FROM paginas_pdf WHERE documento_id=? ORDER BY pagina', (documento_id,))]

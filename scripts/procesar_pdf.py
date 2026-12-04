"""Procesa un PDF local; usa la misma base y servicio que la aplicación."""

import argparse
import json
import sys
from dataclasses import replace
from pathlib import Path

from sistema_costos.config.settings import get_settings
from sistema_costos.services.procesamiento_documentos import ProcesamientoDocumentos


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('pdf')
    parser.add_argument('--obra')
    parser.add_argument('--datos-dir', type=Path, help='Carpeta de datos; permite validar sin tocar la base habitual.')
    parser.add_argument('--reprocesar', action='store_true', help='Ignorar la caché y realizar una nueva extracción.')
    parser.add_argument('--modo-ocr', choices=['auto', 'siempre', 'nunca'], default='auto')
    parser.add_argument('--psm', type=int, choices=[3, 4, 6, 11], default=6)
    parser.add_argument('--dpi', type=int, choices=range(150, 401), default=300, metavar='150..400')
    parser.add_argument('--salida', type=Path, help='Guardar también el resultado en JSON.')
    parser.add_argument('--incluir-texto', action='store_true')
    parser.add_argument('--progreso', action='store_true', help='Eventos reales de página y etapa por stderr.')
    args = parser.parse_args()
    settings = get_settings()
    if args.datos_dir:
        datos = args.datos_dir.resolve()
        settings = replace(settings, data_dir=datos, database_path=datos/'costos.db',
                           exports_dir=datos/'exports', logs_dir=datos/'logs')
    settings.ensure_directories()
    servicio = ProcesamientoDocumentos(settings)
    def notificar(evento):
        print(json.dumps(evento, ensure_ascii=False), file=sys.stderr, flush=True)
    try:
        resultado = servicio.procesar(args.pdf, obra_clave=args.obra, reprocesar=args.reprocesar,
            opciones={'modo_ocr': args.modo_ocr, 'psm': args.psm, 'dpi': args.dpi},
            progreso=notificar if args.progreso else None)
        resultado['hallazgos'] = [c for c in servicio.repo.listar()
                                 if c['documento_id'] == resultado['documento_id']]
        if args.incluir_texto:
            resultado['texto_paginas'] = servicio.paginas(resultado['documento_id'])
    except ValueError as error:
        print(json.dumps({'estado': 'error', 'error': str(error)}, ensure_ascii=False))
        return 1
    salida = json.dumps(resultado, ensure_ascii=False, indent=2)
    if args.salida:
        args.salida.parent.mkdir(parents=True, exist_ok=True)
        args.salida.write_text(salida, encoding='utf-8')
    print(salida)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())

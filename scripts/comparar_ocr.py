"""Compara OCR sobre una misma página local sin escribir en la base de la app.

La referencia contiene filas verificadas manualmente, no salidas de otro motor.
Las coincidencias parciales no representan precisión sobre la página completa.
"""
import argparse
from dataclasses import asdict
from importlib.metadata import version
import json
from pathlib import Path
from statistics import median
from time import perf_counter

from sistema_costos.services.ocr_pdf import LectorOCR
from sistema_costos.services.procesador_pdf import extraer_partidas


def reconstruir_lineas(celdas, ancho):
    """Agrupación experimental por coordenadas; conserva aparte celdas originales."""
    textos = []
    # La muestra COSTO tiene dos tablas paralelas. No asumirlo para otros PDFs.
    for lado in (0, 1):
        c = [x for x in celdas if int(x['x'] >= ancho / 2) == lado]
        tolerancia = median(x['alto'] for x in c) * .45 if c else 0
        filas = []
        for celda in sorted(c, key=lambda x: (x['y'], x['x'])):
            if not filas or abs(celda['y'] - filas[-1][0]['y']) > tolerancia:
                filas.append([celda])
            else:
                filas[-1].append(celda)
        textos.extend(' | '.join(x['texto'] for x in sorted(fila, key=lambda x: x['x'])) for fila in filas)
    return '\n'.join(textos)


def rapidocr_pagina(ruta, pagina, dpi):
    import pypdfium2 as pdfium
    from rapidocr import RapidOCR, LangRec, OCRVersion, ModelType
    motor = RapidOCR(params={'Rec.lang_type': LangRec.LATIN,
                             'Rec.ocr_version': OCRVersion.PPOCRV5,
                             'Rec.model_type': ModelType.MOBILE})
    with pdfium.PdfDocument(str(ruta)) as doc:
        p = doc[pagina - 1]
        bitmap = None
        try:
            ancho, alto = p.get_size()
            escala = min(dpi/72, (25_000_000/max(ancho*alto, 1))**.5)
            bitmap = p.render(scale=escala)
            with bitmap.to_pil() as imagen:
                resultado = motor(imagen)
                ancho_imagen = imagen.width
        finally:
            if bitmap is not None:
                bitmap.close()
            p.close()
    celdas = []
    if resultado.txts:
        for caja, texto, confianza in zip(resultado.boxes, resultado.txts, resultado.scores):
            xs, ys = caja[:, 0], caja[:, 1]
            celdas.append({'texto': texto, 'confianza': float(confianza), 'caja': caja.tolist(),
                           'x': float(min(xs)), 'y': float(sum(ys)/len(ys)),
                           'alto': float(max(ys)-min(ys))})
    return reconstruir_lineas(celdas, ancho_imagen), celdas


def coincidencias(filas, referencia):
    aciertos = []
    for esperado in referencia:
        aciertos.append({**esperado, 'coincide': any(
            f.descripcion.startswith(esperado['codigo'] + ' ')
            and f.unidad.casefold() == esperado['unidad'].casefold()
            and f.precio_unitario_texto == esperado['precio'] for f in filas)})
    return aciertos


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('pdf', type=Path)
    parser.add_argument('--pagina', type=int, default=1)
    parser.add_argument('--referencia', type=Path, required=True)
    parser.add_argument('--salida', type=Path, required=True)
    parser.add_argument('--motores', nargs='+', choices=['tesseract3','tesseract6','rapidocr'],
                        default=['tesseract3','tesseract6','rapidocr'])
    args = parser.parse_args()
    if args.pagina < 1:
        parser.error('La página debe ser mayor que cero.')
    args.salida.mkdir(parents=True, exist_ok=True)
    referencia = json.loads(args.referencia.read_text(encoding='utf-8'))
    informe = {'pdf': str(args.pdf.resolve()), 'pagina': args.pagina, 'dpi': 300,
               'referencia': str(args.referencia.resolve()),
               'alcance': 'Muestra parcial de tres filas. No mide precisión ni cobertura de toda la página.',
               'medicion': 'Tiempo de pared: incluye inicio del motor y descarga inicial si no hay modelos locales.',
               'resultados': []}
    for nombre in args.motores:
        inicio = perf_counter()
        try:
            celdas = None
            if nombre == 'rapidocr':
                texto, celdas = rapidocr_pagina(args.pdf, args.pagina, 300)
                configuracion = {'rapidocr': version('rapidocr'), 'onnxruntime':version('onnxruntime'),
                                 'reconocedor':'latin PP-OCRv5 mobile', 'reconstruccion':'dos columnas experimental'}
            else:
                lector = LectorOCR(args.pdf, psm=int(nombre[-1]))
                try:
                    texto = lector.leer_pagina(args.pagina)
                    configuracion = {'psm': lector.psm, 'idioma': lector.idioma}
                finally:
                    lector.cerrar()
            filas = extraer_partidas('comparacion', args.pagina, texto, ocr=True)
            aciertos = coincidencias(filas, referencia['filas'])
            registro = {'motor': nombre, 'estado':'completo', 'configuracion': configuracion,
                        'segundos':round(perf_counter()-inicio, 3), 'candidatos':len(filas),
                        'coincidencias':sum(x['coincide'] for x in aciertos), 'referencias':aciertos}
            (args.salida/f'{nombre}.txt').write_text(texto, encoding='utf-8')
            evidencia = {'hallazgos':[asdict(f) for f in filas], 'celdas':celdas}
            (args.salida/f'{nombre}.json').write_text(json.dumps(evidencia,ensure_ascii=False,indent=2),encoding='utf-8')
        except Exception as error:
            registro = {'motor':nombre,'estado':'error','error':str(error),
                        'segundos':round(perf_counter()-inicio,3)}
        informe['resultados'].append(registro)
        print(json.dumps(registro, ensure_ascii=False), flush=True)
        (args.salida/'comparacion.json').write_text(json.dumps(informe,ensure_ascii=False,indent=2),encoding='utf-8')


if __name__ == '__main__':
    main()

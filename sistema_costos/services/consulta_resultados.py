"""Consulta y selección de resultados con filtros opcionales."""

import unicodedata
import re
from fractions import Fraction


def normalizar_busqueda(valor):
    return "".join(
        caracter
        for caracter in unicodedata.normalize(
            "NFKD", str(valor or "").casefold()
        )
        if not unicodedata.combining(caracter)
    )


NUMERO_DIAMETRO = r"\d+(?:\s+\d+\s*/\s*\d+|\s*/\s*\d+|[.,]\d+)?"
UNIDAD_DIAMETRO = r'(?:milimetros?|centimetros?|pulgadas?|pulg|mm|cm|in|")'


def texto_medidas(valor):
    texto = str(valor or "")
    for simbolo, fraccion in (("½", "1/2"), ("¼", "1/4"), ("¾", "3/4"),
                             ("⅛", "1/8"), ("⅜", "3/8"), ("⅝", "5/8"), ("⅞", "7/8")):
        texto = texto.replace(simbolo, " " + fraccion)
    for signo in ("″", "“", "”", "''"):
        texto = texto.replace(signo, '"')
    texto = normalizar_busqueda(texto)
    for signo in ("ø", "⌀", "φ"):
        texto = texto.replace(signo, " ")
    return " ".join(texto.split())


def valor_diametro(numero, unidad):
    numero = re.sub(r"\s*/\s*", "/", numero).replace(",", ".")
    partes = numero.split()
    try:
        valor = sum((Fraction(parte) for parte in partes), Fraction(0))
    except (ValueError, ZeroDivisionError):
        raise ValueError("El diámetro debe ser positivo y su fracción válida.") from None
    if valor <= 0:
        raise ValueError("El diámetro debe ser positivo.")
    if unidad.startswith("pulg") or unidad in ('"', "in"):
        unidad = "pulg"
    elif unidad.startswith("mili"):
        unidad = "mm"
    elif unidad.startswith("centi"):
        unidad = "cm"
    return unidad, valor


def interpretar_diametro(valor):
    texto = texto_medidas(valor)
    if not texto:
        return None
    dn = re.fullmatch(r"dn\s*(\d+)", texto)
    if dn:
        return valor_diametro(dn.group(1), "dn")
    medida = re.fullmatch(f"({NUMERO_DIAMETRO})\\s*({UNIDAD_DIAMETRO})", texto)
    if not medida:
        raise ValueError('Indica el diámetro con unidad: 2", 1 1/2", 50 mm o DN 50. '
                         'No se convierten pulgadas, mm, cm ni DN entre sí.')
    return valor_diametro(medida.group(1), medida.group(2))


def diametros_en_descripcion(descripcion):
    texto = texto_medidas(descripcion)
    encontrados = set()
    patron = rf"(?<![\w/.,])({NUMERO_DIAMETRO})\s*({UNIDAD_DIAMETRO})(?![a-z0-9])"
    for medida in re.finditer(patron, texto):
        try:
            encontrados.add(valor_diametro(medida.group(1), medida.group(2)))
        except ValueError:
            pass
    for dn in re.finditer(r"\bdn\s*(\d+)(?![\d.,/])\b", texto):
        try:
            encontrados.add(valor_diametro(dn.group(1), "dn"))
        except ValueError:
            pass
    return encontrados


def texto_material(valor):
    texto = normalizar_busqueda(valor)
    for codigo in ("cpvc", "pvc", "pead", "hdpe"):
        patron = r"\b" + r"\s*\.\s*".join(codigo) + r"\.?"
        texto = re.sub(patron, codigo, texto)
    return texto


def coincide_descripcion(descripcion, palabras):
    texto = texto_material(descripcion)
    for palabra in palabras:
        limite = r"[\w/.,]" if re.fullmatch(r"\d+(?:[.,/]\d+)?", palabra) else r"\w"
        if not re.search(rf"(?<!{limite}){re.escape(palabra)}(?!{limite})", texto):
            return False
    return True


class ConsultaResultados:
    def __init__(self, servicio):
        self.servicio = servicio
        self.filas = {}
        self.marcados = set()
        self.guardadas = False

    def actualizar(
        self,
        guardadas=False,
        documento_id=None,
        termino="",
        obra="",
        anio=None,
        lugar="",
        diametro="",
        material="",
        unidad="",
        solo_descripcion=False,
    ):
        filtro_obra = normalizar_busqueda(obra).strip()
        filtro_lugar = normalizar_busqueda(lugar).strip()
        filtro_anio = str(anio).strip() if anio is not None else ""

        if filtro_anio and (
            not filtro_anio.isascii()
            or not filtro_anio.isdigit()
            or len(filtro_anio) != 4
        ):
            raise ValueError(
                "El año debe tener cuatro dígitos o quedar vacío."
            )

        filtro_diametro = interpretar_diametro(diametro)
        filtro_material = set(re.findall(r"[^\W_]+", texto_material(material)))
        filtro_unidad = " ".join(normalizar_busqueda(unidad).split())
        palabras = (texto_material(termino) if solo_descripcion
                    else normalizar_busqueda(termino)).split()
        filas = self.servicio.listar(guardadas=guardadas)
        visibles = []

        for fila in filas:
            if (
                documento_id is not None
                and fila["documento_id"] != documento_id
            ):
                continue

            obra_resultado = (
                fila.get("obra") or fila.get("obra_clave") or ""
            )

            if filtro_obra not in normalizar_busqueda(obra_resultado):
                continue

            if filtro_lugar not in normalizar_busqueda(
                fila.get("lugar")
            ):
                continue

            if filtro_anio:
                anio_resultado = fila.get("anio")
                if str(anio_resultado or "").strip() != filtro_anio:
                    continue

            descripcion = fila.get("descripcion") or ""
            if filtro_diametro is not None and filtro_diametro not in diametros_en_descripcion(descripcion):
                continue
            materiales = set(re.findall(r"[^\W_]+", texto_material(descripcion)))
            if not filtro_material.issubset(materiales):
                continue
            if filtro_unidad and " ".join(normalizar_busqueda(fila.get("unidad")).split()) != filtro_unidad:
                continue
            if solo_descripcion:
                if coincide_descripcion(descripcion, palabras):
                    visibles.append(fila)
                continue

            texto = normalizar_busqueda(
                " ".join(
                    str(fila.get(campo) or "")
                    for campo in (
                        "descripcion",
                        "obra",
                        "obra_clave",
                        "anio",
                        "lugar",
                        "fuente",
                        "documento_nombre",
                        "unidad",
                        "moneda",
                        "tipo_monto",
                    )
                )
            )

            if all(palabra in texto for palabra in palabras):
                visibles.append(fila)

        self.guardadas = guardadas
        self.filas = {
            fila["id"]: fila
            for fila in visibles
        }
        self.marcados.clear()

        return visibles

    def alternar(self, identificador):
        if self.guardadas or identificador not in self.filas:
            return

        if identificador in self.marcados:
            self.marcados.remove(identificador)
        else:
            self.marcados.add(identificador)

    def seleccionar_todos(self):
        if not self.guardadas:
            self.marcados = set(self.filas)

    def cancelar(self):
        self.marcados.clear()

    def guardar(self):
        if self.guardadas:
            raise ValueError(
                "Esta vista contiene datos que ya están guardados."
            )

        if not self.marcados:
            raise ValueError(
                "Marque al menos un resultado para guardar."
            )

        return self.servicio.guardar_seleccion(
            sorted(self.marcados)
        )

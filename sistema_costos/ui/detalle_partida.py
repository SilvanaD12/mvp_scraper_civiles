"""Presentación de datos de una partida; no extrae ni modifica información."""


from sistema_costos.ui.tipos_monto import ETIQUETAS_TIPO, TIPOS_GENERALES, importes_visibles, aviso_tipo_monto

from sistema_costos.ui.revision_partida import texto_revision_partida


def dato_detalle(valor, ausente="Sin registrar"):
    if valor is None:
        return ausente
    texto = str(valor)
    return texto if texto.strip() else ausente


def texto_detalle_partida(fila, referencia=None, *, estimacion=False):
    tipos = ETIQUETAS_TIPO
    unidad = dato_detalle(fila.get("unidad"))
    moneda = dato_detalle(fila.get("moneda"))
    documento = getattr(referencia, "documento", None) or fila.get("documento_nombre")
    pagina = getattr(referencia, "pagina", None)
    if pagina is None:
        pagina = fila.get("pagina")
    obra = fila.get("obra")
    if obra is None or not str(obra).strip():
        obra = fila.get("obra_clave")

    bloques = [
        "Revisión y datos disponibles\n" + texto_revision_partida(fila, referencia),
        "Descripción completa y especificaciones\n"
        + dato_detalle(fila.get("descripcion"), "Sin descripción registrada"),
    ]
    if estimacion:
        bloques.append(
            "Estimación del proyecto\n"
            f"Metrado del proyecto: {dato_detalle(fila.get('metrado'))} {unidad}\n"
            f"Precio unitario utilizado: {moneda} {dato_detalle(fila.get('precio'))}\n"
            f"Parcial del proyecto: {moneda} {dato_detalle(fila.get('parcial'))}"
        )

    tipo = fila.get("tipo_monto")
    precio_visible, importe_visible = importes_visibles(fila)
    datos = [
        "Datos de la referencia",
        f"Tipo de valor: {tipos.get(tipo, dato_detalle(tipo))}",
        f"Unidad registrada: {unidad} · Moneda registrada: {moneda}",
        f"Precio unitario original: {dato_detalle(precio_visible)}",
    ]
    monto = importe_visible if tipo in TIPOS_GENERALES else fila.get("monto_texto")
    if monto is not None and str(monto).strip():
        duplicado = (
            tipo == "precio_unitario"
            and str(monto).strip() == str(fila.get("precio_unitario_texto") or "").strip()
        )
        if not duplicado:
            etiqueta = (
                "Monto general original"
                if tipo in tipos and tipo != "precio_unitario"
                else "Importe registrado en origen"
            )
            datos.append(f"{etiqueta}: {dato_detalle(monto)}")
    if fila.get("cantidad_texto") is not None and str(fila["cantidad_texto"]).strip():
        datos.append(f"Metrado del documento: {dato_detalle(fila['cantidad_texto'])}")
        datos.append("El metrado del documento no sustituye la cantidad de tu proyecto.")
    bloques.append("\n".join(datos))
    bloques.append(
        "Contexto registrado\n"
        f"Obra / referencia: {dato_detalle(obra)}\n"
        f"Ubicación: {dato_detalle(fila.get('lugar'))}\n"
        f"Año: {dato_detalle(fila.get('anio'))}"
    )
    bloques.append(
        "Documento y procedencia\n"
        f"Documento: {dato_detalle(documento)}\n"
        f"Página de referencia: {dato_detalle(pagina)}\n"
        f"Fuente: {dato_detalle(fila.get('fuente'))}"
    )
    aviso = getattr(referencia, "aviso", "")
    if aviso:
        bloques.append(dato_detalle(aviso))
    bloques.append(
        "Evidencia extraída del PDF\n"
        + dato_detalle(fila.get("texto_evidencia"), "Sin evidencia registrada")
    )
    bloques.append(aviso_tipo_monto(fila))
    bloques.append("Coteja la fila y sus encabezados en el PDF antes de usar el valor.")
    return "\n\n".join(bloques)

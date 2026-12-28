"""Diagnóstico de fallos sin escribir datos en los registros."""


def tipo_original(error):
    """Nombre del tipo de la excepción que empezó el fallo.

    Solo el tipo: el mensaje puede llevar la URL, la clave o el texto buscado.
    """
    vistos = set()
    while id(error) not in vistos:
        vistos.add(id(error))
        anterior = error.__cause__ or error.__context__
        if anterior is None:
            break
        error = anterior
    return type(error).__name__

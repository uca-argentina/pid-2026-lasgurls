from sqlalchemy import select, delete
from base_datos.configuracion import Session
from base_datos.gasto_tabla import GastoTabla
from base_datos.gasto_partes_tabla import GastoPartesTabla
from base_datos.pago_deuda_tabla import PagoDeudaTabla
from base_datos.juntada_tabla import JuntadaTabla
from base_datos.juntada_invitados_tabla import JuntadaInvitadosTabla
from base_datos.usuario_tabla import UsuarioTabla
from base_datos.notificacion_acciones import participantes
from dominio.saldos import calcular_saldos, simplificar, ajustar_pagos


def guardar(gasto, ahora):
    """Guarda el gasto y sus partes. Devuelve el id, o None si alguien del gasto no participa de la juntada."""
    with Session() as sesion:
        juntada = sesion.get(JuntadaTabla, gasto.juntada_id)
        if juntada is None:
            return None
        personas = set(participantes(sesion, juntada))
        if (
            gasto.creador_id not in personas
            or gasto.pagador_id not in personas
            or not set(gasto.participantes_ids) <= personas
        ):
            return None
        fila = GastoTabla(
            juntada_id=gasto.juntada_id,
            creador_id=gasto.creador_id,
            pagador_id=gasto.pagador_id,
            descripcion=gasto.descripcion,
            monto=gasto.monto,
            fecha_hora=ahora,
        )
        sesion.add(fila)
        sesion.flush()  # para que fila.id tenga valor antes de agregar las partes
        for usuario_id, monto in gasto.reparto.items():
            sesion.add(GastoPartesTabla(gasto_id=fila.id, usuario_id=usuario_id, monto=monto))
        sesion.commit()
        return fila.id


def borrar(gasto_id, usuario_id):
    """Solo quien cargó el gasto puede borrarlo. Después ajusta los pagos que ya se habían registrado."""
    with Session() as sesion:
        gasto = sesion.get(GastoTabla, gasto_id)
        if gasto is None or gasto.creador_id != usuario_id:
            return False
        juntada_id = gasto.juntada_id
        sesion.execute(delete(GastoPartesTabla).where(GastoPartesTabla.gasto_id == gasto_id))
        sesion.delete(gasto)
        sesion.flush()
        _ajustar_pagos_de_juntada(sesion, juntada_id)
        sesion.commit()
        return True


def borrar_de_juntada(sesion, juntada_id):
    """Borra todos los gastos, partes y pagos de una juntada (se usa al cancelar la juntada)."""
    gastos_ids = select(GastoTabla.id).where(GastoTabla.juntada_id == juntada_id)
    sesion.execute(delete(GastoPartesTabla).where(GastoPartesTabla.gasto_id.in_(gastos_ids)))
    sesion.execute(delete(GastoTabla).where(GastoTabla.juntada_id == juntada_id))
    sesion.execute(delete(PagoDeudaTabla).where(PagoDeudaTabla.juntada_id == juntada_id))


def _pagos_de_juntada(sesion, juntada_id):
    consulta = (
        select(PagoDeudaTabla)
        .where(PagoDeudaTabla.juntada_id == juntada_id)
        .order_by(PagoDeudaTabla.fecha_hora, PagoDeudaTabla.id)
    )
    return sesion.scalars(consulta).all()


def _pago_a_diccionario(fila):
    return {"deudor_id": fila.deudor_id, "acreedor_id": fila.acreedor_id, "monto": fila.monto}


def _ajustar_pagos_de_juntada(sesion, juntada_id):
    filas = _pagos_de_juntada(sesion, juntada_id)
    pagos = [_pago_a_diccionario(fila) for fila in filas]
    for fila, monto in zip(filas, ajustar_pagos(_gastos_de_juntada(sesion, juntada_id), pagos)):
        if monto == 0:
            sesion.delete(fila)
        elif monto != fila.monto:
            fila.monto = monto


def _gastos_de_juntada(sesion, juntada_id):
    """Gastos de una juntada en el formato que usa dominio/saldos.py."""
    gastos = []
    for fila in sesion.scalars(select(GastoTabla).where(GastoTabla.juntada_id == juntada_id)).all():
        partes = sesion.scalars(select(GastoPartesTabla).where(GastoPartesTabla.gasto_id == fila.id)).all()
        gastos.append(
            {
                "pagador_id": fila.pagador_id,
                "monto": fila.monto,
                "partes": [{"usuario_id": parte.usuario_id, "monto": parte.monto} for parte in partes],
            }
        )
    return gastos


def _transferencias_pendientes(sesion, juntada_id):
    gastos = _gastos_de_juntada(sesion, juntada_id)
    pagos = [_pago_a_diccionario(fila) for fila in _pagos_de_juntada(sesion, juntada_id)]
    return simplificar(calcular_saldos(gastos, pagos))


def personas_de_juntadas(juntadas_ids):
    """{juntada_id: [{"id", "nombre"}]} con el organizador primero y después los invitados que no rechazaron."""
    if not juntadas_ids:
        return {}
    with Session() as sesion:
        personas = {}
        consulta_organizadores = (
            select(JuntadaTabla.id, UsuarioTabla.id, UsuarioTabla.nombre)
            .join(UsuarioTabla, UsuarioTabla.id == JuntadaTabla.organizador_id)
            .where(JuntadaTabla.id.in_(juntadas_ids))
        )
        for juntada_id, usuario_id, nombre in sesion.execute(consulta_organizadores).all():
            personas[juntada_id] = [{"id": usuario_id, "nombre": nombre}]
        consulta_invitados = (
            select(JuntadaInvitadosTabla.juntada_id, UsuarioTabla.id, UsuarioTabla.nombre)
            .join(UsuarioTabla, UsuarioTabla.id == JuntadaInvitadosTabla.usuario_id)
            .where(JuntadaInvitadosTabla.juntada_id.in_(juntadas_ids), JuntadaInvitadosTabla.estado != "No")
            .order_by(UsuarioTabla.nombre)
        )
        for juntada_id, usuario_id, nombre in sesion.execute(consulta_invitados).all():
            personas.setdefault(juntada_id, []).append({"id": usuario_id, "nombre": nombre})
        return personas


def obtener_de_juntadas(juntadas_ids):
    """Gastos de varias juntadas, como diccionarios con sus partes."""
    if not juntadas_ids:
        return []
    with Session() as sesion:
        consulta_gastos = (
            select(GastoTabla, UsuarioTabla.nombre)
            .join(UsuarioTabla, UsuarioTabla.id == GastoTabla.pagador_id)
            .where(GastoTabla.juntada_id.in_(juntadas_ids))
            .order_by(GastoTabla.fecha_hora, GastoTabla.id)
        )
        gastos = []
        por_id = {}
        for fila, pagador in sesion.execute(consulta_gastos).all():
            gasto = {
                "id": fila.id,
                "juntada_id": fila.juntada_id,
                "creador_id": fila.creador_id,
                "pagador_id": fila.pagador_id,
                "pagador": pagador,
                "descripcion": fila.descripcion,
                "monto": fila.monto,
                "partes": [],
            }
            gastos.append(gasto)
            por_id[fila.id] = gasto
        if not gastos:
            return []
        consulta_partes = (
            select(GastoPartesTabla, UsuarioTabla.nombre)
            .join(UsuarioTabla, UsuarioTabla.id == GastoPartesTabla.usuario_id)
            .where(GastoPartesTabla.gasto_id.in_(list(por_id)))
            .order_by(UsuarioTabla.nombre)
        )
        for parte, nombre in sesion.execute(consulta_partes).all():
            por_id[parte.gasto_id]["partes"].append(
                {"usuario_id": parte.usuario_id, "nombre": nombre, "monto": parte.monto}
            )
        return gastos


def saldos_de_juntadas(juntadas_ids):
    """{juntada_id: {"pendientes": [...], "saldadas": [...]}}"""
    if not juntadas_ids:
        return {}
    with Session() as sesion:
        resultado = {juntada_id: {"pendientes": [], "saldadas": []} for juntada_id in juntadas_ids}
        nombres = dict(sesion.execute(select(UsuarioTabla.id, UsuarioTabla.nombre)).all())
        for juntada_id in juntadas_ids:
            for deudor_id, acreedor_id, monto in _transferencias_pendientes(sesion, juntada_id):
                resultado[juntada_id]["pendientes"].append(
                    {
                        "deudor_id": deudor_id,
                        "deudor": nombres.get(deudor_id, ""),
                        "acreedor_id": acreedor_id,
                        "acreedor": nombres.get(acreedor_id, ""),
                        "monto": monto,
                    }
                )
        consulta_pagos = (
            select(PagoDeudaTabla)
            .where(PagoDeudaTabla.juntada_id.in_(juntadas_ids))
            .order_by(PagoDeudaTabla.fecha_hora, PagoDeudaTabla.id)
        )
        for pago in sesion.scalars(consulta_pagos).all():
            resultado[pago.juntada_id]["saldadas"].append(
                {
                    "deudor_id": pago.deudor_id,
                    "deudor": nombres.get(pago.deudor_id, ""),
                    "acreedor_id": pago.acreedor_id,
                    "acreedor": nombres.get(pago.acreedor_id, ""),
                    "monto": pago.monto,
                    "fecha_hora": pago.fecha_hora,
                }
            )
        return resultado


def saldar_deuda(juntada_id, usuario_id, deudor_id, acreedor_id, monto, ahora):
    """Registra que se pagó una deuda. Devuelve None si se registró, o el motivo por el que no se pudo."""
    with Session() as sesion:
        if sesion.get(JuntadaTabla, juntada_id) is None:
            return "La juntada no existe"
        if usuario_id not in (deudor_id, acreedor_id):
            return "Solo quienes forman parte de la deuda pueden marcarla como saldada"
        if (deudor_id, acreedor_id, monto) not in _transferencias_pendientes(sesion, juntada_id):
            return "Esa deuda cambió o ya estaba saldada"
        sesion.add(
            PagoDeudaTabla(
                juntada_id=juntada_id,
                deudor_id=deudor_id,
                acreedor_id=acreedor_id,
                registrado_por_id=usuario_id,
                monto=monto,
                fecha_hora=ahora,
            )
        )
        sesion.commit()
        return None

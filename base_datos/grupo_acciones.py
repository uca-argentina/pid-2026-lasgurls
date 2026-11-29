from sqlalchemy import select, delete
from base_datos.configuracion import Session
from base_datos.grupo_tabla import GrupoTabla
from base_datos.grupo_miembros_tabla import GrupoMiembrosTabla
from base_datos.usuario_tabla import UsuarioTabla
from base_datos.solicitud_acciones import obtener_ids_de_amigos


def guardar(grupo):
    with Session() as sesion:
        fila = GrupoTabla(creador_id=grupo.creador_id, nombre=grupo.nombre)
        sesion.add(fila)
        sesion.flush()  # para que fila.id tenga valor antes de agregar los miembros
        for miembro_id in grupo.miembros_ids:
            sesion.add(GrupoMiembrosTabla(grupo_id=fila.id, usuario_id=miembro_id))
        sesion.commit()
        return fila.id


def borrar(grupo_id, creador_id):
    with Session() as sesion:
        grupo = sesion.get(GrupoTabla, grupo_id)
        if grupo is None or grupo.creador_id != creador_id:
            return False
        sesion.execute(delete(GrupoMiembrosTabla).where(GrupoMiembrosTabla.grupo_id == grupo_id))
        sesion.delete(grupo)
        sesion.commit()
        return True


def obtener_de_usuario(usuario_id):
    """Grupos que creó el usuario. Devuelve [(grupo, [miembros])]; solo incluye a los miembros que siguen siendo amigos."""
    amigos_ids = set(obtener_ids_de_amigos(usuario_id))
    with Session() as sesion:
        consulta = (
            select(GrupoTabla, UsuarioTabla)
            .join(GrupoMiembrosTabla, GrupoMiembrosTabla.grupo_id == GrupoTabla.id)
            .join(UsuarioTabla, UsuarioTabla.id == GrupoMiembrosTabla.usuario_id)
            .where(GrupoTabla.creador_id == usuario_id)
            .order_by(GrupoTabla.nombre, UsuarioTabla.nombre)
        )
        grupos = {}
        for grupo, miembro in sesion.execute(consulta).all():
            miembros = grupos.setdefault(grupo.id, (grupo, []))[1]
            if miembro.id in amigos_ids:
                miembros.append(miembro)
        return list(grupos.values())

from base_datos.solicitud_acciones import obtener_ids_de_amigos
from base_datos.usuario_acciones import buscar_por_id

for usuario_id in range(1, 10):
    usuario = buscar_por_id(usuario_id)
    if usuario is None:
        continue
    amigos_ids = obtener_ids_de_amigos(usuario_id)
    nombres_amigos = [buscar_por_id(a).nombre for a in amigos_ids if buscar_por_id(a) is not None]
    print(f"{usuario_id} {usuario.nombre}: amigos = {amigos_ids} ({nombres_amigos})")

"""
e2e del panel de administración: alta y baja de mascotas, errores del
formulario, fotos y revisión de solicitudes (confirmación y doble envío).
"""

import io
import re

import pytest
from PIL import Image
from playwright.sync_api import expect

from app import db, fotos
from app.models import Mascota, Solicitud, Usuario
from tests.e2e.conftest import (
    ADMIN,
    ADOPTANTE,
    iniciar_sesion,
    pulsar_seguido,
    registrar_envios,
)

pytestmark = pytest.mark.e2e


def test_admin_crea_y_borra_mascota(page, errores_js):
    iniciar_sesion(page, *ADMIN)

    page.goto('/mascotas/admin/nueva')
    page.get_by_label('Nombre').fill('Rex')
    page.get_by_label('Especie').fill('Perro')
    page.get_by_label('Descripción').fill('Perro grande y bonachón')
    page.get_by_role('button', name='Crear mascota').click()
    expect(page.get_by_text('Se ha creado la ficha de Rex.')).to_be_visible()

    # Cancelar la confirmación no borra nada; el mensaje nombra a la mascota (P-43)
    dialogos = []
    page.once('dialog', lambda dialog: (dialogos.append(dialog.message), dialog.dismiss()))
    page.get_by_role('button', name='Eliminar a Rex').click()
    expect(page.get_by_role('button', name='Eliminar a Rex')).to_be_visible()
    assert dialogos == ['¿Eliminar a Rex? Su ficha se borrará y no se puede deshacer.']
    # ... ni deja el formulario bloqueado como «enviando»
    expect(page.locator('form[aria-busy="true"]')).to_have_count(0)

    # Aceptarla envía el formulario (con su token CSRF)
    page.once('dialog', lambda dialog: dialog.accept())
    page.get_by_role('button', name='Eliminar a Rex').click()
    expect(page.get_by_text('Se ha eliminado a Rex.')).to_be_visible()
    expect(page.get_by_role('rowheader', name='Rex')).to_have_count(0)


def test_alta_de_mascota_con_error_conserva_lo_escrito(page, errores_js):
    """Regresión P-02: el servidor rechaza la descripción y el formulario sigue relleno."""
    iniciar_sesion(page, *ADMIN)

    page.goto('/mascotas/admin/nueva')
    page.get_by_label('Nombre').fill('Lur')
    page.get_by_label('Especie').fill('Gato')
    page.get_by_label('Raza').fill('Europeo')
    page.get_by_label('Hembra').check()
    page.get_by_label('Descripción').fill('Corta')
    page.get_by_label('Vacunado').check()
    page.get_by_role('button', name='Crear mascota').click()

    descripcion = page.get_by_label('Descripción')
    expect(descripcion).to_have_attribute('aria-invalid', 'true')
    expect(page.locator('#descripcion-error')).to_have_text('Error: La descripción debe tener al menos 10 caracteres.')
    expect(descripcion).to_have_value('Corta')
    expect(page.get_by_label('Nombre')).to_have_value('Lur')
    expect(page.get_by_label('Raza')).to_have_value('Europeo')
    expect(page.get_by_label('Hembra')).to_be_checked()
    expect(page.get_by_label('Vacunado')).to_be_checked()

    descripcion.fill('Gata tímida pero muy cariñosa')
    page.get_by_role('button', name='Crear mascota').click()
    expect(page.get_by_text('Se ha creado la ficha de Lur.')).to_be_visible()


def test_foto_demasiado_grande_no_se_envia(page, errores_js):
    """El servidor no puede conservar los datos de un 413: el navegador lo evita antes."""
    iniciar_sesion(page, *ADMIN)

    page.goto('/mascotas/admin/nueva')
    page.get_by_label('Nombre').fill('Bolt')
    foto = page.get_by_label('Foto de la mascota')
    # Justo por debajo de 5 MB: con el resto del formulario la petición daría 413
    foto.set_input_files({'name': 'grande.png', 'mimeType': 'image/png',
                          'buffer': b'0' * (5 * 1024 * 1024 - 1024)})

    mensaje = 'La foto ocupa más de 5 MB. Elige otra más pequeña o quita el archivo para usar una URL.'
    assert foto.evaluate('campo => campo.validationMessage') == mensaje
    expect(page.locator('#foto-error')).to_have_text(f'Error: {mensaje}')
    expect(foto).to_have_attribute('aria-invalid', 'true')
    expect(foto).to_have_attribute('aria-describedby', 'foto-error foto-ayuda')
    page.get_by_role('button', name='Crear mascota').click()
    expect(page).to_have_url(re.compile(r'/mascotas/admin/nueva$'))
    expect(page.get_by_label('Nombre')).to_have_value('Bolt')
    # El envío no llegó a salir: el formulario no queda bloqueado
    expect(page.locator('form[aria-busy="true"]')).to_have_count(0)

    # Quitar el archivo (para usar una URL) borra el aviso y sus marcas
    foto.set_input_files([])
    assert foto.evaluate('campo => campo.validationMessage') == ''
    expect(page.locator('#foto-error')).to_have_count(0)
    expect(foto).not_to_have_attribute('aria-invalid', 'true')
    expect(foto).to_have_attribute('aria-describedby', 'foto-ayuda')


def test_elegir_otra_foto_quita_el_error_del_servidor(page, errores_js):
    """Tras un 400 con foto rechazada se avisa de volver a elegirla; al elegirla, el error se va."""
    iniciar_sesion(page, *ADMIN)

    page.goto('/mascotas/admin/nueva')
    page.get_by_label('Nombre').fill('Kira')
    page.get_by_label('Especie').fill('Perro')
    page.get_by_label('Descripción').fill('Perra activa que adora correr')
    foto = page.get_by_label('Foto de la mascota')
    foto.set_input_files({'name': 'kira.png', 'mimeType': 'image/png', 'buffer': b'no es una imagen'})
    page.get_by_role('button', name='Crear mascota').click()

    expect(page.locator('#foto-error')).to_have_text(
        'Error: No hemos podido usar esa imagen. Sube un archivo JPG, PNG, GIF o WebP.')
    expect(page.locator('#foto-aviso')).to_be_visible()
    expect(foto).to_have_attribute('aria-describedby', 'foto-error foto-aviso foto-ayuda')
    expect(page.get_by_label('Nombre')).to_have_value('Kira')

    foto.set_input_files({'name': 'otra.png', 'mimeType': 'image/png', 'buffer': b'0' * 10})
    expect(page.locator('#foto-error')).to_have_count(0)
    expect(foto).to_have_attribute('aria-describedby', 'foto-aviso foto-ayuda')
    expect(foto).not_to_have_attribute('aria-invalid', 'true')


def test_foto_subida_se_ve_en_la_ficha(page, errores_js):
    """Backend local: la foto se guarda y la app la sirve en /fotos/<clave> sin que la CSP la bloquee."""
    iniciar_sesion(page, *ADMIN)

    page.goto('/mascotas/admin/nueva')
    page.get_by_label('Nombre').fill('Nala')
    page.get_by_label('Especie').fill('Gato')
    page.get_by_label('Descripción').fill('Gata tranquila que busca sofá')
    buffer = io.BytesIO()
    Image.new('RGB', (40, 30), 'orange').save(buffer, format='PNG')
    page.get_by_label('Foto de la mascota').set_input_files(
        {'name': 'nala.png', 'mimeType': 'image/png', 'buffer': buffer.getvalue()})
    page.get_by_role('button', name='Crear mascota').click()
    expect(page.get_by_text('Se ha creado la ficha de Nala.')).to_be_visible()

    page.goto('/mascotas/catalogo')
    foto = page.get_by_role('img', name='Foto de Nala')
    expect(foto).to_have_count(1)
    expect(foto).to_have_attribute('src', re.compile(r'^/fotos/'))
    # Con srcset, naturalWidth es el ancho de la variante dividido por su densidad: basta con que cargue
    expect(foto).to_have_js_property('complete', True)
    assert foto.evaluate('imagen => imagen.naturalWidth') > 0


@pytest.fixture
def mascota_temporal(app_e2e):
    """
    Crea mascotas solo para el test (devuelve su id) y las borra al acabar:
    la BD de los e2e es de toda la sesión, y el catálogo y la lista del panel
    de otros tests cuentan con sus mascotas en la primera página.
    """
    creadas = []

    def crear(nombre, **datos):
        with app_e2e.app_context():
            mascota = Mascota(nombre=nombre, especie='Gato', descripcion='Gata tranquila que busca un hogar',
                              **datos)
            db.session.add(mascota)
            db.session.commit()
            creadas.append(mascota.id)
            return mascota.id

    yield crear
    with app_e2e.app_context():
        for mascota_id in creadas:
            mascota = db.session.get(Mascota, mascota_id)
            foto = mascota.foto_url
            db.session.delete(mascota)
            db.session.commit()
            # Las subidas en el test no deben quedar huérfanas en FOTOS_DIR (las externas se ignoran)
            fotos.borrar_foto(foto)


def _png(ancho=40, alto=30, color='orange'):
    buffer = io.BytesIO()
    Image.new('RGB', (ancho, alto), color).save(buffer, format='PNG')
    return buffer.getvalue()


def test_editar_subiendo_una_foto_la_previsualiza_y_la_ficha_la_muestra(page, errores_js, mascota_temporal):
    """B5.2 (P-40): backend local; la vista previa es un data: (la CSP no admite blob:) y se anuncia."""
    mascota_id = mascota_temporal('Olivia')
    iniciar_sesion(page, *ADMIN)
    page.goto(f'/mascotas/admin/editar/{mascota_id}')
    expect(page.get_by_role('heading', level=1)).to_have_text('Editar a Olivia')

    previa = page.locator('#foto-vista-previa')
    expect(previa).to_be_hidden()
    page.get_by_label('Foto de la mascota').set_input_files(
        {'name': 'olivia.png', 'mimeType': 'image/png', 'buffer': _png()})

    imagen = previa.get_by_role('img', name='Foto elegida: olivia.png')
    expect(imagen).to_be_visible()
    expect(imagen).to_have_attribute('src', re.compile(r'^data:image/png;base64,'))
    expect(page.locator('#foto-vista-previa-estado')).to_have_text('Vista previa de olivia.png lista.')

    page.get_by_role('button', name='Guardar cambios').click()
    expect(page.get_by_text('Se han guardado los cambios de Olivia.')).to_be_visible()

    page.goto(f'/mascotas/{mascota_id}')
    foto = page.get_by_role('img', name='Foto de Olivia')
    expect(foto).to_have_attribute('src', re.compile(r'^/fotos/'))
    expect(foto).to_have_js_property('complete', True)
    assert foto.evaluate('imagen => imagen.naturalWidth') > 0

    # En la edición sale ahora como foto actual, y elegir otra avisa de que la sustituirá
    page.goto(f'/mascotas/admin/editar/{mascota_id}')
    expect(page.get_by_role('img', name='Foto actual de Olivia, gato')).to_be_visible()
    page.get_by_label('Foto de la mascota').set_input_files(
        {'name': 'otra.png', 'mimeType': 'image/png', 'buffer': _png(color='teal')})
    expect(previa).to_contain_text('Vista previa: sustituirá a la foto actual al guardar')
    expect(previa.get_by_role('img')).to_have_count(1)


def test_vista_previa_se_quita_y_no_muestra_lo_que_no_es_imagen(page, errores_js):
    iniciar_sesion(page, *ADMIN)
    page.goto('/mascotas/admin/nueva')
    foto = page.get_by_label('Foto de la mascota')
    previa = page.locator('#foto-vista-previa')
    estado = page.locator('#foto-vista-previa-estado')

    foto.set_input_files({'name': 'a.png', 'mimeType': 'image/png', 'buffer': _png()})
    expect(previa).to_be_visible()
    # Quitar el archivo quita la vista previa
    foto.set_input_files([])
    expect(previa).to_be_hidden()
    expect(previa.get_by_role('img')).to_have_count(0)

    # Un archivo que el navegador no sabe pintar no se muestra, y se dice
    foto.set_input_files({'name': 'rota.png', 'mimeType': 'image/png', 'buffer': b'no es una imagen'})
    expect(estado).to_have_text('No se puede mostrar la vista previa de rota.png.')
    expect(previa).to_be_hidden()

    # Un archivo que no es una imagen tampoco, y se dice por qué (WCAG 4.1.3)
    foto.set_input_files({'name': 'notas.txt', 'mimeType': 'text/plain', 'buffer': b'hola'})
    expect(estado).to_have_text('No se puede mostrar la vista previa de notas.txt. No es una imagen.')
    expect(previa).to_be_hidden()

    # Ni uno demasiado grande: solo su error
    foto.set_input_files({'name': 'grande.png', 'mimeType': 'image/png', 'buffer': b'0' * (5 * 1024 * 1024)})
    expect(page.locator('#foto-error')).to_be_visible()
    expect(previa).to_be_hidden()


def test_error_de_validacion_lleva_el_foco_al_resumen_y_conserva_lo_escrito(page, errores_js, app_e2e,
                                                                          mascota_temporal):
    """B5.2 (P-16): en edición, el resumen recibe el foco y su enlace lleva al campo."""
    mascota_id = mascota_temporal('Brisa', sexo='Hembra')
    iniciar_sesion(page, *ADMIN)
    page.goto(f'/mascotas/admin/editar/{mascota_id}')
    expect(page.get_by_label('Hembra')).to_be_checked()

    # Una especie que no está en la lista también vale
    page.get_by_label('Especie').fill('Hurón')
    page.get_by_label('Grande').check()
    page.get_by_label('Esterilizado').check()
    page.get_by_label('Descripción').fill('Corta')
    page.get_by_role('button', name='Guardar cambios').click()

    resumen = page.get_by_role('group', name='Revisa estos campos antes de continuar')
    expect(resumen).to_be_focused()
    expect(page.get_by_role('heading', level=1)).to_have_text('Editar a Brisa')
    descripcion = page.get_by_label('Descripción')
    expect(descripcion).to_have_attribute('aria-invalid', 'true')
    expect(descripcion).to_have_value('Corta')
    expect(page.get_by_label('Especie')).to_have_value('Hurón')
    expect(page.get_by_label('Grande')).to_be_checked()
    expect(page.get_by_label('Hembra')).to_be_checked()
    expect(page.get_by_label('Esterilizado')).to_be_checked()
    resumen.get_by_role('link', name='La descripción debe tener al menos 10 caracteres.').click()
    expect(descripcion).to_be_focused()

    descripcion.fill('Hurona juguetona que duerme mucho')
    page.get_by_role('button', name='Guardar cambios').click()
    expect(page.get_by_text('Se han guardado los cambios de Brisa.')).to_be_visible()
    with app_e2e.app_context():
        assert db.session.get(Mascota, mascota_id).especie == 'Hurón'


def test_formulario_sin_javascript_sube_la_foto(browser, base_url, app_e2e, mascota_temporal):
    """Sin JS no hay vista previa, pero nada se rompe: la foto se sube igual."""
    mascota_id = mascota_temporal('Sombra')
    contexto = browser.new_context(java_script_enabled=False, base_url=base_url)
    page = contexto.new_page()
    try:
        iniciar_sesion(page, *ADMIN)
        page.goto(f'/mascotas/admin/editar/{mascota_id}')
        page.get_by_label('Foto de la mascota').set_input_files(
            {'name': 'sombra.png', 'mimeType': 'image/png', 'buffer': _png()})
        expect(page.locator('#foto-vista-previa')).to_be_hidden()
        page.get_by_role('button', name='Guardar cambios').click()
        expect(page.get_by_text('Se han guardado los cambios de Sombra.')).to_be_visible()
        with app_e2e.app_context():
            assert db.session.get(Mascota, mascota_id).foto_url.startswith('/fotos/')
    finally:
        contexto.close()


@pytest.mark.parametrize('ancho', [320, 375])
def test_formulario_de_mascota_en_el_movil_sin_scroll_horizontal(page, errores_js, mascota_temporal, ancho):
    mascota_id = mascota_temporal(f'Estrecha{ancho}', foto_url='/static/img/hero-640.webp')
    iniciar_sesion(page, *ADMIN)
    page.set_viewport_size({'width': ancho, 'height': 800})

    for url in ('/mascotas/admin/nueva', f'/mascotas/admin/editar/{mascota_id}'):
        page.goto(url)
        page.get_by_label('Foto de la mascota').set_input_files(
            {'name': 'ancha.png', 'mimeType': 'image/png', 'buffer': _png(1600, 400)})
        expect(page.locator('#foto-vista-previa')).to_be_visible()
        assert page.evaluate('document.documentElement.scrollWidth') <= ancho, url
        expect(page.get_by_role('button', name=re.compile('^(Crear mascota|Guardar cambios)$'))).to_be_visible()


@pytest.mark.parametrize('ancho', [320, 375])
def test_lista_de_mascotas_en_el_movil_se_desplaza_la_tabla(page, errores_js, ancho):
    """P-23: la página no se desplaza en horizontal; la región de la tabla sí, y llega a Estado y Acciones."""
    iniciar_sesion(page, *ADMIN)
    page.set_viewport_size({'width': ancho, 'height': 800})
    page.goto('/mascotas/admin')

    assert page.evaluate('document.documentElement.scrollWidth') <= ancho
    region = page.get_by_role('region', name='Todas las mascotas')
    # Ninguna columna se oculta
    expect(region.get_by_role('columnheader')).to_have_count(8)
    acciones = region.get_by_role('columnheader', name='Acciones')
    expect(acciones).not_to_be_in_viewport()

    # Con el teclado: la región se enfoca y se desplaza con las flechas
    region.focus()
    expect(region).to_be_focused()
    page.keyboard.press('End')
    for _ in range(40):
        page.keyboard.press('ArrowRight')
    expect(region.get_by_role('columnheader', name='Estado', exact=False)).to_be_in_viewport()
    expect(acciones).to_be_in_viewport()
    assert page.evaluate('document.documentElement.scrollWidth') <= ancho


def test_mascota_con_solicitudes_no_ofrece_eliminar(page, errores_js, app_e2e):
    """P-46: en su lugar se dice cuántas solicitudes tiene y se ofrece marcarla como adoptada."""
    _solicitud_pendiente(app_e2e, 'Trufa')
    iniciar_sesion(page, *ADMIN)
    page.goto('/mascotas/admin')

    fila = page.get_by_role('row').filter(has=page.get_by_role('rowheader', name='Trufa'))
    expect(fila.get_by_role('button', name='Eliminar a Trufa')).to_have_count(0)
    expect(fila.get_by_text('Tiene 1 solicitud')).to_be_visible()
    # Las que no tienen solicitudes sí se pueden eliminar
    expect(page.get_by_role('button', name='Eliminar a Misu')).to_be_visible()
    expect(fila.get_by_role('link', name='Ver la ficha de Trufa')).to_be_visible()

    fila.get_by_role('link', name='Marcar como adoptada a Trufa').click()
    expect(page.get_by_role('button', name='Marcar como adoptada fuera del portal')).to_be_visible()


def _solicitud_pendiente(app_e2e, nombre_mascota):
    """Una mascota nueva con una solicitud pendiente de la adoptante; devuelve su id."""
    with app_e2e.app_context():
        mascota = Mascota(nombre=nombre_mascota, especie='Perro', descripcion='Perro sociable con todo el mundo')
        db.session.add(mascota)
        db.session.flush()
        adoptante = db.session.execute(db.select(Usuario).filter_by(email=ADOPTANTE[0])).scalar_one()
        solicitud = Solicitud(adoptante.id, mascota.id)
        db.session.add(solicitud)
        db.session.commit()
        return solicitud.id


def test_aprobar_cancelado_no_bloquea_y_el_doble_clic_envia_una_vez(page, errores_js, app_e2e, retener):
    """Cancelar la confirmación deja el formulario usable; aceptarla envía una sola vez."""
    solicitud_id = _solicitud_pendiente(app_e2e, 'Bimba')
    iniciar_sesion(page, *ADMIN)
    retencion = retener(f'/solicitudes/admin/revisar/{solicitud_id}')
    page.goto(f'/solicitudes/admin/revisar/{solicitud_id}')
    registrar_envios(page)
    aprobar = page.get_by_role('button', name='Aprobar solicitud')
    formulario = page.get_by_role('form', name='Aprobar')
    dialogos = []

    page.once('dialog', lambda dialog: (dialogos.append(dialog.message), dialog.dismiss()))
    aprobar.click()
    expect(formulario).not_to_have_attribute('aria-busy', 'true')
    assert retencion.recibidos == []

    # El segundo clic llega con el formulario enviando: ni se confirma ni se envía
    boton = aprobar.element_handle()
    page.on('dialog', lambda dialog: (dialogos.append(dialog.message), dialog.accept()))
    resultado = pulsar_seguido(formulario.element_handle(), boton, boton)

    assert resultado == {'enviando': [True, True], 'envios': [True, False, True], 'deshabilitados': False}
    assert len(dialogos) == 2
    retencion.esperar()
    retencion.soltar()
    expect(page.get_by_text('Solicitud aprobada. Ana ha adoptado a Bimba.')).to_be_visible()
    assert [envio['accion'] for envio in retencion.recibidos] == ['aprobar']


def test_rechazar_sin_motivo_no_bloquea_el_formulario(page, errores_js, app_e2e):
    """La validación HTML5 (motivo obligatorio) impide el envío y no deja el formulario «enviando»."""
    solicitud_id = _solicitud_pendiente(app_e2e, 'Coco')
    iniciar_sesion(page, *ADMIN)
    page.goto(f'/solicitudes/admin/revisar/{solicitud_id}')
    formulario = page.get_by_role('form', name='Rechazar')

    dialogos = []
    page.on('dialog', lambda dialog: (dialogos.append(dialog.message),
                                      dialog.dismiss() if len(dialogos) == 1 else dialog.accept()))
    # Sin motivo, el navegador no llega a enviar: ni confirma ni queda «enviando»
    page.get_by_role('button', name='Rechazar solicitud').click()
    expect(formulario).not_to_have_attribute('aria-busy', 'true')
    assert dialogos == []

    # Rechazar tampoco se deshace: pide confirmación, y cancelarla no envía (WCAG 3.3.4)
    page.get_by_label('Motivo del rechazo').fill('Buscamos una casa con jardín')
    page.get_by_role('button', name='Rechazar solicitud').click()
    expect(formulario).not_to_have_attribute('aria-busy', 'true')
    assert dialogos == ['¿Rechazar la solicitud de Ana para Coco? Ana verá el motivo. No se puede deshacer.']
    expect(page.get_by_label('Motivo del rechazo')).to_have_value('Buscamos una casa con jardín')

    page.get_by_role('button', name='Rechazar solicitud').click()
    expect(page.get_by_text('Solicitud rechazada.')).to_be_visible()
    assert len(dialogos) == 2


def _candidata(app_e2e, mascota_nombre, email, nombre):
    """Otra solicitud pendiente para la mascota `mascota_nombre`, de un usuario nuevo."""
    with app_e2e.app_context():
        mascota = db.session.execute(db.select(Mascota).filter_by(nombre=mascota_nombre)).scalar_one()
        usuario = Usuario(email=email, nombre=nombre, password='clave-candidata-e2e')
        db.session.add(usuario)
        db.session.flush()
        solicitud = Solicitud(usuario.id, mascota.id)
        db.session.add(solicitud)
        db.session.commit()
        return solicitud.id


def test_aprobar_con_confirmacion_rechaza_solas_las_demas(page, errores_js, app_e2e):
    """B5.3 (P-40): desde el menú con su contador, aprobar avisa y rechaza a las demás candidatas."""
    solicitud_id = _solicitud_pendiente(app_e2e, 'Nuka')
    otra_id = _candidata(app_e2e, 'Nuka', 'berta@e2e.test', 'Berta')
    iniciar_sesion(page, *ADMIN)

    page.get_by_role('button', name='Admin').click()
    page.get_by_role('link', name=re.compile(r'^Gestionar solicitudes \(\d+ pendientes?\)$')).click()
    expect(page.get_by_role('heading', level=1)).to_have_text('Gestión de solicitudes')
    page.get_by_role('link', name='Revisar la solicitud de Ana para Nuka').click()

    candidatas = page.get_by_role('region', name='Otras solicitudes para Nuka')
    expect(candidatas.get_by_role('link', name='Ver la solicitud de Berta')).to_be_visible()
    expect(page.get_by_text('Se rechazará automáticamente 1 solicitud pendiente.')).to_be_visible()

    dialogos = []
    page.once('dialog', lambda dialog: (dialogos.append(dialog.message), dialog.accept()))
    page.get_by_role('button', name='Aprobar solicitud').click()
    expect(page.get_by_text('Solicitud aprobada. Ana ha adoptado a Nuka.')).to_be_visible()
    assert 'Nuka pasará a «Adoptada»' in dialogos[0]
    assert 'Se rechazará automáticamente 1 solicitud pendiente.' in dialogos[0]

    with app_e2e.app_context():
        assert db.session.get(Solicitud, solicitud_id).estado == 'aprobada'
        assert db.session.get(Solicitud, otra_id).estado == 'rechazada'
    page.goto(f'/solicitudes/admin/revisar/{otra_id}')
    expect(page.get_by_role('heading', level=1)).to_have_text('Solicitud de Berta para Nuka')
    expect(page.get_by_role('button', name='Rechazar solicitud')).to_have_count(0)


def test_rechazar_sin_motivo_da_error_en_el_campo(page, errores_js, app_e2e):
    """B5.3 (P-40): un motivo en blanco supera el `required` del navegador, pero no al servidor."""
    solicitud_id = _solicitud_pendiente(app_e2e, 'Pipa')
    iniciar_sesion(page, *ADMIN)
    page.goto(f'/solicitudes/admin/revisar/{solicitud_id}')

    page.get_by_label('Motivo del rechazo').fill('   ')
    page.once('dialog', lambda dialog: dialog.accept())
    page.get_by_role('button', name='Rechazar solicitud').click()

    resumen = page.get_by_role('group', name='Revisa estos campos antes de continuar')
    expect(resumen).to_be_focused()
    motivo = page.get_by_label('Motivo del rechazo')
    expect(motivo).to_have_attribute('aria-invalid', 'true')
    expect(page.locator('#motivo-error')).to_contain_text('Escribe el motivo del rechazo')
    resumen.get_by_role('link').click()
    expect(motivo).to_be_focused()
    with app_e2e.app_context():
        assert db.session.get(Solicitud, solicitud_id).estado == 'pendiente'


@pytest.mark.parametrize('ancho', [320, 375])
def test_solicitudes_del_admin_sin_scroll_horizontal(page, errores_js, app_e2e, ancho):
    """B5.3 (P-23): la tabla se desplaza dentro de su región; la página no."""
    solicitud_id = _solicitud_pendiente(app_e2e, f'Movil{ancho}')
    iniciar_sesion(page, *ADMIN)
    page.set_viewport_size({'width': ancho, 'height': 800})

    page.goto('/solicitudes/admin')
    region = page.get_by_role('region', name=re.compile('solicitudes', re.I))
    expect(region).to_be_visible()
    assert page.evaluate('document.documentElement.scrollWidth') <= ancho
    # La acción de la última columna se alcanza desplazando la región
    accion = page.get_by_role('link', name=f'Revisar la solicitud de Ana para Movil{ancho}')
    accion.focus()
    expect(accion).to_be_in_viewport()
    assert page.evaluate('document.documentElement.scrollWidth') <= ancho

    page.goto(f'/solicitudes/admin/revisar/{solicitud_id}')
    expect(page.get_by_role('button', name='Aprobar solicitud')).to_be_visible()
    assert page.evaluate('document.documentElement.scrollWidth') <= ancho

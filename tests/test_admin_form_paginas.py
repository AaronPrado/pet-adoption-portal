"""
Formulario de mascota del panel de admin sin Bootstrap (B5.2: P-16, P-32):
macros de formulario con resumen de errores, especie con `datalist`, vista
previa de la foto y, en edición, la foto actual y el estado con sus macros.
"""

import io
import re
from pathlib import Path

import pytest
from PIL import Image
from sqlalchemy import event, update
from werkzeug.datastructures import FileStorage

from app import db, fotos
from app.models import Mascota, Solicitud, Usuario

NUEVA = '/mascotas/admin/nueva'
RAIZ = Path(__file__).resolve().parent.parent
PLANTILLA = RAIZ / 'app/templates/mascotas/admin/form.html'
CSS = RAIZ / 'app/static/css/paginas/admin-form.css'
CLASES_BOOTSTRAP = re.compile(r'class="[^"]*\b(btn(-\w+)?|card(-\w+)?|col-\w+|row|badge|bg-\w+|alert|container|'
                              r'form-(control|select|label|text|check(-\w+)?)|invalid-feedback|is-invalid|'
                              r'text-muted|rounded|mb-\d|mt-\d|d-none|d-flex|d-block)\b')
FICHA = {'nombre': 'Rocky', 'especie': 'Perro', 'descripcion': 'Perro tranquilo y cariñoso', 'edad_aprox': '5'}


def editar(mascota):
    return f'/mascotas/admin/editar/{mascota.id}'


def html_de(client, url=NUEVA, codigo=200):
    respuesta = client.get(url)
    assert respuesta.status_code == codigo, url
    return respuesta.data.decode()


def png():
    buffer = io.BytesIO()
    Image.new('RGB', (4, 3), 'red').save(buffer, format='PNG')
    return buffer.getvalue()


def formularios(html):
    """HTML de cada <form> del contenido (sin el de cerrar sesión de la cabecera)."""
    contenido = html.split('<main', 1)[1].split('</main>', 1)[0]
    return re.findall(r'<form\b.*?</form>', contenido, re.S)


def opciones_datalist(html):
    lista = re.search(r'<datalist id="especies-existentes">(.*?)</datalist>', html, re.S)
    assert lista, 'sin datalist de especies'
    return re.findall(r'<option value="([^"]*)">', lista.group(1))


def consultas(client, url):
    total = []
    contar = lambda *args, **kwargs: total.append(args[2])  # noqa: E731
    event.listen(db.engine, 'before_cursor_execute', contar)
    try:
        assert client.get(url).status_code == 200
    finally:
        event.remove(db.engine, 'before_cursor_execute', contar)
    return total


class TestPagina:

    def test_alta_con_la_base_nueva_y_un_solo_h1(self, client, auth_headers_admin):
        html = html_de(client)

        assert PLANTILLA.read_text(encoding='utf-8').startswith('{% extends "base.html" %}')
        assert 'bootstrap' not in html.lower()
        assert not CLASES_BOOTSTRAP.search(html)
        assert html.count('<h1') == 1
        assert '<h1>Nueva mascota</h1>' in html
        assert '<title>Nueva mascota - ' in html
        assert 'css/paginas/admin-form.css' in html
        assert 'autofocus' not in html

    def test_edicion_nombra_a_la_mascota(self, client, auth_headers_admin, mascota_disponible):
        html = html_de(client, editar(mascota_disponible))

        assert not CLASES_BOOTSTRAP.search(html)
        assert html.count('<h1') == 1
        assert '<h1>Editar a Cerbero</h1>' in html
        assert '<title>Editar a Cerbero - ' in html

    def test_volver_a_la_lista(self, client, auth_headers_admin):
        html = html_de(client)

        assert '<a class="cabecera-pagina__volver" href="/mascotas/admin">Volver a gestión de mascotas</a>' in html

    def test_botones_del_sistema(self, client, auth_headers_admin, mascota_disponible):
        assert '<button type="submit" class="boton boton--primario">Crear mascota</button>' in html_de(client)
        html = html_de(client, editar(mascota_disponible))
        assert '<button type="submit" class="boton boton--primario">Guardar cambios</button>' in html
        assert '<a class="boton boton--secundario" href="/mascotas/admin">Cancelar</a>' in html

    def test_campos_con_las_macros(self, client, auth_headers_admin):
        html = html_de(client)

        assert html.count('class="leyenda-obligatorios"') == 1
        for campo in ('nombre', 'especie', 'descripcion'):
            assert re.search(rf'<label class="campo__etiqueta" for="{campo}">[^<]+'
                             r'<span class="campo__obligatorio" aria-hidden="true">\*</span></label>', html), campo
            assert re.search(rf'id="{campo}" name="{campo}" required', html), campo
        assert re.search(r'<input class="campo__control" type="number" id="edad_aprox" name="edad_aprox"'
                         r'[^>]*min="0"[^>]*max="30"', html)
        assert '<p id="descripcion-ayuda" class="campo__ayuda">' in html
        # Sin instrucciones escondidas en placeholder (P-16)
        assert 'placeholder=' not in html

    def test_sexo_y_tamano_con_grupo_opciones(self, client, auth_headers_admin):
        html = html_de(client)

        for nombre, leyenda in (('sexo', 'Sexo'), ('tamano', 'Tamaño')):
            assert re.search(rf'<fieldset id="{nombre}" tabindex="-1" class="grupo-opciones">\s*'
                             rf'<legend class="grupo-opciones__leyenda">{leyenda}</legend>', html), nombre
            # Sin especificar es la opción por defecto en el alta
            assert re.search(rf'type="radio" id="{nombre}_" name="{nombre}" value="" checked>', html), nombre
        assert 'type="radio" id="tamano_Mediano" name="tamano" value="Mediano">' in html
        assert '<select' not in html

    def test_edicion_marca_el_sexo_y_tamano_guardados(self, client, auth_headers_admin, mascota_disponible):
        html = html_de(client, editar(mascota_disponible))

        assert 'id="sexo_Macho" name="sexo" value="Macho" checked>' in html
        assert 'id="tamano_Pequeño" name="tamano" value="Pequeño" checked>' in html
        assert 'id="sexo_" name="sexo" value="">' in html

    def test_casillas_de_salud_en_un_grupo(self, client, auth_headers_admin):
        html = html_de(client)

        grupo = re.search(r'<fieldset class="grupo-opciones">\s*<legend class="grupo-opciones__leyenda">Salud</legend>'
                          r'(.*?)</fieldset>', html, re.S)
        assert grupo
        for casilla, texto in (('vacunado', 'Vacunado'), ('esterilizado', 'Esterilizado')):
            assert (f'<input class="opcion__control" type="checkbox" id="{casilla}" name="{casilla}">'
                    in grupo.group(1))
            assert f'<label class="opcion__etiqueta" for="{casilla}">{texto}</label>' in grupo.group(1)

    def test_css_solo_con_tokens_y_en_capa(self):
        codigo = re.sub(r'/\*.*?\*/', '', CSS.read_text(encoding='utf-8'), flags=re.S).strip()

        assert codigo.startswith('@layer componentes {')
        assert not re.search(r'#[0-9a-fA-F]{3,8}\b|rgba?\(|hsla?\(', codigo)
        # Medidas solo con tokens (y los bordes de 1 y 2 px, como sistema.css)
        assert not re.search(r'\b(?!(1|2)px\b)\d+(\.\d+)?(px|rem|em|vw)\b', codigo)


class TestErrores:

    def test_resumen_con_enlace_a_cada_campo_y_sin_flash(self, client, auth_headers_admin):
        respuesta = client.post(NUEVA, data={**FICHA, 'nombre': 'R', 'edad_aprox': 'abc'})

        html = respuesta.data.decode()
        assert respuesta.status_code == 400
        resumen = re.search(r'<div id="resumen-errores"[^>]*data-resumen-errores>(.*?)</div>', html, re.S)
        assert resumen
        assert re.findall(r'href="#(\w+)"', resumen.group(1)) == ['nombre', 'edad_aprox']
        # El resumen sustituye al aviso general: no se anuncia dos veces
        assert 'Revisa los campos marcados.' not in html
        assert 'role="alert"' not in html

    def test_error_junto_a_su_campo(self, client, auth_headers_admin):
        html = client.post(NUEVA, data={**FICHA, 'descripcion': 'Corta'}).data.decode()

        assert re.search(r'id="descripcion" name="descripcion" required aria-invalid="true" '
                         r'aria-describedby="descripcion-error descripcion-ayuda"', html)
        assert ('<p id="descripcion-error" class="campo__error"><span class="visualmente-oculto">Error: </span>'
                'La descripción debe tener al menos 10 caracteres.</p>') in html
        assert '<div class="campo campo--invalido">' in html

    def test_sin_subida_el_error_de_foto_lleva_al_enlace(self, app, client, auth_headers_admin):
        app.config['FOTOS_BACKEND'] = ''
        datos = {**FICHA, 'foto': (io.BytesIO(png()), 'rocky.png')}
        html = client.post(NUEVA, data=datos, content_type='multipart/form-data').data.decode()

        # No hay campo #foto: el enlace del resumen va al único campo de foto
        assert f'<li><a href="#foto_url">{fotos.MENSAJE_NO_DISPONIBLE}</a></li>' in html

    def test_conserva_las_opciones_elegidas(self, client, auth_headers_admin):
        html = client.post(NUEVA, data={**FICHA, 'nombre': 'R', 'sexo': 'Hembra', 'tamano': 'Grande',
                                        'esterilizado': 'on'}).data.decode()

        assert 'id="sexo_Hembra" name="sexo" value="Hembra" checked>' in html
        assert 'id="tamano_Grande" name="tamano" value="Grande" checked>' in html
        assert 'id="sexo_" name="sexo" value="">' in html
        assert 'id="esterilizado" name="esterilizado" checked>' in html


class TestEspecies:

    @pytest.fixture
    def especies(self, app):
        db.session.add_all([
            Mascota(nombre='Uno', especie='Perro', descripcion='Descripción larga'),
            Mascota(nombre='Dos', especie='Perro', descripcion='Descripción larga'),
            Mascota(nombre='Tres', especie='gato', descripcion='Descripción larga'),
            Mascota(nombre='Cuatro', especie='Cobaya', descripcion='Descripción larga', estado='adoptado'),
        ])
        db.session.commit()

    def test_datalist_con_las_especies_existentes(self, client, auth_headers_admin, especies):
        html = html_de(client)

        assert opciones_datalist(html) == ['Cobaya', 'Gato', 'Perro']
        assert re.search(r'id="especie" name="especie" required aria-describedby="especie-ayuda"'
                         r'[^>]*list="especies-existentes"', html)
        assert 'Elige una de la lista o escribe una nueva.' in html

    def test_especies_heredadas_sin_normalizar_no_se_duplican(self, client, auth_headers_admin, especies):
        # Saltándose el validador del modelo, como un dato anterior a la migración 0003
        db.session.execute(update(Mascota).where(Mascota.nombre == 'Uno').values(especie='  PERRO '))
        db.session.commit()

        assert opciones_datalist(html_de(client)) == ['Cobaya', 'Gato', 'Perro']

    def test_una_sola_consulta_distinct(self, client, auth_headers_admin, especies):
        antes = consultas(client, NUEVA)
        db.session.add_all([Mascota(nombre=f'M{i}', especie=f'Especie {i}', descripcion='Descripción larga')
                            for i in range(6)])
        db.session.commit()
        despues = consultas(client, NUEVA)

        assert len(despues) == len(antes)
        assert sum('DISTINCT' in sql and 'especie' in sql for sql in despues) == 1

    def test_sin_mascotas_datalist_vacio(self, client, auth_headers_admin):
        assert opciones_datalist(html_de(client)) == []

    def test_admite_una_especie_nueva(self, client, auth_headers_admin, especies):
        respuesta = client.post(NUEVA, data={**FICHA, 'especie': 'hurón'})

        assert respuesta.status_code == 302
        assert db.session.execute(db.select(Mascota.especie).filter_by(nombre='Rocky')).scalar_one() == 'Hurón'

    def test_edicion_tambien_ofrece_las_especies(self, client, auth_headers_admin, mascota_disponible):
        assert opciones_datalist(html_de(client, editar(mascota_disponible))) == ['Perro']


class TestFoto:

    def test_vista_previa_oculta_hasta_elegir_foto(self, client, auth_headers_admin):
        html = html_de(client)

        assert re.search(r'name="foto"[^>]*data-vista-previa="foto-vista-previa"', html)
        previa = re.search(r'<figure id="foto-vista-previa" class="foto-formulario foto-formulario--previa" hidden>'
                           r'(.*?)</figure>', html, re.S)
        assert previa
        # La imagen la crea app.js al elegir el archivo: sin JS no hay nada que cargar
        assert '<img' not in previa.group(1)
        pie = '<figcaption class="foto-formulario__pie">Vista previa de la foto elegida</figcaption>'
        assert pie in previa.group(1)
        # Región viva que ya existe al cargar, para que se anuncie la vista previa
        assert '<p id="foto-vista-previa-estado" class="visualmente-oculto" role="status"></p>' in html

    def test_sin_subida_no_hay_vista_previa(self, app, client, auth_headers_admin):
        app.config['FOTOS_BACKEND'] = ''

        assert 'foto-vista-previa' not in html_de(client)

    def test_ayuda_y_aviso_con_las_clases_del_sistema(self, client, auth_headers_admin):
        datos = {**FICHA, 'nombre': 'R', 'foto': (io.BytesIO(png()), 'rocky.png')}
        html = client.post(NUEVA, data=datos, content_type='multipart/form-data').data.decode()

        assert '<p id="foto-ayuda" class="campo__ayuda">JPG, PNG, GIF o WebP. Máximo 5 MB.</p>' in html
        assert '<p id="foto-aviso" class="campo__ayuda">Vuelve a seleccionar la foto' in html
        assert re.search(r'<input class="campo__control" type="file" id="foto" name="foto"', html)

    def test_edicion_muestra_la_foto_propia_con_srcset(self, app, client, auth_headers_admin, mascota_disponible):
        foto = fotos.guardar_foto(FileStorage(stream=io.BytesIO(png()), filename='actual.png'))
        mascota_disponible.foto_url = foto
        db.session.commit()

        html = html_de(client, editar(mascota_disponible))

        actual = re.search(r'<figure class="foto-formulario">(.*?)</figure>', html, re.S)
        assert actual
        assert f'src="{foto}"' in actual.group(1)
        assert f'srcset="{fotos.srcset_foto(foto)}"' in actual.group(1)
        assert 'alt="Foto actual de Cerbero, perro"' in actual.group(1)
        assert '<figcaption class="foto-formulario__pie">Foto actual</figcaption>' in actual.group(1)
        # La vista previa avisa de que sustituirá a la actual
        assert 'Vista previa: sustituirá a la foto actual al guardar' in html

    def test_foto_externa_sin_srcset(self, client, auth_headers_admin, mascota_disponible):
        html = html_de(client, editar(mascota_disponible))

        actual = re.search(r'<figure class="foto-formulario">(.*?)</figure>', html, re.S).group(1)
        assert f'src="{mascota_disponible.foto_url}"' in actual
        assert 'srcset' not in actual

    def test_sin_foto_no_hay_foto_actual(self, client, auth_headers_admin, mascota_disponible):
        mascota_disponible.foto_url = None
        db.session.commit()

        assert 'Foto actual' not in html_de(client, editar(mascota_disponible))


def valores_permitidos(columna):
    """Valores que admite el CHECK `<columna> IN (...)` de la tabla mascotas."""
    for restriccion in Mascota.__table__.constraints:
        coincidencia = re.fullmatch(rf"{columna} IN \((.*)\)", str(getattr(restriccion, 'sqltext', '')))
        if coincidencia:
            return set(re.findall(r"'([^']*)'", coincidencia.group(1)))
    raise AssertionError(columna)


def radios(html, nombre):
    """value → marcado de los radios `nombre`."""
    return {valor: bool(marcado) for valor, marcado in
            re.findall(rf'type="radio" id="[^"]*" name="{nombre}" value="([^"]*)"( checked)?>', html)}


class TestOpcionesDelModelo:
    """Cada valor que admite el CHECK de la BD se puede elegir: guardar no lo pierde."""

    @pytest.mark.parametrize('columna', ['sexo', 'tamano'])
    def test_el_formulario_ofrece_todos_los_valores_del_check(self, client, auth_headers_admin, columna):
        assert set(radios(html_de(client), columna)) == valores_permitidos(columna) | {''}

    def test_sexo_desconocido_con_su_etiqueta(self, client, auth_headers_admin):
        assert ('<label class="opcion__etiqueta" for="sexo_Desconocido">No se sabe</label>'
                in html_de(client))

    def test_editar_sin_tocar_el_sexo_desconocido_lo_conserva(self, client, auth_headers_admin, mascota_disponible):
        mascota_disponible.sexo = 'Desconocido'
        db.session.commit()

        html = html_de(client, editar(mascota_disponible))
        marcados = [valor for valor, marcado in radios(html, 'sexo').items() if marcado]
        assert marcados == ['Desconocido']

        respuesta = client.post(editar(mascota_disponible), data={**FICHA, 'sexo': marcados[0]})
        assert respuesta.status_code == 302
        db.session.refresh(mascota_disponible)
        assert mascota_disponible.sexo == 'Desconocido'


class TestAvisosDeExito:
    """P-42: sin el calco «creada exitosamente»."""

    def test_al_crear(self, client, auth_headers_admin):
        respuesta = client.post(NUEVA, data=FICHA, follow_redirects=True)

        assert 'Se ha creado la ficha de Rocky.' in respuesta.data.decode()
        assert 'exitosamente' not in respuesta.data.decode()

    def test_al_editar(self, client, auth_headers_admin, mascota_disponible):
        respuesta = client.post(editar(mascota_disponible), data=FICHA, follow_redirects=True)

        assert 'Se han guardado los cambios de Rocky.' in respuesta.data.decode()
        assert 'exitosamente' not in respuesta.data.decode()


class TestEstado:

    def test_disponible_con_badge_estado(self, client, auth_headers_admin, mascota_disponible):
        html = html_de(client, editar(mascota_disponible))

        assert re.search(r'<section class="estado-mascota" aria-labelledby="estado-titulo">\s*'
                         r'<h2 id="estado-titulo">Estado</h2>', html)
        assert ('<span class="chapa chapa--exito"><span class="chapa__punto" aria-hidden="true"></span>'
                'Disponible</span>') in html
        assert 'pendiente' not in html.split('estado-titulo', 1)[1].split('</section>', 1)[0]

    def test_adoptada_con_badge_estado_y_sin_texto_a_mano(self, client, auth_headers_admin, mascota_adoptada):
        html = html_de(client, editar(mascota_adoptada))

        assert ('<span class="chapa chapa--info"><span class="chapa__punto" aria-hidden="true"></span>'
                'Adoptada</span>') in html
        assert 'Adoptado' not in html
        assert 'Adoptado' not in PLANTILLA.read_text(encoding='utf-8')

    def test_cuenta_las_pendientes(self, client, auth_headers_admin, mascota_disponible):
        for i in range(2):
            usuario = Usuario(email=f'p{i}@test.com', nombre=f'P{i}', password='password123')
            db.session.add(usuario)
            db.session.flush()
            db.session.add(Solicitud(usuario_id=usuario.id, mascota_id=mascota_disponible.id))
        db.session.commit()

        html = html_de(client, editar(mascota_disponible))

        assert 'Tiene 2 solicitudes pendientes.' in html
        assert 'se rechazarán 2 solicitudes pendientes' in html

    def test_acciones_con_botones_del_sistema(self, client, auth_headers_admin, mascota_disponible,
                                              mascota_adoptada):
        html = html_de(client, editar(mascota_disponible))
        assert ('<button type="submit" class="boton boton--peligro">Marcar como adoptada fuera del portal</button>'
                in html)
        html = html_de(client, editar(mascota_adoptada))
        assert '<button type="submit" class="boton boton--secundario">Volver a disponible</button>' in html

    def test_volver_a_disponible_dice_que_vuelve_al_catalogo(self, client, auth_headers_admin, mascota_adoptada):
        """WCAG 3.3.4: la consecuencia se lee antes del botón, no solo en la confirmación."""
        html = html_de(client, editar(mascota_adoptada))

        texto = html.split('estado-titulo', 1)[1].split('Volver a disponible</button>', 1)[0]
        assert 'Luna volverá a aparecer en el catálogo público.' in texto

    def test_sin_strftime(self):
        assert 'strftime' not in PLANTILLA.read_text(encoding='utf-8')


class TestProteccion:
    """Los tres formularios POST de la página llevan su token CSRF."""

    def test_todos_los_post_con_csrf(self, client, auth_headers_admin, mascota_disponible, mascota_adoptada):
        for url in (NUEVA, editar(mascota_disponible), editar(mascota_adoptada)):
            for formulario in formularios(html_de(client, url)):
                assert 'method="POST"' in formulario
                assert '<input type="hidden" name="csrf_token" value="' in formulario, url

    def test_el_principal_envia_archivos(self, client, auth_headers_admin):
        principal = formularios(html_de(client))[0]

        assert 'enctype="multipart/form-data"' in principal
        assert 'novalidate' not in principal

    @pytest.mark.parametrize('metodo', ['get', 'post'])
    def test_adoptante_no_entra(self, client, auth_headers_adoptante, mascota_disponible, metodo):
        for url in (NUEVA, editar(mascota_disponible)):
            respuesta = getattr(client, metodo)(url, data=FICHA)
            assert respuesta.status_code == 302
            assert respuesta.headers['Location'].endswith('/mascotas/catalogo')
        assert Mascota.query.count() == 1

    def test_sin_sesion_va_al_login(self, client):
        respuesta = client.get(NUEVA)

        assert respuesta.status_code == 302
        assert '/auth/login' in respuesta.headers['Location']

    def test_sin_token_csrf_no_guarda(self, app, client, auth_headers_admin):
        app.config['WTF_CSRF_ENABLED'] = True

        assert client.post(NUEVA, data=FICHA).status_code == 400
        assert Mascota.query.count() == 0

"""
Tests estáticos de las plantillas: nada que obligue a relajar la CSP
(estilos en línea), ni recursos servidos por terceros, ni restos de
Bootstrap (ADR-0001, retirado en B5.4).
"""

import re
from pathlib import Path

import pytest

RAIZ_APP = Path(__file__).resolve().parent.parent / 'app'
PLANTILLAS_DIR = RAIZ_APP / 'templates'
BASE_HTML = PLANTILLAS_DIR / 'base.html'


def _etiquetas_recurso(texto):
    return re.findall(r'<(?:link|script)\b[^>]*>', texto)


def test_base_no_referencia_cdn():
    """La base carga CSS y JS solo desde /static (sin URL absolutas)."""
    texto = BASE_HTML.read_text(encoding='utf-8')
    externos = [
        e for e in _etiquetas_recurso(texto)
        if re.search(r'(?:href|src)\s*=\s*["\'](?:https?:)?//', e)
    ]
    assert not externos, f'base.html carga recursos de terceros: {externos}'
    assert 'jsdelivr' not in texto


def test_base_sin_crossorigin():
    """Todo es del mismo origen: crossorigin sobra."""
    assert 'crossorigin' not in BASE_HTML.read_text(encoding='utf-8')


# Comentarios HTML y de Jinja: su contenido no llega al navegador.
COMENTARIOS = re.compile(r'<!--.*?-->|\{#.*?#\}', re.DOTALL)
# Atributo style (también en la columna 0) o elemento <style>.
ESTILO_EN_LINEA = re.compile(r'(?:^|\s)style\s*=|<style[\s>]', re.IGNORECASE | re.MULTILINE)
PLANTILLAS = sorted(PLANTILLAS_DIR.rglob('*.html'))


def _rel(ruta):
    return ruta.relative_to(RAIZ_APP).as_posix()


def _estilos_en_linea(texto):
    """Fragmentos con estilos en línea, sin contar los comentarios."""
    return [m.group(0).strip() for m in ESTILO_EN_LINEA.finditer(COMENTARIOS.sub('', texto))]


def test_hay_plantillas():
    assert PLANTILLAS, 'No se han encontrado plantillas'


@pytest.mark.parametrize('texto, esperado', [
    ('<img src="x" style="width: 1px">', True),
    ('style="color: red"', True),
    ('<div\nstyle="x">', True),
    ('<style>\n.a {}\n</style>', True),
    ('<!-- <p style="x"> -->', False),
    ('{# <style> #}', False),
    ('<div data-style="x" class="estilo">', False),
])
def test_deteccion_de_estilos_en_linea(texto, esperado):
    assert bool(_estilos_en_linea(texto)) is esperado


@pytest.mark.parametrize('plantilla', PLANTILLAS, ids=_rel)
def test_plantilla_sin_estilos_en_linea(plantilla):
    """La CSP no permite 'unsafe-inline' en style-src: los estilos van en
    app/static/css/ (sistema.css, marca.css y paginas/)."""
    encontrados = _estilos_en_linea(plantilla.read_text(encoding='utf-8'))
    assert not encontrados, f'{_rel(plantilla)} tiene estilos en línea: {encontrados}'


# --- Sin Bootstrap (ADR-0001, B5.4) ---

# Clases de Bootstrap que delatarían una plantilla a medio migrar, en la forma
# en que las escribe Bootstrap (`d-flex`, `text-muted`, `is-invalid`...): las
# palabras genéricas que el sistema podría usar algún día (`active`, `show`,
# `start`...) no cuentan. Se comparan palabra a palabra con el atributo class,
# así que las del sistema (`contenedor`, `tabla`, `paginacion`...) no chocan.
_PUNTO = r'(?:-(?:sm|md|lg|xl|xxl))?'
CLASE_BOOTSTRAP = re.compile('|'.join([
    r'btn(?:-[\w-]+)?', r'card(?:-[\w-]+)?', r'row(?:-cols-[\w-]+)?',
    rf'col{_PUNTO}(?:-(?:\d+|auto))?', r'container(?:-(?:fluid|sm|md|lg|xl|xxl))?',
    r'navbar(?:-[\w-]+)?', r'nav-(?:link|item|tabs|pills)', r'dropdown(?:-[\w-]+)?',
    r'modal(?:-[\w-]+)?', r'alert(?:-[\w-]+)?', r'badge', r'lead', r'display-[1-6]',
    r'table(?:-[\w-]+)?', r'pagination(?:-[\w-]+)?', r'page-(?:item|link)',
    r'form-(?:control|select|label|text|range|floating|check(?:-[\w-]+)?)',
    r'(?:input|list)-group(?:-[\w-]+)?', r'(?:in)?valid-(?:feedback|tooltip)', r'is-(?:in)?valid',
    r'visually-hidden(?:-focusable)?', r'spinner-(?:border|grow)(?:-sm)?', r'img-(?:fluid|thumbnail)',
    r'(?:bg|text|border)-(?:primary|secondary|success|danger|warning|info|light|dark|white|body)(?:-[\w-]+)?',
    r'text-(?:muted|center|start|end|truncate|nowrap|wrap|uppercase|lowercase|capitalize|decoration-[\w-]+)',
    rf'd{_PUNTO}-(?:none|inline|inline-block|block|grid|table|flex|inline-flex)',
    rf'[mp][tbsexy]?{_PUNTO}-(?:[0-5]|auto)', rf'(?:g[xy]?|gap){_PUNTO}-[0-5]',
    r'fw-(?:bold|bolder|semibold|medium|normal|light|lighter)', r'fs-[1-6]',
    rf'(?:justify-content|align-(?:items|self|content)){_PUNTO}-[\w-]+',
    rf'flex{_PUNTO}-(?:wrap|nowrap|column|row|fill|grow-[01]|shrink-[01])[\w-]*',
    r'rounded(?:-(?:\d|circle|pill|top|bottom|start|end))?', r'shadow-(?:sm|lg|none)',
    r'border-(?:[0-5]|top|bottom|start|end)', r'[wh]-(?:25|50|75|100|auto)',
    rf'float{_PUNTO}-(?:start|end|none)', r'position-(?:static|relative|absolute|fixed|sticky)',
]))
# Subcadenas que no aparecen en el sistema y que delatan Bootstrap también en
# class='...' o en las clases que se pasan como argumento a una macro.
SUBCADENAS_BOOTSTRAP = re.compile(r'btn-|col-md|data-bs-|bootstrap', re.IGNORECASE)
# Plantillas que no son páginas: la base, las macros y los parciales (_*.html)
PAGINAS = [p for p in PLANTILLAS
           if p != BASE_HTML and 'macros' not in p.parts and not p.name.startswith('_')]


def _restos_de_bootstrap(texto):
    """Clases, atributos o rutas de Bootstrap fuera de los comentarios, sin repetir."""
    texto = COMENTARIOS.sub('', texto)
    restos = []
    for atributo in re.findall(r'\bclass\s*=\s*(?:"([^"]*)"|\'([^\']*)\')', texto):
        # Lo que construye Jinja ({{ }} y {% %}) no es una clase literal
        literal = re.sub(r'\{\{.*?\}\}|\{%.*?%\}', ' ', ''.join(atributo))
        restos += [c for c in literal.split() if CLASE_BOOTSTRAP.fullmatch(c)]
    restos += [s.lower() for s in SUBCADENAS_BOOTSTRAP.findall(texto)]
    return list(dict.fromkeys(restos))


@pytest.mark.parametrize('texto, esperado', [
    ('<a class="btn btn-primary">', ['btn', 'btn-primary', 'btn-']),
    ('<div class="row g-3"><div class="col-md-6 mb-0">', ['row', 'g-3', 'col-md-6', 'mb-0', 'col-md']),
    ('<li class="page-item"><a class="page-link">', ['page-item', 'page-link']),
    ("<input class='form-control is-invalid'>", ['form-control', 'is-invalid']),
    ('<p class="text-muted d-flex fw-bold">', ['text-muted', 'd-flex', 'fw-bold']),
    ('<button data-bs-toggle="collapse">', ['data-bs-']),
    ('<link href="vendor/Bootstrap/5.3.0/x.css">', ['bootstrap']),
    ("{{ c.enlace_boton('Ver', url, 'btn-primary') }}", ['btn-']),
    # Negativos: palabras genéricas y clases del sistema
    ('<a class="active show disabled fade top start end d h w">', []),
    ('<div class="contenedor tabla paginacion__lista boton--primario text">', []),
    ('<p class="campo{% if e %} campo--invalido{% endif %} aviso--{{ clase }}">', []),
    ('{# antes: class="btn btn-x" #}<!-- bootstrap col-md-6 -->', []),
])
def test_deteccion_de_restos_de_bootstrap(texto, esperado):
    assert _restos_de_bootstrap(texto) == esperado


@pytest.mark.parametrize('plantilla', PLANTILLAS, ids=_rel)
def test_plantilla_sin_bootstrap(plantilla):
    restos = _restos_de_bootstrap(plantilla.read_text(encoding='utf-8'))
    assert not restos, f'{_rel(plantilla)} tiene restos de Bootstrap: {restos}'


@pytest.mark.parametrize('pagina', PAGINAS, ids=_rel)
def test_cada_pagina_extiende_base_html(pagina):
    """Solo hay una base: la del sistema de diseño (ADR-0002)."""
    bases = re.findall(r'{%-?\s*extends\s+"([^"]+)"', COMENTARIOS.sub('', pagina.read_text(encoding='utf-8')))
    assert bases == ['base.html'], f'{_rel(pagina)} extiende {bases}'


def test_hay_paginas():
    assert len(PAGINAS) >= 13
    assert RAIZ_APP / 'templates' / 'errores' / 'error.html' in PAGINAS


def test_bootstrap_retirado_del_repositorio():
    """Ni la base antigua, ni el vendor, ni styles.css (ADR-0001, B5.4)."""
    assert not (PLANTILLAS_DIR / 'base_bootstrap.html').exists()
    assert not (RAIZ_APP / 'static' / 'vendor').exists()
    assert not (RAIZ_APP / 'static' / 'css' / 'styles.css').exists()
    restos = [p for p in (RAIZ_APP / 'static').rglob('*') if 'bootstrap' in p.name.lower()]
    assert not restos, restos

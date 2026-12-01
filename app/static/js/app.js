// Pide confirmación antes de enviar los formularios marcados con data-confirmar.
// El texto se lee de un atributo (escapado por Jinja) en lugar de interpolarlo
// en un manejador onclick, donde el escapado HTML no protege contra XSS.
document.addEventListener('submit', function (event) {
    var mensaje = event.target.dataset.confirmar;
    if (event.defaultPrevented) {
        return;  // ya enviándose (ver más abajo): no se vuelve a preguntar
    }
    if (mensaje && !window.confirm(mensaje)) {
        event.preventDefault();
    }
});

// Protección contra el doble envío (P-20). Un formulario POST que sale de
// verdad se marca con aria-busy="true" y se ignoran sus envíos siguientes.
// No se deshabilita ningún botón: un botón deshabilitado deja de enviar su
// name/value. La marca se pone al final de la propagación (en window), así
// que no la recibe un envío cancelado al no confirmar; uno que no supera la
// validación HTML5 (campo obligatorio, foto demasiado grande) ni siquiera
// lanza el evento submit.
var TEXTO_ENVIANDO = 'Enviando…';
// Si la respuesta no llega (red caída, envío detenido, una descarga que no
// cambia de página), el formulario se libera pasado este tiempo.
var LIBERAR_TRAS_MS = 10000;
var liberaciones = new WeakMap();

// aria-busy no se anuncia: el estado se lee en una región role="status",
// que tiene que existir antes de cambiar su texto para que se anuncie.
var estadoEnvio = document.createElement('div');
estadoEnvio.setAttribute('role', 'status');
estadoEnvio.className = 'visualmente-oculto';
document.body.appendChild(estadoEnvio);

function anunciarEnvio() {
    // Vaciar y volver a escribir hace que se repita el anuncio
    estadoEnvio.textContent = '';
    window.setTimeout(function () {
        estadoEnvio.textContent = TEXTO_ENVIANDO;
    }, 50);
}

function liberar(formulario) {
    window.clearTimeout(liberaciones.get(formulario));
    liberaciones.delete(formulario);
    formulario.removeAttribute('aria-busy');
    if (!document.querySelector('form[aria-busy="true"]')) {
        estadoEnvio.textContent = '';
    }
}

function enviaPorPost(event) {
    var boton = event.submitter;
    var metodo = boton && boton.hasAttribute('formmethod') ? boton.formMethod : event.target.method;
    var destino = (boton && boton.getAttribute('formtarget')) || event.target.target;
    return metodo === 'post' && (!destino || destino === '_self');
}

document.addEventListener('submit', function (event) {
    if (event.target.getAttribute('aria-busy') === 'true') {
        event.preventDefault();
        anunciarEnvio();
    }
}, true);

window.addEventListener('submit', function (event) {
    var formulario = event.target;
    if (!event.defaultPrevented && enviaPorPost(event)) {
        formulario.setAttribute('aria-busy', 'true');
        anunciarEnvio();
        liberaciones.set(formulario, window.setTimeout(function () {
            liberar(formulario);
        }, LIBERAR_TRAS_MS));
    }
});

// Al volver con «Atrás», la bfcache restaura la página tal como se dejó:
// los formularios vuelven a estar disponibles.
window.addEventListener('pageshow', function () {
    Array.prototype.forEach.call(document.querySelectorAll('form[aria-busy="true"]'), liberar);
});

// Tras un envío con errores, el foco va al resumen (macro resumen_errores)
// para que el lector de pantalla lo lea y el teclado empiece por él.
var resumenErrores = document.querySelector('[data-resumen-errores]');
if (resumenErrores) {
    resumenErrores.focus();
}

// Añade o quita un id de la lista de aria-describedby de un campo.
function describirCon(campo, id, activar) {
    var ids = (campo.getAttribute('aria-describedby') || '').split(/\s+/).filter(function (actual) {
        return actual && actual !== id;
    });
    if (activar) {
        ids.unshift(id);
    }
    if (ids.length) {
        campo.setAttribute('aria-describedby', ids.join(' '));
    } else {
        campo.removeAttribute('aria-describedby');
    }
}

// Muestra el error junto al campo (en <id>-error, que se crea si no existe) o,
// sin mensaje, lo quita junto con las marcas de campo no válido. El error
// tiene el mismo marcado que el de la macro `campo` (macros/formulario.html):
// un p.campo__error con «Error: » para el lector de pantalla, y el
// contenedor .campo con .campo--invalido.
function mostrarErrorDeCampo(campo, mensaje) {
    var id = campo.id + '-error';
    var nodo = document.getElementById(id);
    if (mensaje) {
        if (!nodo) {
            nodo = document.createElement('p');
            nodo.id = id;
            nodo.className = 'campo__error';
            campo.insertAdjacentElement('afterend', nodo);
        }
        var prefijo = document.createElement('span');
        prefijo.className = 'visualmente-oculto';
        prefijo.textContent = 'Error: ';
        nodo.replaceChildren(prefijo, document.createTextNode(mensaje));
    } else if (nodo) {
        nodo.remove();
    }
    var contenedor = campo.closest('.campo');
    if (contenedor) {
        contenedor.classList.toggle('campo--invalido', Boolean(mensaje));
    }
    if (mensaje) {
        campo.setAttribute('aria-invalid', 'true');
    } else {
        campo.removeAttribute('aria-invalid');
    }
    describirCon(campo, id, Boolean(mensaje));
}

// Vista previa de la foto elegida (B5.2). El campo de archivo lleva
// data-vista-previa con el id de un <figure hidden>; su región role="status"
// (<id>-estado) ya existe al cargar, para que el anuncio se lea. La imagen se
// lee con FileReader como data: porque la CSP (img-src 'self' https: data:)
// no admite blob:. No se previsualiza un archivo demasiado grande ni uno que
// no es una imagen, y un archivo que el navegador no sabe pintar se avisa
// sin mostrar nada: el servidor sigue siendo quien lo valida. Sin JS la
// figura sigue oculta y el formulario funciona igual.
var turnosVistaPrevia = new WeakMap();

function mostrarVistaPrevia(campo, descartar) {
    var figura = document.getElementById(campo.dataset.vistaPrevia);
    if (!figura) {
        return;
    }
    var estado = document.getElementById(figura.id + '-estado');
    var archivo = campo.files && campo.files[0];
    // Cada cambio abre un turno: una lectura anterior que acabe tarde no pisa a la nueva
    var turno = (turnosVistaPrevia.get(campo) || 0) + 1;
    turnosVistaPrevia.set(campo, turno);
    var vigente = function () {
        return turnosVistaPrevia.get(campo) === turno;
    };
    var anunciar = function (texto) {
        if (estado) {
            estado.textContent = texto;
        }
    };
    var ocultar = function (texto) {
        figura.hidden = true;
        Array.prototype.forEach.call(figura.querySelectorAll('img'), function (imagen) {
            imagen.remove();
        });
        anunciar(texto);
    };
    if (!archivo || descartar || typeof FileReader === 'undefined') {
        ocultar('');
        return;
    }
    var sinVistaPrevia = 'No se puede mostrar la vista previa de ' + archivo.name + '.';
    // Un archivo que no es una imagen se dice (WCAG 4.1.3), no solo se oculta
    if (!/^image\//.test(archivo.type)) {
        ocultar(sinVistaPrevia + ' No es una imagen.');
        return;
    }
    var lector = new FileReader();
    lector.addEventListener('load', function () {
        if (!vigente()) {
            return;
        }
        var imagen = document.createElement('img');
        imagen.className = 'foto-formulario__imagen';
        imagen.alt = 'Foto elegida: ' + archivo.name;
        imagen.addEventListener('load', function () {
            if (vigente()) {
                figura.hidden = false;
                anunciar('Vista previa de ' + archivo.name + ' lista.');
            }
        });
        imagen.addEventListener('error', function () {
            if (vigente()) {
                ocultar(sinVistaPrevia);
            }
        });
        ocultar('');
        figura.insertBefore(imagen, figura.firstChild);
        imagen.src = lector.result;
    });
    lector.addEventListener('error', function () {
        if (vigente()) {
            ocultar(sinVistaPrevia);
        }
    });
    lector.readAsDataURL(archivo);
}

// Rechaza en el navegador los archivos que superan data-max-bytes. El servidor
// descarta entera una petición demasiado grande (413) y no puede conservar lo
// escrito en el formulario; así ni siquiera se envía. Elegir otro archivo (o
// quitarlo) borra también el error que dio el servidor con el anterior.
// Después actualiza la vista previa, si el campo la tiene.
document.addEventListener('change', function (event) {
    var campo = event.target;
    if (campo.type !== 'file') {
        return;
    }
    var maximo = Number(campo.dataset.maxBytes);
    var demasiado = false;
    if (maximo) {
        demasiado = Array.prototype.some.call(campo.files, function (archivo) {
            return archivo.size > maximo;
        });
        var mensaje = demasiado ? campo.dataset.mensajeTamano : '';
        campo.setCustomValidity(mensaje);
        mostrarErrorDeCampo(campo, mensaje);
        if (demasiado) {
            campo.reportValidity();
        }
    }
    if (campo.dataset.vistaPrevia) {
        mostrarVistaPrevia(campo, demasiado);
    }
});

// Navegación de base.html: menú móvil y menú de usuario con el patrón
// disclosure (un botón con aria-expanded y aria-controls). El HTML llega
// cerrado y con-js.js ya ha marcado <html> con .con-js, que activa el CSS
// que oculta el panel que sigue a un botón cerrado.
function panelDe(boton) {
    return document.getElementById(boton.getAttribute('aria-controls') || '');
}

// Un botón sin panel (aria-controls roto) se ignora
var desplegables = Array.prototype.filter.call(document.querySelectorAll('[data-desplegable]'), panelDe);

function estaAbierto(boton) {
    return boton.getAttribute('aria-expanded') === 'true';
}

function contiene(boton, nodo) {
    var panel = panelDe(boton);
    return Boolean(nodo) && (boton.contains(nodo) || Boolean(panel && panel.contains(nodo)));
}

function abrir(boton, abierto) {
    boton.setAttribute('aria-expanded', String(abierto));
}

desplegables.forEach(function (boton) {
    boton.addEventListener('click', function () {
        abrir(boton, !estaAbierto(boton));
    });
    // Se cierra cuando el foco sale del botón y de su panel (relatedTarget
    // es null si la ventana pierde el foco: entonces se deja como está)
    [boton, panelDe(boton)].forEach(function (zona) {
        zona.addEventListener('focusout', function (event) {
            if (event.relatedTarget && !contiene(boton, event.relatedTarget)) {
                abrir(boton, false);
            }
        });
    });
});

// Clic fuera: cierra los desplegables abiertos que no contienen el clic
document.addEventListener('click', function (event) {
    desplegables.forEach(function (boton) {
        if (estaAbierto(boton) && !contiene(boton, event.target)) {
            abrir(boton, false);
        }
    });
});

// Escape cierra el desplegable abierto más interno que tiene el foco (el de
// usuario va dentro del menú móvil) y devuelve el foco a su botón
document.addEventListener('keydown', function (event) {
    if (event.key !== 'Escape') {
        return;
    }
    var boton = desplegables.slice().reverse().filter(function (candidato) {
        return estaAbierto(candidato) && contiene(candidato, document.activeElement);
    })[0];
    if (boton) {
        abrir(boton, false);
        boton.focus();
    }
});

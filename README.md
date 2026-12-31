# Magicsend

![Abanico de cartas sobre una mesa de paño verde](app/mesa.jpg)

Pasa texto, enlaces, fotos y archivos entre tu iPhone y tu PC con Windows por la misma red WiFi, en los dos sentidos. Sin cuentas y sin instalar nada en el iPhone.

## Del iPhone al PC

- **Texto y enlaces:** quedan copiados en el PC. Pega con Ctrl+V.
- **Fotos, videos y archivos:** quedan en `Descargas\Desde iPhone`, sin comprimir, y también copiados.

## Del PC al iPhone

1. En el PC abre Magicsend desde su ícono, o entra a `http://localhost:8765`.
2. Arrastra fotos o archivos a la página, pégalos con Ctrl+V o escribe un texto.
3. En el iPhone abre Magicsend: aparecen arriba, en **Del PC**. Copia el texto, descarga el archivo o mantén presionada la foto para guardarla en Fotos.

El iPhone no avisa solo: hay que abrir Magicsend para ver lo que llegó. Lo último sale completo y lo demás queda en **Historial**, que se guarda en el PC hasta que lo borres, desde el PC o desde el iPhone. Ahí también queda lo que mandas del iPhone al PC. Haz clic en cualquier cosa para verla completa, copiarla o abrirla. Borrar del historial una foto que llegó del iPhone no la borra de Descargas. El iPhone solo ve lo que pongas en esa página, no lo que copias en el PC.

## Instalar (la forma fácil)

1. En el PC entra a **https://magicsend.agentekether.workers.dev** y toca **Descargar para Windows**. No hace falta instalar Python.
2. Abre el archivo. Si Windows dice que no reconoce la app, es porque todavía no tiene firma digital: toca **Más información** y luego **Ejecutar de todas formas**.
3. Acepta el permiso que pide Windows para que el iPhone se pueda conectar. Solo deja entrar a aparatos de tu misma red.
4. Se abre Magicsend con la carta. Sigue con [Conectar el iPhone](#conectar-el-iphone).

Queda en el escritorio y se prende solo con Windows. Para dejarlo en la barra de tareas, haz clic derecho en el ícono **Magicsend** del escritorio y elige **Anclar a la barra de tareas**. Para quitarlo, búscalo en **Configuración**, **Aplicaciones**.

## Instalar desde el código (con Python)

1. Instala [Python](https://www.python.org/downloads/) 3.10 o más nuevo.
2. Aquí en GitHub toca **Code** y luego **Download ZIP**.
3. Descomprime el ZIP y deja la carpeta en un lugar fijo, por ejemplo en Documentos. Si la mueves después, deja de abrirse sola.
4. Dentro de la carpeta, doble clic en `Abrir.vbs`. Se abre Magicsend en tu navegador.
5. Si Windows pregunta si permites el acceso a la red, acepta. Si tu WiFi aparece como red pública, marca también esa opción.

Opcional: para pegar fotos dentro de chats y editores, abre una terminal y corre `python -m pip install pillow`. Sin eso, las fotos se pegan como archivo.

## Ponerlo en el escritorio y en la barra de tareas

1. Abre `http://localhost:8765` en Chrome, Edge o Brave.
2. Toca **Poner Magicsend en el escritorio y la barra de tareas** y luego **Instalar Magicsend**. Si no ves el botón, abre el menú del navegador y busca **Instalar página como aplicación**. Según el navegador, está dentro de **Guardar y compartir** o de **Aplicaciones**.
3. Magicsend se abre en su propia ventana, como una app.
4. Haz clic derecho en el ícono **Magicsend** del escritorio y elige **Anclar a la barra de tareas** (en inglés, **Pin to taskbar**). No es lo mismo que **Anclar a Inicio**, que lo pone en el menú.

Si al abrirlo dice que no se puede conectar, el programa está apagado: dale doble clic a `Abrir.vbs`. Para que eso no pase, sigue los pasos de abajo.

## Que se abra solo con Windows

1. Clic derecho en `Abrir.vbs` y crea un acceso directo.
2. Clic derecho en el acceso directo, **Propiedades**. Al final de **Destino** agrega un espacio y `/silencio`.
3. Presiona Windows + R, escribe `shell:startup` y mueve ahí el acceso directo.

## Conectar el iPhone

1. Conecta el iPhone a la misma red que el PC. También sirve el punto de acceso del iPhone.
2. Apunta la cámara al código y toca el enlace.
3. En Safari toca **Compartir** y luego **Agregar a inicio**.

Para mandar audios, fotos y archivos con el botón **Compartir** de otras apps, abre esa misma página y sigue los pasos de **Enviar desde el botón Compartir**. Para copiar en el iPhone y pegar en el PC sin abrir la página, sigue los de **Copiar en el iPhone y pegar en el PC**.

## Si algo falla

- **No encuentra el PC:** revisa que esté prendido, sin suspender y en la misma red. Algunos WiFi de hoteles y oficinas no dejan que los aparatos se vean entre sí.
- **El iPhone sale en blanco:** mira la página de Magicsend en el PC. Si falta el permiso de Windows, ahí sale el botón **Permitir que el iPhone entre**. Si no sale, revisa que los dos estén en el mismo WiFi, sin red de invitados ni VPN, y que otro antivirus no lo esté bloqueando. También puedes usar **Prueba con el otro código**, debajo del QR.
- **Fotos convertidas o videos comprimidos:** al elegirlos en el iPhone, toca **Opciones** y elige el formato **Actual**.

## Seguridad

- Cada PC crea su propia clave la primera vez, en `app\clave.txt`, y el historial queda en `app\historial`. No compartas ese archivo ni tu código QR: con ellos, alguien en tu red puede enviarte cosas y ver lo que tengas en la lista para el iPhone.
- El envío va sin cifrar dentro de la red. Úsalo en tu casa o con tu punto de acceso, no en WiFi público.
- Una vez al día, la página del PC lee el número de la última versión en la página de descarga y te avisa si hay una nueva. No envía nada de lo que compartes.
- Para cambiar la clave: cierra el programa, borra `app\clave.txt`, ábrelo y escanea el código nuevo.
- Para cerrarlo: termina `python.exe` en el Administrador de tareas o reinicia el PC.

## Créditos

El código QR se genera con [segno](https://github.com/heuer/segno), incluido en `app/vendor` con su licencia BSD. La letra del título es [Caprasimo](https://fonts.google.com/specimen/Caprasimo), con licencia OFL. Las fotos de las cartas se generaron con IA.

## Armar el instalador

Los archivos están en `instalador/`. El orden de los comandos está al comienzo de `magicsend.iss`. La página de descarga está en `web/`.

## Licencia

MIT. Puedes usarlo, modificarlo y compartirlo gratis.

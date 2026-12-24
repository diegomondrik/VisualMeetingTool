# Revisiones del trabajo 01MAM1XZBN88584YQZABJACQ5G

Dos subagentes de solo lectura, con contexto propio, que no escribieron el cambio. Modelo, según informó cada uno: `claude-opus-5-6`.

| Revisión | Ronda | Qué se revisó | P0/P1/P2/P3 abiertos | Veredicto |
|---|---|---|---|---|
| Seguridad | 1 | versión anterior, no publicada | 0/0/1/4 | No listo |
| Independiente | 1 | versión anterior, no publicada | 0/0/3/5 | Listo |
| Seguridad | 2 | versión anterior, no publicada | 0/0/0/3 | Listo |
| Independiente | 2 | versión anterior, no publicada | 0/0/0/4 | Listo |
| Seguridad | final | 4c96be1 | 0/0/0/2 | Listo |
| Independiente | final | 4c96be1 | 0/0/0/2 | Listo |

**Qué se corrigió.**
- Un video guardado en una carpeta que la aplicación vacía (lo que recibe, lo que está procesando, los resultados) podía borrarse con ella. Ahora se rechaza, también si se llega por un acceso a otra carpeta (P2).
- Un video elegido por error se puede cambiar por otro (P2).
- El registro de preguntas hecho solo con la conversación lo dice al comienzo y marca lo que dependía de la pantalla (P2).
- Las pruebas detectan cambios que antes dejaban pasar, y la que termina con la clave propia comprueba que la corrida llegue al final (P2 y P3).
- Un disco que no responde no deja esperando más que unos segundos al elegir el video o al procesar.
- Si una imagen no se puede borrar, se avisa y se puede reintentar.

**Qué queda, menor y aceptado.**
- Si el video está en una carpeta de red, abrir la reunión consulta esa carpeta.
- La protección de las carpetas de trabajo se podría esquivar con un acceso armado a mano dentro de la carpeta de la aplicación, o con una ruta escrita con el prefijo `\\?\`. Ningún pedido del navegador puede traer una ruta: solo sale de la ventana de Windows.
- El código de la página (`app.js`) no tiene pruebas en el repositorio. Se comprobó con una corrida en un navegador: elegir el video, cambiarlo, borrar imágenes de una y de varias reuniones, y procesar.
- Con preguntas y respuestas, la línea «Se envía a la IA» menciona las notas, que ese formato no usa. Dice de más, nunca de menos.

**Pruebas en local sobre 4c96be1.** Pasan 976 pruebas, incluidas las que usan los kits de INGOL. La de dos altas simultáneas (`test_d1_ar05`) tarda unos 20 minutos: pasó sobre la versión anterior a las últimas correcciones, que no tocan el código que prueba.

**Qué no se comprobó.** Un video real en una carpeta de red que deja de responder, y el modo «Solo conversación» con una reunión real larga. La corrida completa con el modelo real fue con una reunión inventada y corta, por la suscripción de ChatGPT.

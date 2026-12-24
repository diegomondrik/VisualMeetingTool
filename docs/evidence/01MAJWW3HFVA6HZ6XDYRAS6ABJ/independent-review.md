# Revisiones del trabajo 01MAJWW3HFVA6HZ6XDYRAS6ABJ

Dos subagentes de solo lectura, con contexto propio, que no escribieron el cambio. Modelo, según informó cada uno: `claude-opus-5-6`.

| Revisión | Ronda | Qué se revisó | P0/P1/P2/P3 abiertos | Veredicto |
|---|---|---|---|---|
| Seguridad | 1 | versión anterior, no publicada | 0/0/3/3 | Listo, con recomendaciones |
| Independiente | 1 | versión anterior, no publicada | 0/1/6/6 | No listo |
| Seguridad | 2 | correcciones sin commit | 0/1/0/0 | No listo |
| Independiente | 2 | correcciones sin commit | 0/0/1/6 | Listo |
| Seguridad | 3 | correcciones sin commit | 0/0/0/0 | Listo |
| Seguridad | final | 7462ec2 | 0/0/0/0 | Listo |
| Independiente | final | 7462ec2 | 0/0/0/0 | Listo |

**Qué se corrigió.**
- El dinero que se guarda para el resumen, o para lo visto en pantalla, sale del texto real que se va a mandar: antes, releer imágenes podía dejar la corrida sin resumen (P1).
- Se apaga todo lo que Codex lista, esté encendido o no. Un pedido ignora la configuración de la persona, y lo que ella había apagado volvía a encenderse (P1).
- El registro de preguntas también relee las imágenes que solo remiten a otra.
- Cualquier falla de Codex pausa la corrida, no solo el cupo. Cerrar el programa termina el pedido en curso.
- El manual dice qué sale de la computadora con cada forma de pago.

**Qué queda, menor y aceptado.**
- Una herramienta que Codex no incluya en su lista no se apagaría; quedan el modo de solo lectura y el rechazo de la respuesta si Codex informa que se usó una.
- Retirar la confirmación sobre el entrenamiento con una corrida en marcha no la detiene.
- Si el programa se corta de golpe, las capturas quedan en la carpeta temporal hasta el primer inicio pasados 50 minutos.
- Si todas las imágenes de un único pedido, de hasta 12, remiten a otra, no se releen.
- Un resumen guardado de una corrida anterior deja de servir si una relectura tardía cambia la lectura.

**Pruebas en local sobre 7462ec2.** La suite completa pasa (919 pruebas), y también las que usan los kits de INGOL. De estas, la de dos altas simultáneas (`test_d1_ar05`) tarda unos 20 minutos y se corrió antes de las últimas correcciones, que no tocan el código que prueba.

**Qué no se comprobó.** Un texto hostil contra el modelo real, un cupo que se agota de verdad, el uso de créditos comprados y una reunión real larga con «Solo ChatGPT».

# Revisiones del trabajo 01MAM965VF0WTVW9JW62CAP30G

Dos subagentes de solo lectura, con contexto propio, que no escribieron el cambio. Modelo, según informó cada uno: `claude-opus-5-6`.

| Revisión | Ronda | Qué se revisó | P0/P1/P2/P3 abiertos | Veredicto |
|---|---|---|---|---|
| Seguridad | 1 | 78d4fd6 | 0/1/4/5 | No listo |
| Independiente | 1 | 78d4fd6 | 0/1/4/5 | No listo |
| Seguridad | 2 | de7de62 | 0/0/1/3 | Listo |
| Independiente | 2 | de7de62 | 0/0/0/4 | Listo |
| Seguridad | 3 | 1ce85ba | 0/0/0/3 | Listo |
| Independiente | 3 | 1ce85ba | 0/0/0/0 | Listo |
| Seguridad | final | e4ffbb0 | 0/0/0/1 | Listo |
| Independiente | final | e4ffbb0 | 0/0/0/0 | Listo |

**Qué se corrigió.**
- El tope de una reunión volvía a empezar de cero si un intento terminaba sin ninguna respuesta aceptada. Ahora cuenta todos los intentos hasta que la reunión se termina, también los de otro mes y los pedidos cortados a la mitad (P1).
- Un permiso valía para pedidos posteriores mientras no se pasara del total mostrado. Ahora vale para ese pedido y nada más (P2).
- Una pestaña vieja podía contestar una pregunta que no mostraba. Cada pregunta tiene su identificador (P2).
- Los importes de la pantalla de pausa se contradecían, y un costo desconocido pasaba a verse como conocido al continuar la reunión (P2).
- Un número sin sentido en la respuesta de un servicio dañaba el registro del mes. Ahora ese costo es desconocido y cuenta lo máximo que podía costar (P2).
- Con los ajustes dañados, los topes volvían sin aviso a los iniciales. Ahora no se paga nada hasta guardar los topes de nuevo (P2).
- Se agregaron pruebas para los comportamientos que ninguna protegía (P2 y P3).

**Qué queda, menor y aceptado.**
- Si un precio cambia mientras una reunión espera la respuesta de la persona (Google duplica uno el 2027-01-01), ese único pedido puede costar más de lo que se mostró. La corrida se detiene después.
- Lo que se usa por la línea de comandos no cuenta para los topes. El manual lo dice.
- El código de la página (`app.js`) no tiene pruebas en el repositorio. Se comprobó con una corrida en un navegador, con un servicio de prueba: la pregunta antes de empezar, bajar el tope, autorizar, la pausa, continuar y terminar.

**Pruebas en local.** Pasan 1012 pruebas sobre e4ffbb0, incluidas las que usan los kits de INGOL. La de dos altas simultáneas (`test_d1_ar05`), de unos 20 minutos, pasó sobre de7de62; lo que cambió después no toca el código que prueba.

**Qué no se comprobó.** El corte real del proceso o de la luz (se simuló), y el gasto real contra la factura de un proveedor: las pruebas usan servicios de prueba y no gastaron nada.

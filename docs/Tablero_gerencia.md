# Tablero de gerencia

> **Este documento describe el tablero operativo (React, lee las tablas operativas por `/tablero`).** Desde el #153 existe además un **tablero de BI** sobre un data warehouse, en `tablero-vue/`: ver `docs/estudio/12_tablero_bi.md` y el desvío D-15. Son dos pantallas distintas y pueden dar números distintos si el warehouse está viejo.

Pantalla para el **gerente médico** y el **administrador general** (menú «Tablero de gerencia»). No es un rol nuevo: solo accede a ella quien ya tiene uno de esos dos roles. Todo lo que se ve sale de la base de datos a través de la API de solo lectura `GET /tablero/...`; la pantalla no calcula ni inventa ninguna cifra. Si un indicador no se puede calcular, lo dice.

## Cómo leerlo

- **Moneda.** Todos los importes están en **USD**, la moneda del presupuesto. El ARS aparece una sola vez, en la caja, como referencia: «al tipo de cambio configurado hoy» (`MERCADOPAGO_USD_RATE`). No se suma a los USD y no es lo que se cobró en pesos.
- **Tiempo.** Tiempo corrido de calendario: cuentan fines de semana y feriados. Los meses son los de Argentina.
- **Filtro de fechas.** Desde y hasta. Se aplica a los tiempos, a la caja y a lo facturado a obras sociales. Los estudios detenidos, los retrasos de pago y los saldos son los de **hoy** y no lo usan; cada indicador lo aclara en sus notas.
- **Cada gráfico** tiene un título que dice qué decisión ayuda a tomar, una descripción para lectores de pantalla y una tabla con los mismos datos («Ver los datos en una tabla»).

## Qué mide cada indicador

| Indicador | Qué mide | De dónde sale |
|---|---|---|
| **Tiempo de la solicitud al resultado** | Media, por mes, de los días entre que se pidió el estudio y quedó el resultado disponible. Cada estudio cuenta en el mes en que llegó el resultado. | `studies.created_at` y la transición a «Resultado disponible» del historial de estados. |
| **Tiempo medio en cada estado** | Media de lo que duraron las permanencias ya terminadas en cada estado, y cuántas fueron. Una permanencia dura desde el cambio que entró al estado hasta el siguiente cambio, y cuenta en el mes en que empezó. | `study_state_history` (fecha de cada transición). |
| **Estudios detenidos hoy** | Estudios que todavía no tienen resultado, por estado y por antigüedad desde el último cambio: 0 a 3, 4 a 7, 8 a 14 y más de 14 días. | `studies.state` y `studies.state_changed_at`. |
| **Cobrado por mes** | Suma de lo cobrado por pagos particulares y por Mercado Pago, ya con el cupón aplicado. | `payments` (importe y fecha de pago). |
| **Descuento de cupones** | Presupuesto menos lo cobrado, en los pagos que usaron un cupón. | `budgets` y `payments`. |
| **Facturado a obras sociales** | Lo que se registró al autorizar cada estudio, por obra social. Se muestra **aparte de la caja**. | Asientos de `payments` con método `obra_social (nombre)`. |
| **Retrasos de pago** | Estudios en «Creado», con presupuesto emitido hace N días o más (por defecto 7, se cambia en la pantalla), sin pago y sin una autorización de obra social en trámite. Muestra el saldo, ya con el cupón que aplicó el paciente. | `budgets`, `payments` y `authorizations`. |
| **Autorizaciones pendientes** | Estudios en «Creado» cuya obra social todavía no respondió, con los días de espera desde que el paciente la eligió. | `authorizations` (estado y `chosen_at`). |
| **Saldo por paciente** | Suma de los saldos de los estudios sin pagar de cada paciente. Los pacientes se agrupan por nombre. | Igual que los retrasos de pago. |

## Lo que el tablero no puede decir

- **Si una obra social pagó.** Al autorizar, la plataforma registra el presupuesto completo como facturado a la obra social. No guarda si la obra social lo pagó, ni cuándo vence, ni cómo se reparte entre cobertura y copago (hoy se ignora el porcentaje de cobertura). Por eso la pantalla muestra «facturado», nunca «deuda de la obra social», y lo avisa junto al gráfico.
- **Los pesos realmente cobrados.** El pago guarda el importe en USD y no el tipo de cambio de ese momento. El ARS mostrado es una referencia.
- **Saldos con vencimiento.** El saldo por paciente es un monto a cobrar, no una deuda con fecha de vencimiento.
- **Tiempos de estudios sin fechas.** Con los repositorios en memoria (`DEV_AUTH=true`) los estudios no guardan fecha de creación, así que los tiempos salen vacíos y la pantalla lo dice. Los datos de demostración se cargan en Supabase con el seed (`make seed ARGS="--reset --retime"`, ver `docs/Recorrido_demo.md`).
- **Estudios sin fecha del último cambio.** Se cuentan aparte y no entran en los rangos de antigüedad.

## Para quien mantenga el tablero

- API: `backend/app/modules/tablero/` (el cálculo está en `service.py`, las lecturas paginadas en `source_supabase.py`).
- Pantalla: `frontend/src/roles/gerente_medico/TableroPantalla.tsx`, que usan los dos roles. Gráficos de SVG propio en `frontend/src/components/charts/`, con los colores de `index.css` (sirven en modo oscuro). No hay dependencias de gráficos.

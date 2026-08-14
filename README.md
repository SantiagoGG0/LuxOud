# Lux Oud — tienda Django

Aplicación 100% Python/Django (sin Node/React). Catálogo, carrito y checkout por
WhatsApp con trazabilidad completa desde el panel de administración.

El panel de administración usa **django-jazzmin** sobre el tema oscuro "darkly"
(un Bootswatch diseñado para fondo oscuro desde cero, no un tema claro forzado a
verse oscuro), con acentos de marca en plata/negro.

## Estructura

- **catalog** — Familias olfativas (administrables: se pueden añadir nuevas, eligiendo
  uno de los 8 íconos ya dibujados), Marcas, Notas olfativas, Fragancias, Reseñas
  (con historial de cambios). Cada fragancia guarda un **precio independiente por
  cada tamaño en ml** (`{"50": 150000, "100": 215000}`), no un múltiplo calculado.
- **orders** — Carrito (en sesión) y Pedidos (registrados al hacer checkout por WhatsApp).
- **siteconfig** — Configuración global del sitio (WhatsApp, banners, video del hero, etc.).
- **purchases** — Proveedores y Compras. Cada compra **suma** al stock de la fragancia.
- **sales** — Ventas manuales (canales fuera de la web: Instagram, feria, tienda física,
  etc.). Cada venta **descuenta** del stock; no se puede vender más de lo disponible.
- **receivables** — Cuentas de cobro. Se generan **automáticamente** cuando una Venta
  se registra como "Crédito", desde la sección de Pago: plazo en días + número de
  cuotas (opcional). Ej. 30 días + 2 cuotas = una cuota a los 15 días y otra a los
  30, cada una por la mitad del total — las cuotas se generan y reparten solas, sin
  una sección aparte que llenar a mano. Al marcar una cuota como pagada se genera el
  abono correspondiente. Los abonos también se pueden registrar manualmente contra
  la cuenta (sin cuota asociada): cada vez que se abre la cuenta de cobro se muestra
  el saldo pendiente y una sugerencia de abono por ese saldo completo — se acepta
  para pagar todo, o se cambia por un monto parcial y se repite para el resto.

Cada app aparece como su propia sección en `/admin/`.

## Primeros pasos

```bash
venv\Scripts\activate          # Windows
pip install -r requirements.txt

python manage.py migrate
python manage.py seed_catalog        # carga marcas, notas, 18 fragancias y reseñas
python manage.py createsuperuser

python manage.py runserver
```

- Sitio: http://localhost:8000/
- Panel de administración: http://localhost:8000/admin/

## Fotos

Todas las fotos (productos, marcas, banners, hero) se suben desde el admin —
mientras no se suban, se muestra un placeholder. No hay que tocar código para
añadir fotos reales.

## Trazabilidad

- Cada fragancia, marca y la configuración del sitio llevan **historial de
  cambios** (botón "HISTÓRICO" en el admin), vía `django-simple-history`.
- Cada clic en "Finalizar por WhatsApp" crea un **Pedido** permanente (con sus
  artículos, precios y total) visible y filtrable por estado en
  `/admin/orders/order/`.
- Compras y Ventas también llevan historial de cambios, y el stock se ajusta
  correctamente al crear, editar o eliminar cualquiera de los dos (incluyendo el
  borrado masivo "Eliminar seleccionados" del admin).
- Cuentas de cobro se puede filtrar por "Vencidas" / "Vencen en 7 días" / "Al día",
  y tiene una acción masiva "Marcar seleccionadas como pagadas" (abona el saldo
  restante completo, dejando el registro en el libro de abonos).
- El estado de una cuenta de cobro (Pendiente / Abonada parcialmente / Pagada) se
  **calcula solo** a partir de la suma de sus abonos — nunca se edita a mano
  (salvo "Cancelada"). Cada abono, cuota y venta queda su propio registro.

## Formato de números

Todos los campos numéricos del admin (precios, costos, montos, stock, etc.)
muestran separador de miles/millones automático ("1.075.000") y aceptan que
se escriba con o sin puntos — se guarda igual como entero.

## Tema del admin

El admin usa el Bootswatch **"darkly"** como base (real tema oscuro, no un tema
claro con `!important` encima), con capas propias en `static/css/admin-jazzmin.css`
para: bordes visibles en todo input/select/textarea, tablas con separadores
claros entre celdas, sidebar con texto siempre legible, y acentos de marca
(plata para botones/estados activos). Si necesitas ajustar el contraste de
algo puntual, ese archivo es el lugar — cada bloque está comentado por sección.

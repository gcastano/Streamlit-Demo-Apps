# Modelo ER — Streamlit Dashboard Ecommerce

Modelo entidad-relación derivado de los archivos CSV del proyecto.

```mermaid
erDiagram
    MAESTRO_CLIENTES ||--o{ CABECERA_ORDENES : "customer_id"
    MAESTRO_CANALES ||--o{ CABECERA_ORDENES : "canal"
    CABECERA_ORDENES ||--|{ LINEAS_ORDENES : "order_id"
    MAESTRO_PRODUCTOS ||--o{ LINEAS_ORDENES : "sku"
    MAESTRO_CANALES ||--o{ COSTOS_CONTABLES : "canal"

    MAESTRO_CLIENTES {
        string customer_id PK
        string nombre
        string ciudad
        string departamento
        date fecha_registro
        int total_ordenes
        string segmento
    }
    MAESTRO_PRODUCTOS {
        string sku PK
        string nombre
        string categoria
        float precio_lista_usd
        float cogs_unitario_usd
        date fecha_alta
        string estado
    }
    MAESTRO_CANALES {
        string canal PK
        string tipo
        float comision_pct
        float costo_mkt_promedio_orden_usd
    }
    CABECERA_ORDENES {
        string order_id PK
        date fecha
        string customer_id FK
        string canal FK
        string metodo_pago
        string estado
        float costo_envio_usd
        float fee_pago_usd
    }
    LINEAS_ORDENES {
        string order_id FK
        string sku FK
        int cantidad
        float precio_unitario_usd
        float descuento_usd
        float devolucion_usd
    }
    COSTOS_CONTABLES {
        string tipo_registro
        string mes
        string canal FK
        string centro_costo
        float valor_usd
    }
```

## Entidades y archivos fuente

| Entidad | Archivo CSV | Clave primaria |
|---|---|---|
| MAESTRO_CLIENTES | `maestro-clientes.csv` | `customer_id` |
| MAESTRO_PRODUCTOS | `maestro-productos.csv` | `sku` |
| MAESTRO_CANALES | `maestro-canales.csv` | `canal` |
| CABECERA_ORDENES | `cabecera-de-ordenes.csv` | `order_id` |
| LINEAS_ORDENES | `lineas-de-ordenes.csv` | `order_id + sku` (compuesta) |
| COSTOS_CONTABLES | `costos-contables-marketing-fijos-inventario.csv` | `tipo_registro + mes + canal + centro_costo` (compuesta) |

## Relaciones

- **MAESTRO_CLIENTES → CABECERA_ORDENES**: un cliente puede tener muchas órdenes (`customer_id`).
- **MAESTRO_CANALES → CABECERA_ORDENES**: un canal puede aparecer en muchas órdenes (`canal`).
- **CABECERA_ORDENES → LINEAS_ORDENES**: una orden tiene una o más líneas (`order_id`).
- **MAESTRO_PRODUCTOS → LINEAS_ORDENES**: un producto puede estar en muchas líneas (`sku`).
- **MAESTRO_CANALES → COSTOS_CONTABLES**: un canal puede tener muchos registros de costos (`canal`).

## Notas

- `COSTOS_CONTABLES` incluye registros de tipo `MARKETING`, costos fijos e inventario, agrupados por `mes` y `centro_costo`.
- `maestro_canales.csv` y `maestro-canales.csv` son archivos duplicados; conviene conservar solo uno.

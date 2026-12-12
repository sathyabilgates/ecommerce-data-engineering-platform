USE ecommerce_cdc;

INSERT INTO cdc_watermark_control (table_name)
VALUES
    ('customers'),
    ('products'),
    ('orders'),
    ('order_items'),
    ('payments'),
    ('delivery');

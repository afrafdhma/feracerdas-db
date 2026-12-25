BEGIN;
CREATE TABLE warehouse (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    name text NOT NULL CHECK (trim(name) <> ''),
    latitude numeric NOT NULL CHECK (latitude BETWEEN -90 AND 90),
    longitude numeric NOT NULL CHECK (longitude BETWEEN -180 AND 180)
);
CREATE TABLE customer (LIKE warehouse INCLUDING ALL);
CREATE TABLE product (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    sku text UNIQUE NOT NULL,
    name text NOT NULL,
    weight_kg numeric(12,3) NOT NULL CHECK (weight_kg > 0),
    volume_m3 numeric(12,6) NOT NULL CHECK (volume_m3 > 0)
);
CREATE TABLE vehicle (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    warehouse_id bigint NOT NULL REFERENCES warehouse,
    plate text UNIQUE NOT NULL,
    capacity_kg numeric(12,3) NOT NULL CHECK (capacity_kg > 0),
    capacity_m3 numeric(12,6) NOT NULL CHECK (capacity_m3 > 0),
    UNIQUE (id, warehouse_id)
);
CREATE TABLE stock (
    warehouse_id bigint REFERENCES warehouse,
    product_id bigint REFERENCES product,
    units integer NOT NULL CHECK (units >= 0),
    PRIMARY KEY (warehouse_id, product_id)
);
CREATE TABLE shipment (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    vehicle_id bigint NOT NULL,
    warehouse_id bigint NOT NULL,
    status text NOT NULL DEFAULT 'planned' CHECK (status IN ('planned','dispatched','delivered')),
    distance_km numeric(12,3) CHECK (distance_km >= 0),
    UNIQUE (id, warehouse_id),
    FOREIGN KEY (vehicle_id, warehouse_id) REFERENCES vehicle(id, warehouse_id)
);
CREATE TABLE orders (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    customer_id bigint NOT NULL REFERENCES customer,
    warehouse_id bigint NOT NULL REFERENCES warehouse,
    shipment_id bigint,
    created_at timestamptz NOT NULL DEFAULT now(),
    status text NOT NULL DEFAULT 'new' CHECK (status IN ('new','assigned','dispatched','delivered','cancelled')),
    FOREIGN KEY (shipment_id, warehouse_id) REFERENCES shipment(id, warehouse_id)
);
CREATE TABLE order_item (
    order_id bigint REFERENCES orders,
    product_id bigint REFERENCES product,
    units integer NOT NULL CHECK (units > 0),
    PRIMARY KEY (order_id, product_id)
);
COMMIT;

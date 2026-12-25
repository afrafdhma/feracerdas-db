ALTER TABLE shipment
 ADD COLUMN due_at timestamptz,
 ADD COLUMN delivered_at timestamptz,
 ADD COLUMN cost_idr numeric(16,2) CHECK (cost_idr >= 0);

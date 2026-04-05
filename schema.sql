-- Database schema for manufacturer chatbot
-- Run this SQL against your PostgreSQL database

-- Enable pg_trgm extension for fuzzy search
CREATE EXTENSION IF NOT EXISTS pg_trgm;

-- Manufacturer details table
CREATE TABLE IF NOT EXISTS mdm_manufacturer_details (
    id SERIAL PRIMARY KEY,
    manufacturer_code VARCHAR(50) UNIQUE NOT NULL,
    manufacturer_name VARCHAR(255) NOT NULL
);

-- Item master manufacturer reference table
CREATE TABLE IF NOT EXISTS mdm_item_master_manufacturer_reference (
    id SERIAL PRIMARY KEY,
    hers_number VARCHAR(50),
    manufacturer_part_number VARCHAR(100),
    oem_part_number VARCHAR(100),
    oem_model_number VARCHAR(100),
    oem_serial_number VARCHAR(100),
    drawing_number VARCHAR(100),
    tag_number VARCHAR(100),
    assembly_number VARCHAR(100),
    material_status VARCHAR(50),
    material_number VARCHAR(50),
    manufacturer_id INTEGER REFERENCES mdm_manufacturer_details(id)
);

-- Create indexes for exact search
CREATE INDEX IF NOT EXISTS idx_hers_number ON mdm_item_master_manufacturer_reference(hers_number);
CREATE INDEX IF NOT EXISTS idx_manufacturer_part_number ON mdm_item_master_manufacturer_reference(manufacturer_part_number);
CREATE INDEX IF NOT EXISTS idx_oem_part_number ON mdm_item_master_manufacturer_reference(oem_part_number);
CREATE INDEX IF NOT EXISTS idx_oem_model_number ON mdm_item_master_manufacturer_reference(oem_model_number);
CREATE INDEX IF NOT EXISTS idx_oem_serial_number ON mdm_item_master_manufacturer_reference(oem_serial_number);
CREATE INDEX IF NOT EXISTS idx_drawing_number ON mdm_item_master_manufacturer_reference(drawing_number);
CREATE INDEX IF NOT EXISTS idx_tag_number ON mdm_item_master_manufacturer_reference(tag_number);

-- Create GIN indexes for fuzzy search with pg_trgm
CREATE INDEX IF NOT EXISTS idx_hers_trgm ON mdm_item_master_manufacturer_reference USING gin (hers_number gin_trgm_ops);
CREATE INDEX IF NOT EXISTS idx_manufacturer_part_trgm ON mdm_item_master_manufacturer_reference USING gin (manufacturer_part_number gin_trgm_ops);
CREATE INDEX IF NOT EXISTS idx_oem_part_trgm ON mdm_item_master_manufacturer_reference USING gin (oem_part_number gin_trgm_ops);
CREATE INDEX IF NOT EXISTS idx_oem_model_trgm ON mdm_item_master_manufacturer_reference USING gin (oem_model_number gin_trgm_ops);

-- Insert sample data for testing
INSERT INTO mdm_manufacturer_details (manufacturer_code, manufacturer_name) VALUES
    ('ABC', 'ABC Corp'),
    ('XYZ', 'XYZ Industries'),
    ('GPI', 'Global Parts Inc')
ON CONFLICT (manufacturer_code) DO NOTHING;

INSERT INTO mdm_item_master_manufacturer_reference (
    hers_number, manufacturer_part_number, oem_part_number, oem_model_number,
    oem_serial_number, drawing_number, tag_number, assembly_number,
    material_status, material_number, manufacturer_id
) VALUES
    ('21000506', 'ABC-1234', 'OEM-5678', 'MT-100', 'SN-1000', 'DRW-001', 'TAG-A1', 'ASM-001', 'ACTIVE', 'MAT-001', 1),
    ('21000507', 'ABC-1235', 'OEM-5679', 'MT-101', 'SN-1001', 'DRW-002', 'TAG-A2', 'ASM-002', 'ACTIVE', 'MAT-002', 1),
    ('31000508', 'XYZ-9999', 'OEM-8888', 'MT-500', 'SN-5000', 'DRW-500', 'TAG-B1', 'ASM-500', 'ACTIVE', 'MAT-500', 2)
ON CONFLICT DO NOTHING;

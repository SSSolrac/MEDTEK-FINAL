USE medtek_dss;

ALTER TABLE hubs
    ADD COLUMN operational_status VARCHAR(50) NULL AFTER hub_type,
    ADD COLUMN source_location_name VARCHAR(100) NULL AFTER hub_name,
    ADD COLUMN notes TEXT NULL;

UPDATE hubs
SET hub_type = 'HEADQUARTERS_CENTRAL',
    source_location_name = 'PARANAQUE',
    operational_status = 'ACTIVE',
    active_flag = TRUE,
    notes = 'MedTek headquarters / central location; cost source labeled Paranaque.'
WHERE hub_code = 'MANILA';

UPDATE hubs
SET hub_type = 'REGIONAL_LOCATION',
    source_location_name = 'CEBU',
    operational_status = 'ACTIVE',
    active_flag = TRUE,
    notes = 'Active regional location.'
WHERE hub_code = 'CEBU';

UPDATE hubs
SET hub_type = 'REGIONAL_LOCATION',
    source_location_name = 'CDO',
    operational_status = 'ACTIVE',
    active_flag = TRUE,
    notes = 'Active regional location.'
WHERE hub_code = 'CDO';

UPDATE hubs
SET hub_type = 'REGIONAL_LOCATION',
    source_location_name = 'DAVAO',
    operational_status = 'ACTIVE',
    active_flag = TRUE,
    notes = 'Active regional location.'
WHERE hub_code = 'DAVAO';

UPDATE hubs
SET hub_type = 'REGIONAL_LOCATION',
    operational_status = 'NON_MOVING',
    active_flag = FALSE,
    notes = 'MedTek identified this location as non-moving; excluded from active logistics simulation.'
WHERE hub_code IN ('ILOILO', 'PAMPANGA', 'CAGAYAN');

ALTER TABLE facility_costs
    ADD COLUMN cost_component VARCHAR(100) NULL AFTER hub_code,
    ADD COLUMN cost_category VARCHAR(100) NULL AFTER cost_component,
    ADD COLUMN weekly_equivalent DECIMAL(18,4) NULL AFTER cost_amount,
    ADD COLUMN annualized_reference DECIMAL(18,4) NULL AFTER weekly_equivalent,
    ADD COLUMN cost_basis VARCHAR(100) NULL,
    ADD COLUMN direct_tlc_use_flag BOOLEAN DEFAULT FALSE;

SELECT
    hub_code,
    hub_name,
    hub_type,
    operational_status,
    active_flag
FROM hubs
ORDER BY hub_code;

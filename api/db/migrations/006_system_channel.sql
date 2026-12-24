-- 006 · Cases opened by the system itself (recurrence cases under C029).
ALTER TABLE grievance DROP CONSTRAINT grievance_channel_check;
ALTER TABLE grievance ADD CONSTRAINT grievance_channel_check CHECK (channel IN ('web','voice','whatsapp','officer','system'));

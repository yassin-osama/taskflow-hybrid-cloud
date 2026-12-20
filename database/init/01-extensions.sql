-- Ensures pgcrypto is available if needed alongside PostgreSQL 16's built-in gen_random_uuid()
CREATE EXTENSION IF NOT EXISTS pgcrypto;

-- migrations/001_init.sql
-- URL Shortener Database Schema Initialization

-- Table for storing short URLs and their metadata
CREATE TABLE IF NOT EXISTS urls (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    short_code TEXT NOT NULL UNIQUE,
    long_url TEXT NOT NULL,
    clicks INTEGER NOT NULL DEFAULT 0,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    expires_at TIMESTAMP NULL
);

-- Index for fast lookup by short_code
CREATE INDEX IF NOT EXISTS idx_urls_short_code ON urls(short_code);

-- Index for expiration checks (useful for cleanup jobs or validation)
CREATE INDEX IF NOT EXISTS idx_urls_expires_at ON urls(expires_at);
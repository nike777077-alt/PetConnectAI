USE petconnect_ai;
-- Run once in MySQL Workbench to permit the protected admin role.
ALTER TABLE users
MODIFY role ENUM('owner','shelter','sitter','admin') NOT NULL DEFAULT 'owner';

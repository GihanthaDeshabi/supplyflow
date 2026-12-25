#!/bin/bash
# Runs once, when the database volume is empty. One database and one login per service; no login
# can connect to another service's database. (scripts/create_databases.py does this without Docker.)
set -euo pipefail

create() {
  psql -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d postgres -v name="supplyflow_$1" -v password="$2" <<'SQL'
CREATE ROLE :"name" LOGIN PASSWORD :'password';
CREATE DATABASE :"name" OWNER :"name";
REVOKE CONNECT ON DATABASE :"name" FROM PUBLIC;
SQL
}

create identity "$IDENTITY_DB_PASSWORD"
create inventory "$INVENTORY_DB_PASSWORD"
create order "$ORDER_DB_PASSWORD"

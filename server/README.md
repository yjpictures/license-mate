# Preface

It is preferred to use containers, kindly refer to the `README.md` in `/docker` directory.

If you still prefer to do development on your local environment, read along. All the commands mentioned here are to be run from inside `/server` directory.

# Development

## First time dev setup

This will create and activate the virtual environment - `poetry shell`

This will install all dependencies - `poetry install`

```PowerShell
poetry shell
poetry install
```

## Run the flask server for development

Make sure poetry environment is enabled, then run the following code

```PowerShell
flask --app main run --debug --port 80
```

## How to add packages

```PowerShell
poetry add <package>
poetry add <package> --group prod
```

## How to remove packages

```PowerShell
poetry remove <package>
```

## Sample .env file

The `.env` file goes in `/server` directory.

```env
# =========================
# OPTIONAL FIELDS
# =========================
# This is for the name of MongoDB database
# default: production
SERVER_ENV=development
# -------------------------
# This is for the auto-generated license key length
# default: 32
LICENSE_LEN=16
# -------------------------
# This is the connection string for MongoDB database
# default: mongodb://database:27017/
MONGODB_URI=mongodb+srv://<username>:<password>@<yourcluster>.mongodb.net/
# -------------------------

# =========================
# PASSWORDS FOR REST APIs
# =========================
# This user type can create, validate, update, get-all, delete a license
ADMIN_PWD=<admin_password>
# -------------------------
# This user type can create, validate, update, delete a license
MANAGER_PWD=<manager_password>
# -------------------------
# This user type can validate a license
CLIENT_PWD=<client_password>
# -------------------------

# =========================
# USER CONFIGURABLE SECTION
# =========================
# These are the fields that will be created for each license
REQUIRED_CREATE=name, email, company, product, machine-node, machine-sn
# -------------------------
# These are the fields that are used to check if a new license is unique or not
# If ANY of these fields have duplicate values in database then a license will not be created
# These fields SHOULD be in the 'REQUIRED_CREATE' and should match the case
UNIQUE_VALIDATE=email, machine-node, machine-sn
# -------------------------
# These are the fields that must match the stored license when /api/v1/validate is called
# Must be a subset of 'REQUIRED_CREATE' and match the case
# default: machine-sn (if present in 'REQUIRED_CREATE', otherwise no machine fields are enforced)
VALIDATE_MACHINE_FIELDS=machine-sn
# -------------------------
```

# License validation

`POST /api/v1/validate` requires a JSON payload containing `_id` and every field listed in `VALIDATE_MACHINE_FIELDS`. Comparison ignores surrounding whitespace and treats numeric and string values equally. A license is only valid when the ID exists, all machine identity fields match, and today falls between `created` and `expiry`.

Any invalid request (unknown ID, mismatched or missing machine identity, expired license, or missing/malformed JSON) returns the same `404 {"message": "License is not valid"}` response so that IDs and machine bindings cannot be enumerated. Note: this replaces the previous `GET /api/v1/validate?_id=...` and its `202` expired response.

# Production

## Deployment

```PowerShell
poetry install --with prod
gunicorn main:app
```

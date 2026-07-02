# """
# azure_upload.py
# ----------------
# Rayuga Smart Factory IoT Platform - Azure Cloud Upload Module

# Uploads generated sensor JSON files to Azure Data Lake Storage Gen2 (landing
# zone), matching the project architecture:

#     JSON Files Generated -> SFTP / API -> ADLS Gen2 (landing) -> Databricks ...

# Supports two transfer methods, controlled by the AZURE_UPLOAD_METHOD setting
# below:

#     "api"   - Uses the Azure Storage SDK (azure-storage-file-datalake) to
#               upload directly to the storage account over HTTPS. Simpler,
#               faster, and the recommended default for most setups.

#     "sftp"  - Uses the native SFTP endpoint on ADLS Gen2 (must be enabled on
#               the storage account) via paramiko. Matches the SFTP step shown
#               in the original architecture diagram.

#     "off"   - Uploads are skipped entirely (default). This lets
#               generate_sensor_data.py run normally on a machine with no
#               Azure credentials configured, with zero impact on local use.

# SETUP
# -----
# 1. Install the extra dependency for whichever method you use:
#        pip install azure-storage-file-datalake     # for "api"
#        pip install paramiko                        # for "sftp"

# 2. Fill in the configuration block below with your storage account details,
#    OR set the equivalent environment variables (recommended so secrets are
#    not committed to source control):

#        AZURE_UPLOAD_METHOD       = api | sftp | off
#        AZURE_STORAGE_ACCOUNT     = your storage account name
#        AZURE_STORAGE_KEY         = your storage account access key (api mode)
#        AZURE_FILESYSTEM          = name of the ADLS Gen2 container/filesystem
#        AZURE_LANDING_PATH        = folder path inside the container, e.g. "landing"
#        AZURE_SFTP_USERNAME       = "<storage_account>.<local_user>" (sftp mode)
#        AZURE_SFTP_PASSWORD       = local user password (sftp mode, if using password auth)
#        AZURE_SFTP_KEY_PATH       = path to private key file (sftp mode, if using key auth)

# 3. Set AZURE_UPLOAD_METHOD to "api" or "sftp" to activate uploads.
# """

# import os
# import logging

# logging.basicConfig(level=logging.INFO, format="%(asctime)s [azure_upload] %(message)s")
# logger = logging.getLogger("azure_upload")

# # --------------------------------------------------------------------------
# # Configuration — fill these in, or set as environment variables instead.
# # Environment variables always take priority over the hardcoded defaults.
# # --------------------------------------------------------------------------

# AZURE_UPLOAD_METHOD = os.environ.get("AZURE_UPLOAD_METHOD", "off")  # "api" | "sftp" | "off"

# # --- API (Blob / ADLS Gen2 SDK) settings ---
# AZURE_STORAGE_ACCOUNT = os.environ.get("AZURE_STORAGE_ACCOUNT", "<your_storage_account_name>")
# AZURE_STORAGE_KEY = os.environ.get("AZURE_STORAGE_KEY", "<your_storage_account_key>")
# AZURE_FILESYSTEM = os.environ.get("AZURE_FILESYSTEM", "rayuga-landing")
# AZURE_LANDING_PATH = os.environ.get("AZURE_LANDING_PATH", "landing")

# # --- SFTP settings ---
# AZURE_SFTP_HOST = os.environ.get("AZURE_SFTP_HOST", f"{AZURE_STORAGE_ACCOUNT}.blob.core.windows.net")
# AZURE_SFTP_PORT = int(os.environ.get("AZURE_SFTP_PORT", "22"))
# AZURE_SFTP_USERNAME = os.environ.get("AZURE_SFTP_USERNAME", "<storage_account>.<local_user>")
# AZURE_SFTP_PASSWORD = os.environ.get("AZURE_SFTP_PASSWORD", "")
# AZURE_SFTP_KEY_PATH = os.environ.get("AZURE_SFTP_KEY_PATH", "")
# AZURE_SFTP_REMOTE_DIR = os.environ.get("AZURE_SFTP_REMOTE_DIR", f"/{AZURE_FILESYSTEM}/{AZURE_LANDING_PATH}")

# # --------------------------------------------------------------------------
# # Internal: lazily-created clients (so we don't import/connect unless needed)
# # --------------------------------------------------------------------------

# _datalake_client = None
# _sftp_client = None
# _sftp_transport = None


# def _get_datalake_file_system_client():
#     """Create (once) and return an ADLS Gen2 FileSystemClient for API uploads."""
#     global _datalake_client
#     if _datalake_client is not None:
#         return _datalake_client

#     try:
#         from azure.storage.filedatalake import DataLakeServiceClient
#     except ImportError as e:
#         raise RuntimeError(
#             "azure-storage-file-datalake is not installed. "
#             "Run: pip install azure-storage-file-datalake"
#         ) from e

#     account_url = f"https://{AZURE_STORAGE_ACCOUNT}.dfs.core.windows.net"
#     service_client = DataLakeServiceClient(account_url=account_url, credential=AZURE_STORAGE_KEY)
#     _datalake_client = service_client.get_file_system_client(file_system=AZURE_FILESYSTEM)
#     return _datalake_client


# def _get_sftp_client():
#     """Create (once) and return a paramiko SFTP client for SFTP uploads."""
#     global _sftp_client, _sftp_transport
#     if _sftp_client is not None:
#         return _sftp_client

#     try:
#         import paramiko
#     except ImportError as e:
#         raise RuntimeError("paramiko is not installed. Run: pip install paramiko") from e

#     transport = paramiko.Transport((AZURE_SFTP_HOST, AZURE_SFTP_PORT))

#     if AZURE_SFTP_KEY_PATH:
#         pkey = paramiko.RSAKey.from_private_key_file(AZURE_SFTP_KEY_PATH)
#         transport.connect(username=AZURE_SFTP_USERNAME, pkey=pkey)
#     else:
#         transport.connect(username=AZURE_SFTP_USERNAME, password=AZURE_SFTP_PASSWORD)

#     _sftp_transport = transport
#     _sftp_client = paramiko.SFTPClient.from_transport(transport)
#     return _sftp_client


# # --------------------------------------------------------------------------
# # Upload methods
# # --------------------------------------------------------------------------

# def _upload_via_api(local_file_path, filename):
#     """Upload a single file to ADLS Gen2 using the Azure SDK (HTTPS REST API)."""
#     fs_client = _get_datalake_file_system_client()
#     remote_path = f"{AZURE_LANDING_PATH}/{filename}"
#     file_client = fs_client.get_file_client(remote_path)

#     with open(local_file_path, "rb") as data:
#         file_contents = data.read()

#     file_client.upload_data(file_contents, overwrite=True)
#     logger.info(f"Uploaded via API -> {AZURE_FILESYSTEM}/{remote_path}")


# def _upload_via_sftp(local_file_path, filename):
#     """Upload a single file to ADLS Gen2's native SFTP endpoint."""
#     sftp = _get_sftp_client()
#     remote_path = f"{AZURE_SFTP_REMOTE_DIR}/{filename}"
#     sftp.put(local_file_path, remote_path)
#     logger.info(f"Uploaded via SFTP -> {remote_path}")


# # --------------------------------------------------------------------------
# # Public entry point — called from generate_sensor_data.py
# # --------------------------------------------------------------------------

# def upload_file(local_file_path):
#     """
#     Upload one JSON telemetry file to Azure, using whichever method is
#     configured via AZURE_UPLOAD_METHOD. Safe to call even when uploads are
#     turned off ("off") — it will simply do nothing in that case.

#     Any upload failure is logged but never raised, so a network/credential
#     problem during a bulk generation run never crashes data generation.
#     """
#     if AZURE_UPLOAD_METHOD == "off":
#         return

#     filename = os.path.basename(local_file_path)

#     try:
#         if AZURE_UPLOAD_METHOD == "api":
#             _upload_via_api(local_file_path, filename)
#         elif AZURE_UPLOAD_METHOD == "sftp":
#             _upload_via_sftp(local_file_path, filename)
#         else:
#             logger.warning(f"Unknown AZURE_UPLOAD_METHOD '{AZURE_UPLOAD_METHOD}'. Skipping upload.")
#     except Exception as e:
#         logger.error(f"Failed to upload {filename} via {AZURE_UPLOAD_METHOD}: {e}")


# def close():
#     """Optional cleanup — call at the end of a bulk run to close SFTP connections."""
#     global _sftp_client, _sftp_transport
#     if _sftp_client is not None:
#         _sftp_client.close()
#         _sftp_client = None
#     if _sftp_transport is not None:
#         _sftp_transport.close()
#         _sftp_transport = None
"""
azure_upload.py

Rayuga Smart Factory IoT Platform
Azure ADLS Gen2 Upload Module

Uploads generated JSON sensor files into Azure Data Lake Storage Gen2.


Architecture

Sensor Generator
      |
      v
azure_upload.py
      |
      v
ADLS Gen2 (Landing)
      |
      v
Databricks Auto Loader
      |
      v
Bronze -> Silver -> Gold

"""

import os
import logging
from datetime import datetime

from azure.storage.filedatalake import DataLakeServiceClient
from config import (
    AZURE_STORAGE_CONNECTION_STRING,
    FILE_SYSTEM_NAME
)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [Azure Upload] %(message)s"
)

logger = logging.getLogger("azure_upload")


# -----------------------------------------------------
# Configuration
# -----------------------------------------------------

AZURE_UPLOAD_METHOD = "api"

# Folder inside Landing container
AZURE_LANDING_PATH = "raw"

# Optional SFTP Configuration
AZURE_SFTP_HOST = ""
AZURE_SFTP_PORT = 22
AZURE_SFTP_USERNAME = ""
AZURE_SFTP_PASSWORD = ""
AZURE_SFTP_KEY_PATH = ""

# -----------------------------------------------------
# Internal Clients
# -----------------------------------------------------

_datalake_client = None
_sftp_client = None
_sftp_transport = None


# -----------------------------------------------------
# ADLS Client
# -----------------------------------------------------

def _get_datalake_file_system_client():

    global _datalake_client

    if _datalake_client is not None:
        return _datalake_client

    service_client = DataLakeServiceClient.from_connection_string(
        AZURE_STORAGE_CONNECTION_STRING
    )

    _datalake_client = service_client.get_file_system_client(
        FILE_SYSTEM_NAME
    )

    logger.info("Connected to ADLS Gen2.")

    return _datalake_client


# -----------------------------------------------------
# SFTP Client (Optional)
# -----------------------------------------------------

def _get_sftp_client():

    global _sftp_client
    global _sftp_transport

    if _sftp_client:
        return _sftp_client

    import paramiko

    transport = paramiko.Transport(
        (AZURE_SFTP_HOST, AZURE_SFTP_PORT)
    )

    if AZURE_SFTP_KEY_PATH:

        private_key = paramiko.RSAKey.from_private_key_file(
            AZURE_SFTP_KEY_PATH
        )

        transport.connect(
            username=AZURE_SFTP_USERNAME,
            pkey=private_key
        )

    else:

        transport.connect(
            username=AZURE_SFTP_USERNAME,
            password=AZURE_SFTP_PASSWORD
        )

    _sftp_transport = transport

    _sftp_client = paramiko.SFTPClient.from_transport(
        transport
    )

    return _sftp_client


# -----------------------------------------------------
# Upload via Azure SDK
# -----------------------------------------------------

def _upload_via_api(local_file_path):

    fs_client = _get_datalake_file_system_client()

    filename = os.path.basename(local_file_path)

    today = datetime.now()

    remote_path = (
        f"{AZURE_LANDING_PATH}/"
        f"{today.year}/"
        f"{today.month:02d}/"
        f"{today.day:02d}/"
        f"{filename}"
    )

    file_client = fs_client.get_file_client(remote_path)

    with open(local_file_path, "rb") as file_data:

        file_client.upload_data(
            file_data,
            overwrite=True
        )

    logger.info(f"Uploaded -> {remote_path}")


# -----------------------------------------------------
# Upload via SFTP
# -----------------------------------------------------

def _upload_via_sftp(local_file_path):

    sftp = _get_sftp_client()

    filename = os.path.basename(local_file_path)

    remote_path = f"/{FILE_SYSTEM_NAME}/{AZURE_LANDING_PATH}/{filename}"

    sftp.put(local_file_path, remote_path)

    logger.info(f"Uploaded via SFTP -> {remote_path}")


# -----------------------------------------------------
# Public Upload Function
# -----------------------------------------------------

def upload_file(local_file_path):

    if AZURE_UPLOAD_METHOD.lower() == "off":
        return

    try:

        if AZURE_UPLOAD_METHOD.lower() == "api":

            _upload_via_api(local_file_path)

        elif AZURE_UPLOAD_METHOD.lower() == "sftp":

            _upload_via_sftp(local_file_path)

        else:

            logger.warning("Unknown upload method.")

    except Exception as e:

        logger.error(f"Upload failed: {e}")


# -----------------------------------------------------
# Bulk Upload Folder
# -----------------------------------------------------

def upload_folder(folder_path):

    if not os.path.exists(folder_path):

        logger.error("Folder not found.")

        return

    files = [
        f for f in os.listdir(folder_path)
        if f.endswith(".json")
    ]

    logger.info(f"Uploading {len(files)} JSON files...")

    for file in files:

        upload_file(
            os.path.join(folder_path, file)
        )

    logger.info("Upload Completed.")


# -----------------------------------------------------
# Cleanup
# -----------------------------------------------------

def close():

    global _sftp_client
    global _sftp_transport

    if _sftp_client:

        _sftp_client.close()

        _sftp_client = None

    if _sftp_transport:

        _sftp_transport.close()

        _sftp_transport = None


# -----------------------------------------------------
# Test
# -----------------------------------------------------

if __name__ == "__main__":

    print("Starting Azure Upload Test...")

    upload_folder("sensor_data")

    print("Finished Azure Upload Test.")

    close()
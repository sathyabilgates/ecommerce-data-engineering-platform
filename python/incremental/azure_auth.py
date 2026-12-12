import os as portfolio_os
import os
from pathlib import Path
from functools import lru_cache
from atexit import register
from dotenv import dotenv_values
from azure.identity import CertificateCredential
from azure.storage.filedatalake import DataLakeServiceClient
from azure.keyvault.secrets import SecretClient

BASE_DIR = Path(__file__).resolve().parent

@lru_cache(maxsize=1)
def automation_config():
    path = BASE_DIR / 'config/.env.automation'
    if path.stat().st_mode & 0o077:
        raise RuntimeError('Unsafe automation config permissions')
    config = dotenv_values(path)
    for name in ('AZURE_TENANT_ID','AZURE_CLIENT_ID','AZURE_SUBSCRIPTION_ID','AZURE_CERTIFICATE_PATH','AZURE_KEY_VAULT_URL','MYSQL_PASSWORD_SECRET','SNOWFLAKE_PASSPHRASE_SECRET'):
        if not config.get(name):
            raise RuntimeError(f'Missing automation configuration: {name}')
    return config

@lru_cache(maxsize=1)
def get_credential():
    config = automation_config()
    path = Path(config['AZURE_CERTIFICATE_PATH']).expanduser()
    if not path.is_file() or path.stat().st_mode & 0o077:
        raise RuntimeError('Missing certificate or unsafe permissions')
    credential = CertificateCredential(tenant_id=config['AZURE_TENANT_ID'], client_id=config['AZURE_CLIENT_ID'], certificate_path=str(path))
    register(credential.close)
    return credential

def get_secret(config_key):
    config = automation_config()
    with SecretClient(vault_url=config['AZURE_KEY_VAULT_URL'], credential=get_credential()) as client:
        value = client.get_secret(config[config_key]).value
        if not value:
            raise RuntimeError(f'Empty required secret: {config_key}')
        return value

def get_adls_client():
    return DataLakeServiceClient(account_url=portfolio_os.environ["AZURE_STORAGE_ACCOUNT_URL"], credential=get_credential())

if __name__ == '__main__':
    with get_adls_client() as client:
        client.get_file_system_client('incremental').get_file_system_properties()
    print('ADLS incremental authentication: SUCCESS')

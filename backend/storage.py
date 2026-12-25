"""Local development storage and Azure Blob-backed production file storage."""
import os
from pathlib import Path
from urllib.parse import urlparse


class FileStore:
    def __init__(self):
        self.connection_string=os.getenv('AZURE_STORAGE_CONNECTION_STRING','').strip()
        self.container=os.getenv('AZURE_STORAGE_CONTAINER','career-compass').strip()
        self._service=None

    @property
    def blob_enabled(self):
        return bool(self.connection_string)

    def _ensure_service(self):
        from azure.storage.blob import BlobServiceClient
        if self._service is None:
            self._service=BlobServiceClient.from_connection_string(self.connection_string)
        return self._service

    def _blob(self,key):
        return self._ensure_service().get_blob_client(container=self.container,blob=key)

    def check_ready(self):
        if self.blob_enabled:
            self._ensure_service().get_container_client(self.container).get_container_properties()

    def save_bytes(self,key,data,local_root):
        key=key.replace('\\','/').lstrip('/')
        if self.blob_enabled:
            self._blob(key).upload_blob(data,overwrite=True)
            return 'blob://'+key
        path=Path(local_root)/key
        path.parent.mkdir(parents=True,exist_ok=True)
        path.write_bytes(data)
        return str(path.resolve())

    def read_bytes(self,reference):
        if reference.startswith('blob://'):
            return self._blob(reference[7:]).download_blob().readall()
        return Path(reference).read_bytes()

    def exists(self,reference):
        if reference.startswith('blob://'):
            return self._blob(reference[7:]).exists()
        return Path(reference).is_file()

    def sibling(self,reference,suffix):
        if reference.startswith('blob://'):
            stem=reference.rsplit('.',1)[0]
            return stem+suffix
        return str(Path(reference).with_suffix(suffix))


store=FileStore()

import os
import uuid
from typing import Optional
from supabase import create_client, Client
from utils.logger import get_logger

logger = get_logger(__name__)

class StorageService:
    def __init__(self):
        self.supabase_url = os.getenv("SUPABASE_URL")
        self.supabase_key = os.getenv("SUPABASE_KEY")
        
        if self.supabase_url and self.supabase_key:
            self.supabase: Client = create_client(self.supabase_url, self.supabase_key)
        else:
            self.supabase = None
            logger.warning("Supabase credentials not configured, using local storage")
    
    async def save_file(self, file_content: bytes, filename: str, content_type: str) -> str:
        """Save file to storage and return URL"""
        try:
            if self.supabase:
                return await self._save_to_supabase(file_content, filename, content_type)
            else:
                return await self._save_locally(file_content, filename)
                
        except Exception as e:
            logger.error(f"Failed to save file {filename}: {e}")
            raise e
    
    async def download_file(self, file_url: str) -> bytes:
        """Download file from storage"""
        try:
            if self.supabase and file_url.startswith("supabase://"):
                return await self._download_from_supabase(file_url)
            else:
                return await self._download_locally(file_url)
                
        except Exception as e:
            logger.error(f"Failed to download file {file_url}: {e}")
            raise e
    
    async def delete_file(self, file_url: str) -> bool:
        """Delete file from storage"""
        try:
            if self.supabase and file_url.startswith("supabase://"):
                return await self._delete_from_supabase(file_url)
            else:
                return await self._delete_locally(file_url)
                
        except Exception as e:
            logger.error(f"Failed to delete file {file_url}: {e}")
            return False
    
    async def _save_to_supabase(self, file_content: bytes, filename: str, content_type: str) -> str:
        """Save file to Supabase storage"""
        try:
            # Generate unique filename
            file_extension = os.path.splitext(filename)[1]
            unique_filename = f"{uuid.uuid4()}{file_extension}"
            
            # Upload to Supabase
            result = self.supabase.storage.from_("documents").upload(
                unique_filename,
                file_content,
                {"content-type": content_type}
            )
            
            if result.get("error"):
                raise Exception(f"Supabase upload error: {result['error']}")
            
            # Get public URL
            public_url = self.supabase.storage.from_("documents").get_public_url(unique_filename)
            
            logger.info(f"File saved to Supabase: {unique_filename}")
            return f"supabase://{unique_filename}"
            
        except Exception as e:
            logger.error(f"Supabase save failed: {e}")
            raise e
    
    async def _save_locally(self, file_content: bytes, filename: str) -> str:
        """Save file locally"""
        try:
            # Create uploads directory if it doesn't exist
            upload_dir = "uploads"
            os.makedirs(upload_dir, exist_ok=True)
            
            # Generate unique filename
            file_extension = os.path.splitext(filename)[1]
            unique_filename = f"{uuid.uuid4()}{file_extension}"
            file_path = os.path.join(upload_dir, unique_filename)
            
            # Save file
            with open(file_path, "wb") as f:
                f.write(file_content)
            
            logger.info(f"File saved locally: {file_path}")
            return f"local://{file_path}"
            
        except Exception as e:
            logger.error(f"Local save failed: {e}")
            raise e
    
    async def _download_from_supabase(self, file_url: str) -> bytes:
        """Download file from Supabase"""
        try:
            filename = file_url.replace("supabase://", "")
            result = self.supabase.storage.from_("documents").download(filename)
            
            if result.get("error"):
                raise Exception(f"Supabase download error: {result['error']}")
            
            return result
            
        except Exception as e:
            logger.error(f"Supabase download failed: {e}")
            raise e
    
    async def _download_locally(self, file_url: str) -> bytes:
        """Download file locally"""
        try:
            file_path = file_url.replace("local://", "")
            
            with open(file_path, "rb") as f:
                return f.read()
                
        except Exception as e:
            logger.error(f"Local download failed: {e}")
            raise e
    
    async def _delete_from_supabase(self, file_url: str) -> bool:
        """Delete file from Supabase"""
        try:
            filename = file_url.replace("supabase://", "")
            result = self.supabase.storage.from_("documents").remove([filename])
            
            if result.get("error"):
                logger.error(f"Supabase delete error: {result['error']}")
                return False
            
            return True
            
        except Exception as e:
            logger.error(f"Supabase delete failed: {e}")
            return False
    
    async def _delete_locally(self, file_url: str) -> bool:
        """Delete file locally"""
        try:
            file_path = file_url.replace("local://", "")
            
            if os.path.exists(file_path):
                os.remove(file_path)
                return True
            
            return False
            
        except Exception as e:
            logger.error(f"Local delete failed: {e}")
            return False

# Global storage service instance
storage_service = StorageService()

async def save_file_to_storage(file, filename: str) -> str:
    """Save uploaded file to storage"""
    content = await file.read()
    return await storage_service.save_file(content, filename, file.content_type)

async def download_file_from_storage(file_url: str) -> str:
    """Download file from storage and return local path"""
    content = await storage_service.download_file(file_url)
    
    # Save to temporary file
    temp_filename = f"temp_{uuid.uuid4()}"
    with open(temp_filename, "wb") as f:
        f.write(content)
    
    return temp_filename

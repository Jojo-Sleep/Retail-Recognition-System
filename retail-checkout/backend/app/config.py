from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parents[1] # backend/目录
class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(BASE_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore"
    )

    db_host: str = "localhost"
    db_port: int = 3306
    db_user: str = "root"
    db_password: str = "123456"
    db_name: str = "retail_db"
    mock_recognition: bool = True # 是否开启模拟识别 设为 false 才走真模型

    @property
    def db_url(self) -> str:
        return (
            f'mysql+pymysql://{self.db_user}:{self.db_password}'
            f'@{self.db_host}:{self.db_port}/{self.db_name}'
            '?charset=utf8mb4'
        )

settings = Settings()
    
from pydantic import BaseModel, HttpUrl

class RunCreate(BaseModel):
    target_url: HttpUrl
    mode: str = "read_only"

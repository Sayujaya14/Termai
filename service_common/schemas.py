"""Shared Pydantic request/response models for API services."""

from pydantic import BaseModel


class LoginBody(BaseModel):
    username: str
    password: str


class LlmSettingsBody(BaseModel):
    provider: str
    api_key: str = ""
    base_url: str
    model: str
    fallback_model: str = ""
    max_output_tokens: int | None = None


class ThemeBody(BaseModel):
    theme: str


class TaskBody(BaseModel):
    task: str
    workspace: str
    summary: str = ""


class SummaryBody(BaseModel):
    workspace: str
    summary: str


class TurnBody(BaseModel):
    user_message: str
    assistant_message: str
    workspace: str = ""


class PersonaBody(BaseModel):
    content: str


class SkillBody(BaseModel):
    content: str


class SkillCreateBody(BaseModel):
    filename: str
    title: str = ""
    when_to_use: str = ""
    steps_and_rules: str = ""
    content: str = ""


class RunBody(BaseModel):
    task: str
    upload_filename: str | None = None
    upload_data_b64: str | None = None

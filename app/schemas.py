from pydantic import BaseModel, Field, field_validator, ConfigDict
from typing import Literal
class Strict(BaseModel): model_config=ConfigDict(extra='forbid',str_strip_whitespace=True)
class Register(Strict):
    name:str=Field(min_length=1,max_length=80); email:str=Field(min_length=5,max_length=254); password:str=Field(min_length=8,max_length=128)
    @field_validator('email')
    @classmethod
    def email_valid(cls,v):
        if '@' not in v or '.' not in v.split('@')[-1] or ' ' in v: raise ValueError('Enter a valid email')
        return v.lower()
class Login(Strict):
    email:str=Field(max_length=254); password:str=Field(max_length=128)
class Profile(Strict):
    skills:list[str]=Field(default_factory=list,max_length=50); goal:str=Field(default='',max_length=400); location:str=Field(default='',max_length=100); work:Literal['','Remote','Hybrid','On-site']=''; min_salary:int=Field(default=0,ge=0,le=100000000); kind:Literal['','Internship','Full-time','Contract']=''
    @field_validator('skills')
    @classmethod
    def clean(cls,v): return list(dict.fromkeys(x.strip()[:80] for x in v if x.strip()))
class Search(Strict):
    query:str=Field(default='',max_length=500); location:str=Field(default='',max_length=100); work:Literal['','Remote','Hybrid','On-site']=''; kind:Literal['','Internship','Full-time','Contract']=''; min_salary:int=Field(default=0,ge=0,le=100000000); method:Literal['keyword','semantic','hybrid']='hybrid'; limit:int=Field(default=10,ge=1,le=30); personalize:bool=True
class Chat(Strict): message:str=Field(min_length=1,max_length=1800)
class Save(Strict): status:Literal['Saved','Applied','Interview','Rejected','Offer'] = 'Saved'
class Feedback(Strict): rating:Literal[-1,1]
class Job(Strict):
    id:str=Field(min_length=1,max_length=80,pattern=r'^[a-zA-Z0-9_-]+$'); title:str=Field(min_length=2,max_length=160); company:str=Field(min_length=1,max_length=100); location:str=Field(max_length=100); work:Literal['Remote','Hybrid','On-site']; kind:Literal['Internship','Full-time','Contract']; salary:int=Field(ge=0,le=100000000,description='Monthly INR, 0 = unknown'); skills:list[str]=Field(max_length=40); description:str=Field(min_length=10,max_length=4000); source:str=Field(default='Imported',max_length=100); url:str=Field(default='',max_length=1000); posted:str=Field(default='',max_length=30); demo:bool=False
    @field_validator('url')
    @classmethod
    def safe_url(cls,v):
        if v and not v.startswith(('https://','http://')): raise ValueError('URL must be HTTP(S)')
        return v
class ImportJobs(Strict): jobs:list[Job]=Field(min_length=1,max_length=250)

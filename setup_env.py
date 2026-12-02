from pathlib import Path
from secrets import token_hex
from cryptography.fernet import Fernet
p=Path('.env')
if p.exists(): raise SystemExit('.env already exists; not overwritten')
s=Path('.env.example').read_text()
for k,v in {'SECRET_KEY':token_hex(32),'OTP_KEY':token_hex(32),'FIELD_KEY':Fernet.generate_key().decode()}.items():
    s=s.replace(k+'=\n',k+'='+v+'\n')
p.write_text(s)
print('Edit .env with SQL Server and SMTP settings.')

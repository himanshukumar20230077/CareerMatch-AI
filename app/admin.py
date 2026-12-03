import getpass,secrets
from . import db,auth,config as c
from .schemas import Profile
if __name__=='__main__':
    if not c.ADMIN_EMAIL:raise SystemExit('Set ADMIN_EMAIL first')
    db.init();p=getpass.getpass('New admin password: ')
    if len(p)<12:raise SystemExit('Minimum 12 characters')
    with db.db() as conn:
        if db.one(conn,'SELECT id FROM users WHERE email=?',(c.ADMIN_EMAIL,)):db.run(conn,'UPDATE users SET password=? WHERE email=?',(auth.hash_password(p),c.ADMIN_EMAIL))
        else:db.run(conn,'INSERT INTO users VALUES (?,?,?,?,?)',(secrets.token_hex(16),c.ADMIN_EMAIL,'Administrator',auth.hash_password(p),db.pack(Profile().model_dump())))
    print('Admin provisioned')

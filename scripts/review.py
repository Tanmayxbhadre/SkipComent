"""Explicit local maintainer command. No user-supplied destinations."""
from backend import db
import argparse, datetime, re
parser=argparse.ArgumentParser()
parser.add_argument('target',choices=db.CAT)
parser.add_argument('alias')
parser.add_argument('--merge',action='store_true',help='Merge an existing alternative spelling into the reviewed target')
args=parser.parse_args()
alias=args.alias.casefold().strip()
if not re.fullmatch(r'[\w -]{3,55}',alias) or any(alias==r['name'].casefold() for r in db.CAT.values()):
    parser.error('Supply a distinct alternative spelling')
with db.connection() as c:
    if c.execute('SELECT 1 FROM aliases WHERE alias=? AND resource!=?',(alias,args.target)).fetchone():
        parser.error('Conflict with catalogue')
    if args.merge:
        c.execute('DELETE FROM corrections WHERE alias=?',(alias,))
    c.execute('INSERT INTO corrections VALUES(?,?,?)',(alias,args.target,datetime.date.today().isoformat()))
    c.execute('DELETE FROM jobs WHERE status="completed"')

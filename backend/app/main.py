from __future__ import annotations
import difflib, json, os, re, shutil, subprocess, uuid
from pathlib import Path
from datetime import datetime, timezone
from typing import Any
from fastapi import FastAPI, HTTPException
from .workflow import build_graph
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

app=FastAPI(title='ARA 70 API', version='0.1.0', description='Agente local para diagnóstico e revisão de projetos')
app.add_middleware(CORSMiddleware, allow_origins=['http://localhost:5173'], allow_methods=['*'], allow_headers=['*'])
MAX_FILE=1_000_000
IGNORE={'.git','node_modules','.venv','venv','dist','build','__pycache__','.next','coverage','.idea'}
ROOTS: dict[str,Path]={}
RUNS: dict[str,dict[str,Any]]={}

def repo_path(repo_id:str)->Path:
    p=ROOTS.get(repo_id)
    if not p or not p.exists(): raise HTTPException(404,'Repositório não encontrado nesta sessão.')
    return p

def safe_file(root:Path, rel:str)->Path:
    p=(root/rel).resolve()
    if root.resolve() not in p.parents and p!=root.resolve(): raise HTTPException(400,'Caminho inválido.')
    if any(part in IGNORE for part in p.relative_to(root.resolve()).parts): raise HTTPException(400,'Diretório ignorado.')
    return p

def walk(root:Path):
    for base,dirs,files in os.walk(root):
        dirs[:]=[d for d in dirs if d not in IGNORE and (not d.startswith('.') or d=='.github')]
        for name in files:
            p=Path(base)/name
            if not p.is_symlink() and p.is_file() and p.stat().st_size<=MAX_FILE and p.suffix.lower() in {'.py','.js','.jsx','.ts','.tsx','.json','.yml','.yaml','.toml','.md','.css','.html'}:
                yield p

@app.get('/api/health')
def health(): return {'status':'ok','agent':'ARA 70','version':'0.1.0'}

class SelectRepo(BaseModel): path:str=Field(min_length=1)
@app.post('/api/repositories')
def select_repo(body:SelectRepo):
    p=Path(body.path).expanduser().resolve()
    if not p.is_dir(): raise HTTPException(400,'Informe o caminho de uma pasta existente.')
    rid=uuid.uuid4().hex[:12]; ROOTS[rid]=p
    files=[str(f.relative_to(p)) for f in walk(p)]
    return {'id':rid,'name':p.name,'path':str(p),'files':files[:500],'file_count':len(files)}

@app.post('/api/repositories/{rid}/analyze')
def analyze(rid:str):
    root=repo_path(rid)
    return analysis_graph.invoke({'root':str(root)})['result']

@app.get('/api/repositories/{rid}/file')
def read_file(rid:str,path:str):
    root=repo_path(rid); f=safe_file(root,path)
    if not f.is_file() or f.stat().st_size>MAX_FILE: raise HTTPException(404,'Arquivo indisponível.')
    try: content=f.read_text(encoding='utf-8')
    except UnicodeDecodeError: raise HTTPException(400,'Arquivo binário não pode ser exibido.')
    return {'path':path,'content':content}

def analyze_repository(root_path:str):
    root=Path(root_path); issues=[]; files=list(walk(root))
    for f in files:
        rel=str(f.relative_to(root)); ext=f.suffix.lower()
        try: text=f.read_text(encoding='utf-8')
        except (UnicodeDecodeError,OSError): continue
        if ext=='.py':
            for n,line in enumerate(text.splitlines(),1):
                if re.search(r'\bexcept\s*:',line): issues.append(issue('warning','Exceção genérica',rel,n,'Captura qualquer erro e pode ocultar a causa real.','Capture exceções específicas ou registre o erro.'))
                if re.search(r'\beval\s*\(',line): issues.append(issue('high','Uso de eval',rel,n,'eval executa conteúdo como código.','Substitua por parser ou validação explícita.'))
            try: compile(text,rel,'exec')
            except SyntaxError as e: issues.append(issue('high','Erro de sintaxe Python',rel,e.lineno or 1,e.msg,'Corrija a sintaxe na linha indicada.'))
        if ext in {'.js','.jsx','.ts','.tsx'} and re.search(r'\bdebugger\s*;',text):
            n=text[:text.index('debugger')].count('\n')+1; issues.append(issue('info','Debugger esquecido',rel,n,'Há uma instrução debugger no código.','Remova antes de integrar a alteração.'))
        if f.name in {'package.json','pyproject.toml','requirements.txt'} and not text.strip(): issues.append(issue('high','Manifesto vazio',rel,1,'O arquivo de dependências está vazio.','Inclua as dependências e configurações esperadas.'))
    return {'repository':root.name,'files_scanned':len(files),'issues':issues,'summary':{'high':sum(i['severity']=='high' for i in issues),'warning':sum(i['severity']=='warning' for i in issues),'info':sum(i['severity']=='info' for i in issues)},'engine':'regras locais + validação sintática','notice':'Diagnósticos heurísticos; revise antes de aplicar.'}

analysis_graph=build_graph(analyze_repository)

def issue(severity,title,path,line,cause,suggestion): return {'id':uuid.uuid4().hex[:8],'severity':severity,'title':title,'path':path,'line':line,'cause':cause,'suggestion':suggestion}

class Edit(BaseModel): path:str; content:str
@app.post('/api/repositories/{rid}/edits')
def propose_edit(rid:str,body:Edit):
    root=repo_path(rid); f=safe_file(root,body.path)
    if not f.is_file(): raise HTTPException(404,'Arquivo não encontrado.')
    before=f.read_text(encoding='utf-8'); RUNS.setdefault(rid,{'history':[]})
    run_id=uuid.uuid4().hex[:10]
    RUNS[rid]['history'].append({'id':run_id,'path':body.path,'before':before,'after':body.content,'status':'pending','created_at':datetime.now(timezone.utc).isoformat()})
    diff=''.join(difflib.unified_diff(before.splitlines(True),body.content.splitlines(True),fromfile='a/'+body.path,tofile='b/'+body.path))
    return {'id':run_id,'path':body.path,'diff':diff,'status':'pending'}

class Decision(BaseModel): approve:bool
@app.post('/api/repositories/{rid}/history/{run_id}/decision')
def decision(rid:str,run_id:str,body:Decision):
    root=repo_path(rid); h=RUNS.get(rid,{}).get('history',[]); item=next((x for x in h if x['id']==run_id),None)
    if not item: raise HTTPException(404,'Alteração não encontrada.')
    if item['status']!='pending': raise HTTPException(409,'Esta alteração já foi decidida.')
    if body.approve:
        f=safe_file(root,item['path']); item['backup']=item['before']; f.write_text(item['after'],encoding='utf-8'); item['status']='applied'
    else: item['status']='rejected'
    return {'id':run_id,'status':item['status']}

@app.post('/api/repositories/{rid}/history/{run_id}/revert')
def revert(rid:str,run_id:str):
    root=repo_path(rid); h=RUNS.get(rid,{}).get('history',[]); item=next((x for x in h if x['id']==run_id),None)
    if not item or item['status']!='applied': raise HTTPException(404,'Alteração aplicada não encontrada.')
    f=safe_file(root,item['path'])
    if not f.is_file() or f.read_text(encoding='utf-8')!=item['after']: raise HTTPException(409,'O arquivo mudou após a aplicação; reversão cancelada para preservar suas alterações.')
    f.write_text(item['before'],encoding='utf-8'); item['status']='reverted'; return {'status':'reverted'}

@app.get('/api/repositories/{rid}/history')
def history(rid:str):
    repo_path(rid); return [{'id':x['id'],'path':x['path'],'status':x['status'],'created_at':x['created_at']} for x in RUNS.get(rid,{}).get('history',[])]

@app.post('/api/repositories/{rid}/tests')
def run_tests(rid:str):
    root=repo_path(rid)
    if not shutil.which('docker'):
        return {'status':'unavailable','message':'Docker não está disponível. Os testes não foram executados.'}
    has_python=bool(list(root.glob('test_*.py')) or list(root.glob('tests/test_*.py')) or (root/'pytest.ini').exists())
    has_node=False
    if (root/'package.json').exists():
        try: has_node='test' in json.loads((root/'package.json').read_text()).get('scripts',{})
        except (ValueError,OSError): pass
    if not has_python and not has_node: return {'status':'skipped','message':'Nenhum teste reconhecido (pytest ou script test do package.json).'}
    command=['docker','run','--rm','--network','none','--read-only','--tmpfs','/tmp:rw,nosuid,nodev,size=128m','--memory','512m','--pids-limit','128','--cap-drop','ALL','--security-opt','no-new-privileges','-v',f'{root}:/workspace:ro','-w','/workspace','ara70-test-runner:latest']
    command += ['python','-m','pytest','-q'] if has_python else ['npm','test','--','--run']
    try:
        result=subprocess.run(command,capture_output=True,text=True,timeout=90,shell=False)
        return {'status':'passed' if result.returncode==0 else 'failed','command':command[1:],'exit_code':result.returncode,'output':(result.stdout+'\n'+result.stderr)[-12000:]}
    except subprocess.TimeoutExpired: return {'status':'timeout','command':command[1:],'output':'Execução excedeu 90 segundos.'}

@app.get('/api/repositories/{rid}/git-diff')
def git_diff(rid:str):
    root=repo_path(rid)
    if not (root/'.git').exists(): return {'available':False,'diff':'Repositório Git não inicializado.'}
    r=subprocess.run(['git','-C',str(root),'diff','--'],capture_output=True,text=True,timeout=10,shell=False)
    return {'available':True,'diff':r.stdout[:30000]}

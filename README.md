<div align="center">
  <img src="docs/assets/logo.png" alt="ARA 70" width="620" />
  <h1>Agente que investiga e conserta projetos</h1>
  <p>Diagnóstico local, mudanças revisáveis e aprovação humana em cada correção.</p>
  <img src="https://img.shields.io/badge/status-MVP%20em%20desenvolvimento-e34246?style=flat-square" alt="Status" />
  <img src="https://img.shields.io/badge/Python-3.12-3776AB?style=flat-square&logo=python&logoColor=white" alt="Python" />
  <img src="https://img.shields.io/badge/React-18-61DAFB?style=flat-square&logo=react&logoColor=black" alt="React" />
  <img src="https://img.shields.io/badge/LangGraph-workflow-7C3AED?style=flat-square" alt="LangGraph" />
</div>

## Visão geral

O ARA 70 ajuda a localizar problemas em um repositório e preparar correções pequenas para revisão. O agente apresenta a causa provável, sugere um ajuste e mostra o diff. O arquivo só é alterado depois da aprovação explícita.

![Visão geral do painel ARA 70](docs/assets/dashboard.png)

## Fluxo de reparo

![Animação do fluxo: inspeção, diagnóstico, diff e aprovação](docs/assets/repair-flow.gif)

## O que já está disponível

- Seleção de uma pasta de projeto e leitura de arquivos de código e configuração.
- Diagnósticos iniciais para sintaxe Python, `eval`, captura genérica de exceções, `debugger` esquecido e manifestos vazios.
- Análise organizada em um workflow LangGraph.
- Preparação de alterações pontuais e comparação unificada antes/depois.
- Aprovação ou rejeição explícita antes de gravar uma mudança.
- Registro de alterações da sessão e reversão de correções aplicadas.
- Visualização do diff de trabalho do Git.
- Execução opcional de testes reconhecidos em contêiner Docker isolado.
- Interface React adaptável para acompanhar achados e propostas.

## Como funciona

1. Selecione a pasta do repositório na máquina onde a API está rodando.
2. Inicie a análise e escolha um diagnóstico para ver a causa e a sugestão.
3. Prepare uma correção; o ARA 70 apresenta o diff completo.
4. Aprove para gravar a alteração ou rejeite para descartar a proposta.
5. Consulte o histórico para acompanhar alterações e reverter uma correção aplicada.

## Executar localmente

Requisitos: Python 3.12+, Node.js 20+ e npm. Docker é necessário somente para executar os testes do projeto analisado.

**API**

```bash
cd backend
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

**Interface** — em outro terminal:

```bash
cd frontend
npm install
npm run dev
```

Abra `http://localhost:5173`. A API aceita conexões da interface local em `http://localhost:8000`.

Para habilitar o executor isolado, construa a imagem de testes uma vez:

```bash
docker build -f backend/runner.Dockerfile -t ara70-test-runner:latest backend
```

## Tecnologias

| Camada | Tecnologias |
|---|---|
| Interface | React, Vite, Lucide |
| API | Python, FastAPI, Pydantic |
| Fluxo do agente | LangGraph |
| Histórico e comparação | Git, unified diff |
| Execução opcional de testes | Docker com rede desativada, filesystem somente leitura e limites de recursos |

## Segurança e limites

O serviço foi pensado para uso local. Ele lê e altera arquivos somente na pasta selecionada, ignora diretórios comuns de dependências e rejeita caminhos que escapam do repositório. A execução de testes permanece desativada quando Docker não está disponível; quando habilitada, roda em contêiner sem rede e com o repositório montado em modo somente leitura.

Os diagnósticos são regras locais e heurísticas, não uma auditoria completa nem uma garantia de correção. O usuário revisa o diff antes de qualquer gravação. Dependências do projeto analisado não são instaladas automaticamente.

## Estrutura

```text
ara-70/
├── backend/
│   ├── app/                 # API, análise e workflow LangGraph
│   ├── Dockerfile           # API
│   └── runner.Dockerfile    # Executor de testes isolado
├── frontend/
│   └── src/                 # Painel React
└── docs/assets/             # Logo, capturas e animação
```

# ⚡ TaskFlow - Gerenciador de Projetos em Tempo Real

Um sistema moderno de gestão de tarefas (estilo Kanban) desenvolvido em **Python (Flask)**, utilizando **WebSockets (Flask-SocketIO)** para colaboração instantânea em tempo real e autenticação segura com **hash de senhas**.

---

## ✨ Funcionalidades

- **Autenticação Segura:** Sistema de Cadastro e Login com criptografia de senhas (`Werkzeug Security`), garantindo que cada usuário acesse apenas os seus próprios quadros.
- **Quadro Kanban Interativo:** Organização de tarefas dividida em colunas dinâmicas (*A Fazer*, *Em Progresso* e *Concluído*).
- **Tempo Real com WebSockets:** Sincronização instantânea de cartões e status entre diferentes usuários conectados ao mesmo projeto, sem precisar atualizar a página.
- **Banco de Dados Relacional:** Estrutura robusta em **SQLite** com restrições e integridade referencial (`FOREIGN KEY` com `ON DELETE CASCADE`).

---

## 🛠️ Tecnologias Utilizadas

- **Python & Flask** (Backend e rotas HTTP)
- **Flask-SocketIO** (Comunicação bidirecional em tempo real)
- **SQLite** (Banco de dados relacional)
- **HTML5, CSS3 & JavaScript** (Interface moderna e consumo de APIs via fetch)

---

## ⚙️ Como Executar o Projeto

### 1. Pré-requisitos
Certifique-se de ter o **Python** instalado.

### 2. Clonar o repositório
```bash
git clone [https://github.com/SEU-USUARIO/TaskFlow.git](https://github.com/SEU-USUARIO/TaskFlow.git)
cd TaskFlow
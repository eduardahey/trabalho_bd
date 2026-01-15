import tkinter as tk
from tkinter import ttk, messagebox
import psycopg2
import json
from datetime import datetime

DB_CONFIG = {
    'host': 'localhost',
    'dbname': 'trabalho_db',
    'user': 'postgres',  
    'password': '12345'
}

def get_connection():
    return psycopg2.connect(**DB_CONFIG)

def executar_consulta(sql, params=None):
    try:
        with get_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(sql, params)
                if cur.description:  
                    colnames = [desc[0] for desc in cur.description]
                    rows = cur.fetchall()
                    return colnames, rows
    except Exception as e:
        messagebox.showerror("Erro", str(e))
        return [], []

def criar_fatura_db(cpf, data_emissao, itens):
    try:
        with get_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "CALL criar_fatura(%s, %s, %s)",
                    (cpf, data_emissao, json.dumps(itens))
                )
        messagebox.showinfo("Sucesso", "Fatura criada com sucesso!")
    except psycopg2.errors.ForeignKeyViolation:
        messagebox.showerror(
            "Erro",
            "CPF não encontrado. Cadastre o cliente antes de criar a fatura."
        )
    except Exception as e:
        messagebox.showerror("Erro", str(e))


def remover_fatura(id_fatura):
    try:
        with get_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "DELETE FROM ItemFatura WHERE id_fatura = %s",
                    (id_fatura,)
                )
                cur.execute(
                    "DELETE FROM Fatura WHERE id_fatura = %s",
                    (id_fatura,)
                )
        messagebox.showinfo("Sucesso", "Fatura removida com sucesso!")
    except Exception as e:
        messagebox.showerror("Erro", str(e))

def cpf_existe(cpf):
    try:
        with get_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT 1 FROM Cliente WHERE cpf_cliente = %s",
                    (cpf,)
                )
                return cur.fetchone() is not None
    except Exception as e:
        messagebox.showerror("Erro", str(e))
        return False




class App(tk.Tk):
    def __init__(self):
        self.itens_fatura = []
        super().__init__()
        self.title("Gestão de Vendas")
        self.geometry("900x600")

        tabControl = ttk.Notebook(self)
        self.tab_consultas = ttk.Frame(tabControl)
        self.tab_inserir = ttk.Frame(tabControl)
        self.tab_remover = ttk.Frame(tabControl)

        tabControl.add(self.tab_consultas, text='Consultas')
        tabControl.add(self.tab_inserir, text='Inserir Fatura')
        tabControl.add(self.tab_remover, text='Remover Fatura')
        tabControl.pack(expand=1, fill="both")

        self.criar_gui_consultas()
        self.criar_gui_inserir()
        self.criar_gui_remover()

    def criar_gui_consultas(self):
        consultas = {
            "Total faturado por cliente (Pago)": """
                SELECT c.nome, SUM(f.valor_total) AS total_pago
                FROM Cliente c
                INNER JOIN Fatura f ON c.cpf_cliente = f.cpf_cliente
                WHERE f.status_pagamento = 'Pago'
                GROUP BY c.nome;
            """,
            "Vendedores com leads não convertidos": """
                SELECT v.nome AS vendedor, l.nome AS lead
                FROM Vendedor v
                INNER JOIN Acompanha a ON v.id_vendedor = a.id_vendedor
                INNER JOIN Lead l ON a.id_lead = l.id_lead
                WHERE a.data_fim IS NULL;
            """,
            "Clientes com faturas pendentes/atrasadas": """
                SELECT nome, email
                FROM Cliente
                WHERE cpf_cliente IN (
                    SELECT cpf_cliente
                    FROM Fatura
                    WHERE status_pagamento IN ('Pendente', 'Atrasado')
                );
            """,
            "Produtos acima da média": """
                SELECT nome_produto, preco_unitario
                FROM Produto
                WHERE preco_unitario > (
                    SELECT AVG(preco_unitario) FROM Produto
                );
            """,
            "Leads associados a vendedores": """
                SELECT l.nome, l.status_funil
                FROM Lead l
                WHERE EXISTS (
                    SELECT 1
                    FROM Acompanha a
                    WHERE a.id_lead = l.id_lead
                );
            """,
            "Resumo de vendas (>3000)": """
                SELECT *
                FROM vw_resumo_cliente
                WHERE valor_total_faturado > 3000;
            """,
            "Buscar faturas": """
                SELECT 
                    f.id_fatura,
                    c.nome AS cliente,
                    c.cpf_cliente,
                    f.data_emissao,
                    f.valor_total,
                    f.status_pagamento
                FROM Fatura f
                JOIN Cliente c ON c.cpf_cliente = f.cpf_cliente
                ORDER BY f.data_emissao DESC;
            """,
            "Buscar Clientes": """
                SELECT 
                    c.nome,
                    c.cpf_cliente,
                    c.telefone,
                    c.cidade
                FROM Cliente c ORDER BY c.nome;
            """
        }

        self.combo_consultas = ttk.Combobox(self.tab_consultas, values=list(consultas.keys()))
        self.combo_consultas.pack(pady=10)
        self.consultas = consultas

        btn_executar = ttk.Button(self.tab_consultas, text="Executar Consulta", command=self.executar_consulta)
        btn_executar.pack(pady=5)

        self.tree_consulta = ttk.Treeview(self.tab_consultas)
        self.tree_consulta.pack(expand=True, fill='both')

    def executar_consulta(self):
        escolha = self.combo_consultas.get()
        sql = self.consultas.get(escolha)
        if not sql:
            messagebox.showwarning("Aviso", "Selecione uma consulta.")
            return

        colunas, linhas = executar_consulta(sql)
        self.tree_consulta.delete(*self.tree_consulta.get_children())
        self.tree_consulta["columns"] = colunas
        self.tree_consulta["show"] = "headings"
        for col in colunas:
            self.tree_consulta.heading(col, text=col)

        for row in linhas:
            self.tree_consulta.insert("", "end", values=row)

    def adicionar_item(self):
        produto_nome = self.combo_produto.get()
        quantidade = self.entry_qtd.get()

        if produto_nome not in self.produtos:
            messagebox.showerror("Erro", "Selecione um produto.")
            return

        if not quantidade.isdigit() or int(quantidade) <= 0:
            messagebox.showerror("Erro", "Quantidade inválida.")
            return

        id_produto = self.produtos[produto_nome]

        self.itens_fatura.append({
            "id_produto": id_produto,
            "quantidade": int(quantidade)
        })

        self.tree_itens.insert("", "end", values=(produto_nome, quantidade))
        self.entry_qtd.delete(0, tk.END)



    def criar_gui_inserir(self):
        tk.Label(self.tab_inserir, text="CPF Cliente:").pack()
        self.entry_cpf = tk.Entry(self.tab_inserir)
        self.entry_cpf.pack()

        tk.Label(self.tab_inserir, text="Data Emissão (YYYY-MM-DD):").pack()
        self.entry_data = tk.Entry(self.tab_inserir)
        self.entry_data.pack()

        
        tk.Label(self.tab_inserir, text="Produto:").pack()

        colunas, produtos = executar_consulta(
            "SELECT id_produto, nome_produto FROM Produto"
        )
        self.produtos = {f"{p[1]} (ID {p[0]})": p[0] for p in produtos}

        self.combo_produto = ttk.Combobox(
            self.tab_inserir, values=list(self.produtos.keys())
        )
        self.combo_produto.pack()

       
        tk.Label(self.tab_inserir, text="Quantidade:").pack()
        self.entry_qtd = tk.Entry(self.tab_inserir)
        self.entry_qtd.pack()

        btn_add = ttk.Button(
            self.tab_inserir, text="Adicionar Item", command=self.adicionar_item
        )
        btn_add.pack(pady=5)

        # ---- TABELA DE ITENS ----
        self.tree_itens = ttk.Treeview(
            self.tab_inserir, columns=("Produto", "Quantidade"), show="headings"
        )
        self.tree_itens.heading("Produto", text="Produto")
        self.tree_itens.heading("Quantidade", text="Quantidade")
        self.tree_itens.pack(expand=True, fill="both", pady=10)

        btn_inserir = ttk.Button(
            self.tab_inserir, text="Criar Fatura", command=self.inserir_fatura
        )
        btn_inserir.pack(pady=10)


    def inserir_fatura(self):
        cpf = self.entry_cpf.get()
        data_emissao = self.entry_data.get()

        if not cpf:
            messagebox.showerror("Erro", "Informe o CPF do cliente.")
            return

        if not cpf_existe(cpf):
            messagebox.showerror(
                "CPF não encontrado",
                "O CPF informado não está cadastrado no sistema."
            )
            return

        if not self.itens_fatura:
            messagebox.showerror("Erro", "Adicione pelo menos um item.")
            return

        try:
            datetime.strptime(data_emissao, "%Y-%m-%d")
        except ValueError:
            messagebox.showerror("Erro", "Data inválida!")
            return

        criar_fatura_db(cpf, data_emissao, self.itens_fatura)

        self.itens_fatura = []
        self.tree_itens.delete(*self.tree_itens.get_children())



    
    def criar_gui_remover(self):
        tk.Label(self.tab_remover, text="ID da Fatura a remover:").pack()
        self.entry_id_fatura = tk.Entry(self.tab_remover)
        self.entry_id_fatura.pack()

        btn_remover = ttk.Button(self.tab_remover, text="Remover Fatura", command=self.remover_fatura_gui)
        btn_remover.pack(pady=10)

    def remover_fatura_gui(self):
        id_fatura = self.entry_id_fatura.get()
        if not id_fatura.isdigit():
            messagebox.showerror("Erro", "ID inválido!")
            return
        remover_fatura(int(id_fatura))


if __name__ == "__main__":
    app = App()
    app.mainloop()

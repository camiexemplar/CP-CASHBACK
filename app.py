import os
from flask import Flask, render_template, request
import oracledb

app = Flask(__name__)

# Configurações de Banco de Dados
DB_CONFIG = {
    "user": os.getenv("DB_USER", "RM566520"),
    "password": os.getenv("DB_PASSWORD", "856932"),
    "dsn": os.getenv("DB_DSN", "oracle.fiap.com.br:1521/ORCL")
}

PLSQL_BLOCK = """
DECLARE
    CURSOR c_participantes IS
        SELECT i.id, i.usuario_id, i.valor_pago, i.tipo
        FROM INSCRICOES i
        WHERE i.status = 'PRESENT'
        AND i.evento_id = :evento_id;

    v_presencas NUMBER;
    v_cashback NUMBER;
    v_percentual NUMBER;
BEGIN
    FOR participante IN c_participantes LOOP
        SELECT COUNT(*)
        INTO v_presencas
        FROM INSCRICOES
        WHERE usuario_id = participante.usuario_id
        AND status = 'PRESENT';

        IF v_presencas > 3 THEN
            v_percentual := 0.25;
        ELSIF participante.tipo = 'VIP' THEN
            v_percentual := 0.20;
        ELSE
            v_percentual := 0.10;
        END IF;

        v_cashback := participante.valor_pago * v_percentual;

        UPDATE USUARIOS
        SET saldo = saldo + v_cashback
        WHERE id = participante.usuario_id;
        
        INSERT INTO LOG_AUDITORIA (id, inscricao_id, motivo, data)
        VALUES (LOG_AUDITORIA_SEQ.NEXTVAL, participante.id, 'Cashback: ' || v_cashback, SYSDATE);
    END LOOP;
    COMMIT;
END;
"""

@app.route("/", methods=["GET", "POST"])
def index():
    mensagem = None
    usuarios = []
    auditoria = [] # Nova lista para logs
    conn = None
    
    try:
        conn = oracledb.connect(**DB_CONFIG)
        cursor = conn.cursor()

        if request.method == "POST":
            evento_id = request.form.get("evento_id")
            if evento_id:
                cursor.execute(PLSQL_BLOCK, evento_id=evento_id)
                mensagem = f"Cashback do Evento {evento_id} distribuído com sucesso!"

        # QUERY DA TABELA DE USUÁRIOS
        cursor.execute("""
            SELECT 
                u.nome, u.email, u.saldo, 
                NVL(MAX(i.tipo), 'NORMAL') as tipo, 
                SUM(NVL(i.valor_pago, 0)) as total_pago, 
                COUNT(i.id) as presencas,
                SUM(NVL(i.valor_pago, 0)) * (
                    CASE 
                        WHEN COUNT(i.id) > 3 THEN 0.25 
                        WHEN MAX(i.tipo) = 'VIP' THEN 0.20 
                        ELSE 0.10 
                    END
                ) as cashback_valor
            FROM USUARIOS u 
            LEFT JOIN INSCRICOES i ON u.id = i.usuario_id
            GROUP BY u.nome, u.email, u.saldo
            ORDER BY u.nome
        """)
        usuarios = cursor.fetchall()

        # QUERY DA TABELA DE AUDITORIA
        cursor.execute("""
            SELECT id, inscricao_id, motivo, TO_CHAR(data, 'DD/MM/YYYY HH24:MI:SS') 
            FROM LOG_AUDITORIA 
            ORDER BY data DESC
            FETCH FIRST 10 ROWS ONLY
        """)
        auditoria = cursor.fetchall()

        cursor.close()

    except Exception as e:
        mensagem = f"Erro: {str(e)}"
    finally:
        if conn:
            conn.close()

    return render_template("index.html", mensagem=mensagem, usuarios=usuarios, auditoria=auditoria)

if __name__ == "__main__":
    app.run(debug=True)